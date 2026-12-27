#!/usr/bin/env python3
"""extract.py - Extract structured text from a JD and a resume.

Deterministic helper for the cv-editor skill.

Usage:
    python scripts/extract.py <jd> [resume_path]

<jd> is a file path, an http(s) URL, or raw JD text.
If resume_path is omitted, the script prints a prompt and exits (the agent
asks the user for the resume path).

Emits a JSON document to stdout:
{
  "resume_path": "...",
  "resume_hash": "<sha256 of all extracted resume text>",
  "paragraphs": [
    {"id": "p:0", "text": "...", "text_hash": "...", "style": "...",
     "runs": [{"text": "...", "bold": true, "italic": false}], "where": "body"},
    {"id": "t:0:r:1:c:2", "text": "...", "text_hash": "...", "where": "table"},
    {"id": "h:0:p:0", ... "where": "header"},
    {"id": "f:0:p:0", ... "where": "footer"}
  ],
  "sections": [{"heading": "...", "start": 0, "end": 3, "paragraph_ids": [...]}],
  "full_text": "...",
  "warnings": ["..."]
}
"""

import sys
import os
import re
import json
import hashlib
from urllib.request import urlopen, Request
from urllib.error import URLError, HTTPError

try:
    import docx  # python-docx
except ImportError:
    docx = None

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "he",
    "in", "is", "it", "its", "of", "on", "or", "that", "the", "to", "was", "were",
    "will", "with", "you", "your", "we", "our", "us", "i", "me", "my", "mine",
    "this", "these", "those", "their", "they", "them", "she", "her", "him", "his",
    "a", "an", "the", "and", "or", "but", "if", "then", "else", "when", "where",
    "while", "of", "at", "by", "for", "with", "about", "against", "between",
    "into", "through", "during", "before", "after", "above", "below", "to",
    "from", "up", "down", "in", "out", "on", "off", "over", "under", "again",
    "further", "once", "here", "there", "when", "where", "why", "how", "all",
    "each", "few", "more", "most", "other", "some", "such", "no", "nor", "not",
    "only", "own", "same", "so", "than", "too", "very", "just", "don", "should",
    "now", "can", "could", "would", "should", "may", "might", "must", "shall"
}


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_jd(arg):
    """Return JD text from a file path, URL, or raw text."""
    if not arg:
        raise ValueError("No JD provided. Pass a file path, URL, or JD text.")
    stripped = arg.strip()
    # URL
    if stripped.startswith("http://") or stripped.startswith("https://"):
        return fetch_url(stripped)
    # Existing file path
    if os.path.isfile(stripped):
        with open(stripped, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    # Otherwise treat as raw text
    return stripped


def fetch_url(url):
    try:
        req = Request(url, headers={"User-Agent": "cv-editor-skill/1.0"})
        with urlopen(req, timeout=20) as resp:
            data = resp.read()
        return data.decode("utf-8", errors="replace")
    except (URLError, HTTPError, Exception) as exc:  # no network or bad URL
        raise RuntimeError(
            f"Could not fetch JD from URL '{url}': {exc}. "
            "Check your network connection, or paste the JD text directly."
        )


def _run_tuple(run):
    return {
        "text": run.text,
        "bold": bool(run.bold),
        "italic": bool(run.italic),
    }


def _paragraph_id(where, *parts):
    return ":".join([where] + [str(p) for p in parts])


def read_resume(path):
    """Extract structured paragraphs from a .docx resume.

    Paragraph IDs are stable and include tables, headers, and footers, each
    carrying a hash of the original text so docx_edit.py can reject stale edits.
    """
    if docx is None:
        raise RuntimeError(
            "python-docx is not installed. Install it with: pip install python-docx"
        )

    warnings = []
    document = docx.Document(path)

    paragraphs = []  # list of dicts

    # Body paragraphs, in document order
    for i, p in enumerate(document.paragraphs):
        pid = _paragraph_id("p", i)
        text = p.text
        paragraphs.append({
            "id": pid,
            "text": text,
            "text_hash": sha256(text),
            "style": p.style.name if p.style else "",
            "runs": [_run_tuple(r) for r in p.runs],
            "where": "body",
        })

    # Tables
    for ti, table in enumerate(document.tables):
        for ri, row in enumerate(table.rows):
            for ci, cell in enumerate(row.cells):
                pid = _paragraph_id("t", ti, "r", ri, "c", ci)
                text = cell.text
                paragraphs.append({
                    "id": pid,
                    "text": text,
                    "text_hash": sha256(text),
                    "style": "",
                    "runs": [],
                    "where": "table",
                })

    # Headers / footers (each section)
    hi = 0
    fi = 0
    for section in document.sections:
        for hp in section.header.paragraphs:
            pid = _paragraph_id("h", hi, "p", 0)
            paragraphs.append({
                "id": pid,
                "text": hp.text,
                "text_hash": sha256(hp.text),
                "style": hp.style.name if hp.style else "",
                "runs": [_run_tuple(r) for r in hp.runs],
                "where": "header",
            })
            hi += 1
        for fp in section.footer.paragraphs:
            pid = _paragraph_id("f", fi, "p", 0)
            paragraphs.append({
                "id": pid,
                "text": fp.text,
                "text_hash": sha256(fp.text),
                "style": fp.style.name if fp.style else "",
                "runs": [_run_tuple(r) for r in fp.runs],
                "where": "footer",
            })
            fi += 1

    full_text = "\n".join(p["text"] for p in paragraphs if p["text"].strip())
    resume_hash = sha256(full_text)

    sections = _detect_sections(paragraphs)

    return {
        "resume_path": path,
        "resume_hash": resume_hash,
        "paragraphs": paragraphs,
        "sections": sections,
        "full_text": full_text,
        "warnings": warnings,
    }


def _detect_sections(paragraphs):
    """Group body paragraphs into sections by Heading-style paragraphs."""
    sections = []
    current = None
    for p in paragraphs:
        if p["where"] != "body":
            continue
        style = (p.get("style") or "").lower()
        is_heading = "heading" in style or p["text"].strip().isupper() and len(p["text"].strip()) < 60
        if is_heading and p["text"].strip():
            if current:
                sections.append(current)
            current = {
                "heading": p["text"].strip(),
                "paragraph_ids": [p["id"]],
            }
        elif current is not None:
            current["paragraph_ids"].append(p["id"])
        else:
            # content before any heading -> intro section
            current = {"heading": "Summary", "paragraph_ids": [p["id"]]}
    if current:
        sections.append(current)
    return sections


def extract_resume_text(path):
    """Convenience: return (full_text, structured) for a resume path."""
    structured = read_resume(path)
    return structured["full_text"], structured


def extract_pdf_text(path):
    """Read-only text extraction from a PDF. Returns text or raises with a clear
    message if no PDF library is available."""
    try:
        import PyPDF2  # type: ignore
    except ImportError:
        try:
            import pypdf  # type: ignore
        except ImportError:
            try:
                import pdfplumber  # type: ignore
            except ImportError:
                raise RuntimeError(
                    "PDF resumes cannot be parsed: no PDF library (PyPDF2/pypdf/pdfplumber) "
                    "is installed. Provide a .docx resume, or paste the resume text, or "
                    "install a PDF library and re-run. Formatting cannot be preserved from a PDF."
                )
    text = ""
    try:
        import PyPDF2
        reader = PyPDF2.PdfReader(path)
        for page in reader.pages:
            text += (page.extract_text() or "") + "\n"
    except ImportError:
        try:
            import pypdf
            reader = pypdf.PdfReader(path)
            for page in reader.pages:
                text += (page.extract_text() or "") + "\n"
        except ImportError:
            import pdfplumber
            with pdfplumber.open(path) as pdf:
                for page in pdf.pages:
                    text += (page.extract_text() or "") + "\n"
    return text


def main(argv):
    if len(argv) < 2:
        print("Usage: python scripts/extract.py <jd> [resume_path]", file=sys.stderr)
        sys.exit(2)

    jd_arg = argv[1]
    resume_path = argv[2] if len(argv) > 2 else None

    jd_text = read_jd(jd_arg)

    result = {"jd_text": jd_text, "jd_source": jd_arg}

    if resume_path:
        ext = os.path.splitext(resume_path)[1].lower()
        if ext == ".pdf":
            try:
                resume_text = extract_pdf_text(resume_path)
            except RuntimeError as exc:
                result["pdf_error"] = str(exc)
                result["resume_path"] = resume_path
                print(json.dumps(result, ensure_ascii=False, indent=2))
                return
            result["resume_path"] = resume_path
            result["resume_text"] = resume_text
            result["warnings"] = [
                "Formatting cannot be preserved from a PDF. A clean .docx would need to be generated."
            ]
        else:
            structured = read_resume(resume_path)
            result.update(structured)
    else:
        result["prompt"] = "Please provide the resume path (.docx preferred; .pdf is read-only text)."

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(sys.argv)
