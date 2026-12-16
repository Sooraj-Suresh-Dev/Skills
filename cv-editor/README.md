# 📄 cv-editor skill

> Tailor a resume to a job description — keeping every fact true, preserving the original DOCX formatting, and scoring it with a deterministic ATS match.

[![npx skills add](https://img.shields.io/badge/npx%20skills%20add-Sooraj--Suresh--Dev%2Fcv--editor--skill-blue)](https://www.npmjs.com/package/skills)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/)
[![python-docx](https://img.shields.io/badge/depends-python--docx-green)](https://pypi.org/project/python-docx/)
[![Deterministic](https://img.shields.io/badge/score-deterministic-brightgreen)](scripts/ats_score.py)

Install: `npx skills add Sooraj-Suresh-Dev/cv-editor-skill`

---

## What it does

Given a **job description (JD)** and your **resume**, this agent skill produces a tailored resume that:

* **Mirrors the JD's keywords** — rewords and reorders to reflect the role's terminology
* **Keeps every fact true** — never invents skills, tools, employers, titles, dates, metrics, or responsibilities
* **Preserves the original DOCX formatting** — fonts, styles, spacing, headers, tables, and layout stay intact by editing only the text of existing paragraphs/runs
* **Reports a deterministic ATS match score** with a clear breakdown (baseline → final), not LLM judgment

---

## How to run

The skill is agent-orchestrated but runs in a plain shell. The agent drives the flow; the deterministic work lives in `scripts/`:

1. **Collect inputs.** JD from the command argument (file path, URL, or raw text). Then the agent prompts for the resume path. `.docx` preferred; `.pdf` is read-only text (formatting cannot be preserved).
2. **Read** the resume text with structure (sections, bullets).
3. **Baseline score:** `python scripts/ats_score.py <jd_file> <resume_text_file>`
4. **Gap questions** (batched, ≤8 numbered, reply `2 yes: <one line>` or `no`). The agent waits for your reply. User one-liners become resume-quality bullets drafted by the agent and shown for OK before writing. "no"/ignored stays missing, never added.
5. **Tailor** per section — summary, skills (reorder + exact JD spelling), experience/projects (reorder/reword, keep real numbers). Agent writes `edits.json` (operations: `replace`, `insert_after`, `delete`).
6. **Apply edits:** `python scripts/docx_edit.py <resume.docx> edits.json` writes `tailored_<originalname>.docx` next to the original (never overwrites it). Unknown paragraph id or stale edit fails loudly.
7. **Verify page count:** `python scripts/verify.py <original.docx> <tailored.docx>`
8. **Final score:** `python scripts/ats_score.py <jd_file> <tailored_text_file>`
9. **Report** — baseline→final score & risk; matched/partial/missing keywords; changes grouped by section; ATS-safety flags; output file path.
10. The agent ends by asking whether you want likely interview questions (technical, behavioural, resume-specific) — only if you say yes.

---

## Hard rules

| Rule | What it means |
|------|---------------|
| **Agent-agnostic** | Standard `SKILL.md` + bundled scripts only. No Claude-Code-only tools, subagents, or slash-command internals. Fails clearly if `python-docx` is missing. |
| **Never invent anything** | Only reword/reorder/emphasise/mirror JD terminology for things the resume already supports (or you confirm in-session). |
| **Preserve formatting** | Copy → `tailored_<originalname>.docx` → modify only text of existing paragraphs/runs. Never overwrite the original. |
| **Deterministic score** | `scripts/ats_score.py`, never LLM judgment. Same inputs → same score. |
| **Safety flags reported, not scored** | ATS-safety flags live in the scorer JSON; they are not folded into the score. |

---

## ATS scoring (deterministic)

Keywords are identified **dynamically from the JD text** (stopword removal, normalisation, 1–3 word n-gram extraction) — no predefined skills lexicon.

```
score = round(
  50 × (sum(weight × credit) / sum(weight))      # keyword match, largest weight
+ 25 × (required_matched / required_total)      # required-skills coverage
+ 25 × title_alignment                          # JD title vs resume headline/summary/recent title
, 0)                                            # 0–100
```

*Credit per keyword (capped at 1 to defeat keyword stuffing):* matched = 1.0, partial (shared stem) = 0.5, missing = 0.0.

*Per-keyword weight (max, never summed):* required / must-have = 3; title term or repeated = 2; nice-to-have = 1.

*Risk thresholds:* 80–100 = Low, 60–79 = Medium, below 60 = High.

Required skills are counted in both the keyword term and the required-coverage term (documented by design, not a bug). Anti-stuffing flags any keyword appearing more than 3 times, run on baseline and final.

---

## File structure

```
cv-editor-skill/                 # repo root = install target
├── SKILL.md                     # skill manifest (short, imperative)
├── README.md                    # this file
├── scripts/
│   ├── extract.py               # JD + resume text extraction; stable paragraph IDs + text hashes
│   ├── ats_score.py             # deterministic ATS scorer (JSON output incl. safety flags + anti-stuffing)
│   ├── docx_edit.py             # apply edits.json to a copied DOCX
│   └── verify.py                # original vs tailored page-count comparison
├── tests/
│   ├── test_ats_score.py        # determinism, stem-based partial, stuffing penalty
│   ├── test_docx_edit.py        # formatting preserved, loud failures, original untouched
│   ├── test_extract.py          # tables, PDF error, stable IDs + hashes
│   └── fixtures/                # sample JD, resumes (DOCX/PDF/table)
└── examples/
    └── e2e_demo.py              # end-to-end demo on fixtures
```

---

## Requirements

* Python 3.11+
* `python-docx` (installed automatically by the skill environment; the scripts fail with a clear message if missing)
* LibreOffice (optional — for true PDF page-count verification; otherwise a labeled line/character estimate is used)

---

## License

MIT
