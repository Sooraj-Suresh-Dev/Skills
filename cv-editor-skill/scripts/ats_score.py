#!/usr/bin/env python3
"""ats_score.py - Deterministic ATS match scorer for the cv-editor skill.

Reads a JD text file and a resume text file (or DOCX-extracted text) and writes
a JSON score breakdown to stdout. The same inputs always produce the same score
(never LLM judgment).

Usage:
    python scripts/ats_score.py <jd_text_file> <resume_text_file>

Score formula (all weights are config constants at the top of this file):

    score = round(
      KEYWORD_WEIGHT * (sum(weight * credit) / sum(weight))   # keyword match, largest weight
    + REQUIRED_WEIGHT * (required_matched / required_total)    # required-skills coverage
    + TITLE_WEIGHT * title_alignment                           # JD title vs resume headline/summary/recent title
    , 0)                                                        # 0-100

Credit per keyword (capped at 1 to defeat keyword stuffing):
  matched = 1.0   (exact whole-word appears in resume)
  partial = 0.5   (shared deterministic stem)
  missing = 0.0

Per-keyword weight (max, never summed):
  required / must-have        = 3
  title term or repeated      = 2
  nice-to-have                = 1
  required + repeated/title   = max(3, 2) = 3   (documented; required skills are
  counted both in the keyword term and in the required-coverage term)

Keywords are identified dynamically from the JD text itself: stopword removal,
normalisation, and 1-3 word n-gram extraction. No predefined skills lexicon is
used; the agent surfaces role-specific terms via the JD and tailoring edits.

Required vs nice-to-have is decided by JD section headings
("Requirements"/"Must have"/... vs "Preferred"/"Nice to have"/"bonus");
terms with no section signal default to required.

Anti-stuffing: any keyword appearing more than STUFFING_THRESHOLD times in the
resume text is flagged (run on baseline and final).

Risk thresholds (config constants): 80-100 Low, 60-79 Medium, <60 High.

ATS-safety flags are reported in the JSON (not folded into the score).
"""

import sys
import os
import re
import json
import math

# ---------------- Config constants ----------------
KEYWORD_WEIGHT = 50
REQUIRED_WEIGHT = 25
TITLE_WEIGHT = 25

WEIGHT_REQUIRED = 3
WEIGHT_TITLE_OR_REPEATED = 2
WEIGHT_NICE = 1

CREDIT_MATCHED = 1.0
CREDIT_PARTIAL = 0.5
CREDIT_MISSING = 0.0

STUFFING_THRESHOLD = 3   # flag any keyword appearing more than this many times

RISK_LOW = 80
RISK_MEDIUM = 60

MAX_KEYWORDS = 40   # cap keywords extracted from JD for determinism


# ---------------- Text normalization ----------------
def normalize(text):
    return text.lower()


def word_tokens(text):
    # keep internal punctuation that matters (c++, c#, node.js) but drop
    # leading/trailing periods so "haskell." becomes "haskell"
    return [t.strip(".") for t in re.findall(r"[a-z0-9#+.]+", normalize(text))
            if t.strip(".")]


def whole_word_matches(text, term):
    """Count whole-word (case-insensitive) occurrences of term in text."""
    pattern = r"\b" + re.escape(term.lower()) + r"\b"
    return len(re.findall(pattern, normalize(text)))


def simple_stem(word):
    """Deterministic, crude stemmer: strip common suffixes."""
    suffixes = ["ing", "ed", "s", "es", "er", "or", "ly", "ment", "ness",
                "able", "ible", "ion", "tion", "sion", "al", "ive", "ic",
                "ful", "ous", "ant", "ent"]
    w = word.lower()
    for suf in sorted(suffixes, key=len, reverse=True):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


STOPWORDS = {
    "a","an","and","are","as","at","be","by","for","from","has","he","in","is",
    "it","its","of","on","or","that","the","to","was","were","will","with","you",
    "your","we","our","us","i","me","my","mine","this","these","those","their",
    "they","them","she","her","him","his","a","an","the","and","or","but","if",
    "then","else","when","where","while","of","at","by","for","with","about",
    "against","between","into","through","during","before","after","above",
    "below","to","from","up","down","in","out","on","off","over","under","again",
    "further","once","here","there","when","where","why","how","all","each",
    "few","more","most","other","some","such","no","nor","not","only","own",
    "same","so","than","too","very","just","don","should","now","can","could",
    "would","may","might","must","shall"
}

JUNK_TOKENS = {
    "requirements", "requirement", "responsibilities", "responsibility",
    "qualifications", "experience", "years", "skill", "skills", "able",
    "must", "will", "join", "team", "looking", "is", "are", "and", "the",
    "with", "for", "to", "a", "an", "of", "in", "our", "we", "you",
}


# ---------------- JD section detection ----------------
def extract_jd_sections(jd_text):
    """Return (lines, spans). spans = list of (start, end, kind) line spans.

    section_kind in {"required", "nice", None}. Default None -> required.
    Decided by JD heading/phrase heuristics, not a predefined lexicon.
    """
    required_headings = ["requirements", "must have", "must-have", "required",
                         "qualifications", "you will need"]
    nice_headings = ["preferred", "nice to have", "nice-to-have", "bonus",
                     "plus", "desired", "desirable"]

    lines = jd_text.split("\n")
    spans = []  # (line_start, line_end_exclusive, kind)
    current_kind = None
    section_start = 0
    for i, line in enumerate(lines):
        low = line.strip().lower()
        if not low:
            continue
        is_required = any(h and h in low for h in required_headings) and len(low) < 70
        is_nice = any(h and h in low for h in nice_headings) and len(low) < 70
        if is_required or is_nice:
            if section_start < i:
                spans.append((section_start, i, current_kind))
            current_kind = "required" if is_required else "nice"
            section_start = i + 1
    if section_start < len(lines):
        spans.append((section_start, len(lines), current_kind))
    return lines, spans


def line_kind_at(line_index, spans):
    for start, end, kind in spans:
        if start <= line_index < end:
            return kind
    return None  # default required


# ---------------- JD keyword extraction (dynamic, no lexicon) ----------------
def extract_jd_keywords(jd_text):
    """Return list of keyword dicts extracted purely from JD text.

    Uses stopword removal, normalisation, and 1-3 word n-gram extraction.
    Each keyword carries: keyword, category ("ngram"), jd_count, required,
    in_title. Classification (matched/partial/missing) is added later by
    classify_keyword against the resume text.
    """
    lines, spans = extract_jd_sections(jd_text)

    # Title: first non-empty short line (likely a role title)
    jd_title = ""
    for line in lines:
        if line.strip():
            jd_title = line.strip()
            if len(jd_title) > 80:
                jd_title = jd_title[:80]
            break
    title_tokens = set(w for w in word_tokens(jd_title) if w not in STOPWORDS)

    tokens = [t for t in word_tokens(jd_text)
              if t not in STOPWORDS and t not in JUNK_TOKENS and len(t) >= 3]

    # Single significant terms + 2-3 word n-grams that appear contiguously in JD
    candidates = {}
    for t in tokens:
        candidates[t] = candidates.get(t, 0) + 1

    for n in (2, 3):
        for i in range(len(tokens) - n + 1):
            phrase = " ".join(tokens[i:i + n])
            if len(phrase) >= 5:
                c = whole_word_matches(jd_text, phrase)
                if c >= 1:
                    candidates[phrase] = c

    # Sort by frequency desc, then keyword asc for determinism; cap count
    ranked = sorted(candidates.items(), key=lambda x: (-x[1], x[0]))[:MAX_KEYWORDS]

    keywords = []
    for phrase, count in ranked:
        keywords.append({
            "keyword": phrase,
            "category": "ngram",
            "jd_count": count,
            "required": line_kind_at(
                _first_line_index(jd_text, phrase, lines, spans), spans) != "nice",
            "in_title": phrase in jd_title.lower() or any(
                t in phrase.lower() for t in title_tokens),
        })
    return keywords, jd_title, title_tokens


def _first_line_index(jd_text, phrase, lines, spans):
    """Line index of first occurrence of phrase in JD (for section kind)."""
    jd_norm = normalize(jd_text)
    phrase_norm = phrase.lower()
    for li, line in enumerate(lines):
        if phrase_norm in normalize(line):
            return li
    return 0


def classify_keyword(keyword, resume_text):
    """matched / partial / missing. Dynamic, no lexicon.

    matched  = exact whole-word appears in resume
    partial  = shared deterministic stem
    missing  = otherwise
    """
    kw = keyword["keyword"].lower()
    if whole_word_matches(resume_text, keyword["keyword"]):
        return "matched"

    kw_stem = simple_stem(kw)
    resume_tokens = set(word_tokens(resume_text))
    resume_stems = {simple_stem(t) for t in resume_tokens}

    if kw_stem in resume_stems:
        return "partial"
    return "missing"


def per_keyword_weight(keyword):
    """Max weight, never summed."""
    if keyword["required"]:
        return WEIGHT_REQUIRED
    if keyword["in_title"] or keyword["jd_count"] > 1:
        return WEIGHT_TITLE_OR_REPEATED
    return WEIGHT_NICE


# ---------------- Title alignment ----------------
def title_alignment_score(jd_title, title_tokens, resume_text, resume_keywords):
    """Token overlap between JD title and resume headline/summary/recent title.

    Fallback: if JD has no clear title tokens, compare top JD keywords vs
    resume words.
    """
    resume_words = set(word_tokens(resume_text))
    if title_tokens:
        overlap = len(title_tokens & resume_words) / max(1, len(title_tokens))
        return overlap, False, jd_title
    if resume_keywords:
        jd_kw = set(k.lower() for k in resume_keywords[:15])
        overlap = len(jd_kw & resume_words) / max(1, len(jd_kw))
        return overlap, True, jd_title or "(no title)"
    return 0.0, True, jd_title or "(no title)"


# ---------------- ATS safety flags ----------------
def ats_safety_flags(resume_text, resume_structured=None):
    flags = []
    passed = True

    if not resume_text or len(resume_text.strip()) < 50:
        flags.append("parseable_text: resume text is empty or too short to parse")
        passed = False
    else:
        flags.append("parseable_text: present")

    low = resume_text.lower()
    headings = {"experience", "skills", "education", "summary", "work experience", "employment"}
    found_headings = {h for h in headings if h in low}
    if len(found_headings) >= 3:
        flags.append(f"standard_section_headings: present ({', '.join(sorted(found_headings))})")
    else:
        flags.append(f"standard_section_headings: missing common headings (found {', '.join(sorted(found_headings)) or 'none'})")
        passed = False

    email = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", resume_text)
    phone = re.search(r"(\+?\d{1,3}[\s-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}", resume_text)
    if email or phone:
        contact = []
        if email: contact.append("email")
        if phone: contact.append("phone")
        flags.append("contact_info: present (" + ", ".join(contact) + ")")
    else:
        flags.append("contact_info: no email or phone detected")
        passed = False

    if resume_structured:
        table_count = sum(1 for p in resume_structured.get("paragraphs", [])
                          if p.get("where") == "table")
        if table_count:
            flags.append(f"tables_in_critical_sections: {table_count} table cell(s) detected; verify key facts are not trapped in tables")
        else:
            flags.append("tables_in_critical_sections: none detected")
    else:
        flags.append("tables_in_critical_sections: cannot verify from text only")

    if resume_text:
        non_ascii = sum(1 for c in resume_text if ord(c) > 127)
        ratio = non_ascii / max(1, len(resume_text))
        if ratio > 0.05:
            flags.append(f"non_english_text: {ratio:.1%} non-ASCII characters; results may be less accurate")
        else:
            flags.append("non_english_text: predominantly ASCII")

    flags.append("multi_column_layout: cannot verify from text; inspect the DOCX visually")

    return {"flags": flags, "passed": passed}


# ---------------- Main scoring ----------------
def score(jd_text, resume_text, resume_structured=None):
    keywords, jd_title, title_tokens = extract_jd_keywords(jd_text)

    # Classify each keyword against resume
    for kw in keywords:
        kw["classification"] = classify_keyword(kw, resume_text)

    # Weights and credits
    total_weight = 0
    earned = 0
    required_total = 0
    required_matched = 0
    matched, partial, missing = [], [], []

    for kw in keywords:
        w = per_keyword_weight(kw)
        if kw["classification"] == "matched":
            credit = CREDIT_MATCHED
            matched.append(kw["keyword"])
            if kw["required"]:
                required_matched += 1
        elif kw["classification"] == "partial":
            credit = CREDIT_PARTIAL
            partial.append(kw["keyword"])
        else:
            credit = CREDIT_MISSING
            missing.append(kw["keyword"])
        if kw["required"]:
            required_total += 1
        total_weight += w
        earned += w * credit
        kw["weight"] = w
        kw["credit"] = credit

    keyword_match_score = (KEYWORD_WEIGHT * earned / total_weight) if total_weight else 0.0
    required_coverage_score = (REQUIRED_WEIGHT * required_matched / required_total) if required_total else 0.0

    resume_keywords = [kw["keyword"] for kw in keywords if kw["classification"] == "matched"]
    title_overlap, title_fallback, title_used = title_alignment_score(
        jd_title, title_tokens, resume_text, resume_keywords)
    title_score = TITLE_WEIGHT * title_overlap

    raw_score = keyword_match_score + required_coverage_score + title_score
    score_value = max(0, min(100, round(raw_score)))

    if score_value >= RISK_LOW:
        risk = "Low"
    elif score_value >= RISK_MEDIUM:
        risk = "Medium"
    else:
        risk = "High"

    # Anti-stuffing on the resume text
    stuffing = {}
    flagged = []
    for kw in keywords:
        count = whole_word_matches(resume_text, kw["keyword"])
        stuffing[kw["keyword"]] = count
        if count > STUFFING_THRESHOLD:
            flagged.append({"keyword": kw["keyword"], "count": count})

    # ATS safety
    safety = ats_safety_flags(resume_text, resume_structured)

    result = {
        "score": score_value,
        "risk_level": risk,
        "thresholds": {"low": RISK_LOW, "medium": RISK_MEDIUM},
        "components": {
            "keyword_match": {
                "earned": round(earned, 2),
                "possible": round(total_weight, 2),
                "contribution": round(keyword_match_score, 2),
            },
            "required_coverage": {
                "matched": required_matched,
                "total": required_total,
                "contribution": round(required_coverage_score, 2),
            },
            "title_alignment": {
                "overlap": round(title_overlap, 3),
                "fallback": title_fallback,
                "title_used": title_used,
                "contribution": round(title_score, 2),
            },
        },
        "score_formula": (
            f"round({KEYWORD_WEIGHT}*(earned/possible) + {REQUIRED_WEIGHT}*(req_matched/req_total) "
            f"+ {TITLE_WEIGHT}*title_overlap, 0)"
        ),
        "weight_rules": {
            "required": WEIGHT_REQUIRED,
            "title_or_repeated": WEIGHT_TITLE_OR_REPEATED,
            "nice": WEIGHT_NICE,
            "max_not_sum": True,
        },
        "credit_rules": {
            "matched": CREDIT_MATCHED,
            "partial": CREDIT_PARTIAL,
            "missing": CREDIT_MISSING,
            "cap_per_keyword": 1.0,
        },
        "matched": sorted(matched),
        "partial": sorted(partial),
        "missing": sorted(missing),
        "keywords": keywords,
        "anti_stuffing": {
            "threshold": STUFFING_THRESHOLD,
            "flagged": flagged,
            "counts": stuffing,
        },
        "ats_safety": safety,
        "deterministic": True,
    }
    return result


def main(argv):
    if len(argv) < 3:
        print("Usage: python scripts/ats_score.py <jd_text_file> <resume_text_file>",
              file=sys.stderr)
        sys.exit(2)

    jd_path = argv[1]
    resume_path = argv[2]

    with open(jd_path, "r", encoding="utf-8", errors="replace") as f:
        jd_text = f.read()
    with open(resume_path, "r", encoding="utf-8", errors="replace") as f:
        resume_text = f.read()

    result = score(jd_text, resume_text)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(sys.argv)
