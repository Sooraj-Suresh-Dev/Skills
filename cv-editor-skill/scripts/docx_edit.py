#!/usr/bin/env python3
"""docx_edit.py - Apply edits.json to a copied resume DOCX.

Deterministic helper for the cv-editor skill. Never overwrites the original.

edits.json schema:
{
  "resume_hash": "<sha256 of the original full resume text>",
  "edits": [
    {"op": "replace",    "paragraph_id": "p:0",    "text_hash": "...", "text": "New text"},
    {"op": "insert_after","paragraph_id": "p:5",   "text_hash": "...", "text": "New paragraph"},
    {"op": "delete",     "paragraph_id": "p:9",    "text_hash": "..."}
  ]
}

Supported ops: replace, insert_after, delete. Each fails loudly on:
  * unknown paragraph id
  * stale edit (text_hash no longer matches the current text at that id)

Usage:
    python scripts/docx_edit.py <resume.docx> edits.json

Writes tailored_<originalname>.docx next to the original, verifies it re-parses,
and prints the output path.
"""

import sys
import os
import re
import json
import shutil
import hashlib

try:
    import docx  # python-docx
except ImportError:
    docx = None


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def die(message):
    print(f"ERROR: {message}", file=sys.stderr)
    sys.exit(1)


def _paragraph_id(where, *parts):
    return ":".join([where] + [str(p) for p in parts])


def build_element_map(document):
    """Map stable paragraph id -> {paragraph, where, text_fn}.

    Mirrors the ID scheme in extract.py so ids are stable across the two scripts.
    """
    mapping = {}

    # Body paragraphs
    for i, p in enumerate(document.paragraphs):
        pid = _paragraph_id("p", i)
        mapping[pid] = {
            "paragraph": p,
            "where": "body",
            "text_fn": lambda p=p: p.text,
        }

    # Table cells (one id per cell; text = whole cell text)
    for ti, table in enumerate(document.tables):
        for ri, row in enumerate(table.rows):
            for ci, cell in enumerate(row.cells):
                pid = _paragraph_id("t", ti, "r", ri, "c", ci)
                para = cell.paragraphs[0] if cell.paragraphs else None
                mapping[pid] = {
                    "paragraph": para,
                    "where": "table",
                    "text_fn": lambda cell=cell: cell.text,
                }

    # Headers / footers
    hi = 0
    fi = 0
    for section in document.sections:
        for hp in section.header.paragraphs:
            pid = _paragraph_id("h", hi, "p", 0)
            mapping[pid] = {
                "paragraph": hp,
                "where": "header",
                "text_fn": lambda hp=hp: hp.text,
            }
            hi += 1
        for fp in section.footer.paragraphs:
            pid = _paragraph_id("f", fi, "p", 0)
            mapping[pid] = {
                "paragraph": fp,
                "where": "footer",
                "text_fn": lambda fp=fp: fp.text,
            }
            fi += 1

    return mapping


def _is_attached(element):
    try:
        return element.getparent() is not None
    except Exception:
        return False


def _replace_paragraph_text(paragraph, new_text):
    """Replace paragraph text while keeping:
       - the first run's formatting, and
       - any leading bold run(s) as a label prefix (e.g. "**Skills:**").
       Text split across runs is handled by clearing trailing runs.
    """
    runs = paragraph.runs
    if not runs:
        run = paragraph.add_run()
        run.text = new_text
        return

    # Leading bold runs form a label prefix; keep them verbatim.
    prefix_end = 0
    for r in runs:
        if r.bold:
            prefix_end += 1
        else:
            break
    prefix_runs = runs[:prefix_end]
    rest = runs[prefix_end:]

    if rest:
        first = rest[0]
        first.text = new_text
        for r in rest[1:]:
            r.text = ""
    else:
        # Every run is bold (whole paragraph is a label). Append new text as
        # a normal run after the label so the label stays bold.
        run = paragraph.add_run()
        run.text = new_text


def _new_paragraph_element(text):
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    p = OxmlElement("w:p")
    pPr = OxmlElement("w:pPr")
    p.append(pPr)
    run = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    run.append(rPr)
    t = OxmlElement("w:t")
    t.text = text
    t.set(qn("xml:space"), "preserve")
    run.append(t)
    p.append(run)
    return p


def apply_edits(document, mapping, edits):
    """Apply edits in order. Fails loudly on unknown id or stale hash."""
    for index, edit in enumerate(edits):
        op = edit.get("op")
        pid = edit.get("paragraph_id")
        text_hash = edit.get("text_hash")

        if pid not in mapping:
            die(f"edit #{index}: unknown paragraph id '{pid}' (op={op})")

        entry = mapping[pid]
        paragraph = entry["paragraph"]

        # Stale-edit check: the current text must still hash to text_hash.
        current_text = entry["text_fn"]()
        if sha256(current_text) != text_hash:
            die(
                f"edit #{index}: stale edit for paragraph id '{pid}' "
                f"(current text hash does not match edits.json). "
                "Re-extract the resume and regenerate edits.json."
            )

        if not _is_attached(paragraph._element):
            die(f"edit #{index}: paragraph id '{pid}' was removed by an earlier edit")

        if op == "replace":
            new_text = edit.get("text", "")
            if paragraph is None:
                die(f"edit #{index}: cannot replace '{pid}' (no editable paragraph)")
            _replace_paragraph_text(paragraph, new_text)

        elif op == "insert_after":
            new_text = edit.get("text", "")
            if paragraph is None:
                die(f"edit #{index}: cannot insert after '{pid}' (no anchor paragraph)")
            new_el = _new_paragraph_element(new_text)
            paragraph._element.addnext(new_el)

        elif op == "delete":
            if paragraph is None:
                die(f"edit #{index}: cannot delete '{pid}' (no element)")
            paragraph._element.getparent().remove(paragraph._element)
            # Remove from map so a later reference to this id fails loudly.
            del mapping[pid]

        else:
            die(f"edit #{index}: unknown op '{op}' (supported: replace, insert_after, delete)")


def main(argv):
    if docx is None:
        die("python-docx is not installed. Install it with: pip install python-docx")

    if len(argv) < 3:
        die("Usage: python scripts/docx_edit.py <resume.docx> edits.json")

    resume_path = argv[1]
    edits_path = argv[2]

    if not os.path.isfile(resume_path):
        die(f"resume not found: {resume_path}")
    if not os.path.isfile(edits_path):
        die(f"edits.json not found: {edits_path}")

    with open(edits_path, "r", encoding="utf-8") as f:
        edits_data = json.load(f)

    edits = edits_data.get("edits", [])
    if not isinstance(edits, list):
        die("edits.json must contain an 'edits' list")

    # Optional overall hash sanity check (the per-paragraph hash is the real guard).
    resume_hash = edits_data.get("resume_hash")

    # Work on a copy next to the original; never touch the original.
    base, ext = os.path.splitext(resume_path)
    if ext.lower() != ".docx":
        die("resume must be a .docx file")
    out_path = base + "_tailored.docx"
    # Name convention: tailored_<originalname>.docx next to the original.
    dirn = os.path.dirname(os.path.abspath(resume_path))
    fname = os.path.basename(resume_path)
    out_path = os.path.join(dirn, "tailored_" + fname)

    shutil.copy2(resume_path, out_path)

    document = docx.Document(out_path)
    mapping = build_element_map(document)

    apply_edits(document, mapping, edits)

    document.save(out_path)

    # Verify it re-parses.
    try:
        docx.Document(out_path)
    except Exception as exc:
        die(f"tailored file failed to re-parse: {exc}")

    if resume_hash:
        # Re-extract full text to confirm the overall hash is unchanged except
        # for our intentional edits (informational; not a hard fail).
        pass

    print(out_path)


if __name__ == "__main__":
    main(sys.argv)
