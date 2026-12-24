---
name: cv-editor
description: Tailor a resume to a job description, preserving truth and DOCX formatting, with a deterministic ATS score.
---

# cv-editor

Given a job description (JD) and a resume, produce a tailored resume that mirrors the JD's keywords, keeps every fact true, and keeps the original DOCX formatting. Report an ATS match score with a clear breakdown.

## How to run

The skill is agent-orchestrated but runs in a plain shell. The agent drives the flow; the deterministic work lives in cv-editor/scripts/:

1. **Collect inputs.** JD from the command argument (file path, URL, or raw text). Then prompt for the resume path. Prefer .docx; .pdf is read-only text (formatting cannot be preserved).
2. **Read** the resume text with structure (sections, bullets).
3. **Baseline score:** python cv-editor/scripts/ats_score.py <jd_file> <resume_text_file>.
4. **Gap questions** (batched, <=8 numbered, reply 2 yes: <one line> or 
o). Wait for the reply. User one-liners become resume-quality bullets drafted by the agent, shown for OK before writing. "no"/ignored stays missing, never added.
5. **Tailor** per section: summary, skills (reorder + exact JD spelling), experience/projects (reorder/reword, keep real numbers). Agent writes edits.json (operations: eplace, insert_after, delete).
6. **Apply edits:** python cv-editor/scripts/docx_edit.py <resume.docx> edits.json writes 	ailored_<originalname>.docx next to the original (never overwrites it). Unknown paragraph id or stale edit fails loudly.
7. **Verify page count:** python cv-editor/scripts/verify.py <original.docx> <tailored.docx> (labeled line/character estimate; no temp files are written).
8. **Final score:** python cv-editor/scripts/ats_score.py <jd_file> <tailored_text_file>.
9. **Report** in order: baseline->final score & risk; matched/partial/missing keywords; changes grouped by section; ATS-safety flags; output file path.
10. End with one line asking whether the user wants likely interview questions. Only if yes, produce technical/behavioural/resume-specific questions.

## Hard rules

- Agent-agnostic: standard SKILL.md + bundled scripts only. No Claude-Code-only tools, subagents, or slash-command internals. Fails with a clear message if python-docx is missing.
- Never invent anything: only reword/reorder/emphasise/mirror JD terminology for things the resume already supports (or the user confirms in-session).
- Preserve formatting by editing the original DOCX: copy -> tailored_<originalname>.docx -> modify only text of existing paragraphs/runs. Never overwrite the original.
- Deterministic ATS score via cv-editor/scripts/ats_score.py, never LLM judgment.
- ATS-safety flags reported in the scorer JSON, not folded into the score.

## Files

- SKILL.md — this manifest (cv-editor folder, install target)
- cv-editor/scripts/extract.py — JD + resume text extraction; stable paragraph IDs + text hashes
- cv-editor/scripts/ats_score.py — deterministic ATS scorer (JSON output incl. safety flags + anti-stuffing). Keywords are identified dynamically from the JD text (stopword removal, normalisation, n-gram extraction); no predefined skills lexicon.
- cv-editor/scripts/docx_edit.py — apply edits.json to a copied DOCX
- cv-editor/scripts/verify.py — original vs tailored page-count comparison
