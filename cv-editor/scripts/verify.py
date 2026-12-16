#!/usr/bin/env python3
"""verify.py - Compare original vs tailored page count.

Deterministic helper for the cv-editor skill.

Estimates page count for both DOCX files in memory (line/character
estimate). No files are written anywhere — only the intended output file
(tailored_<name>.docx from docx_edit.py) is written to disk.

Usage:
    python scripts/verify.py <original.docx> <tailored.docx>

Exits 0 with a comparison; exits non-zero only on hard errors.
"""

import sys
import os
import json
import math

try:
    import docx  # python-docx
except ImportError:
    docx = None

PAGE_ESTIMATE_CHARS = 2200   # rough chars per page
PAGE_ESTIMATE_LINES = 50     # rough lines per page


def estimate_pages(docx_path):
    """Line/character estimate (NOT a true page count)."""
    if docx is None:
        return None, "python-docx not installed; cannot estimate"
    try:
        d = docx.Document(docx_path)
    except Exception as exc:
        return None, f"cannot open docx: {exc}"
    chars = sum(len(p.text) for p in d.paragraphs)
    for t in d.tables:
        for row in t.rows:
            for cell in row.cells:
                chars += len(cell.text)
    lines = sum(max(1, len(p.text.split("\n"))) for p in d.paragraphs)
    by_chars = max(1, math.ceil(chars / PAGE_ESTIMATE_CHARS))
    by_lines = max(1, math.ceil(lines / PAGE_ESTIMATE_LINES))
    return max(by_chars, by_lines), None


def main(argv):
    if len(argv) < 3:
        print("Usage: python scripts/verify.py <original.docx> <tailored.docx>",
              file=sys.stderr)
        sys.exit(2)

    original = argv[1]
    tailored = argv[2]
    for p in (original, tailored):
        if not os.path.isfile(p):
            print(f"ERROR: file not found: {p}", file=sys.stderr)
            sys.exit(2)

    orig_pages, oerr = estimate_pages(original)
    tail_pages, terr = estimate_pages(tailored)
    parts = []
    if oerr: parts.append(f"original: {oerr}")
    if terr: parts.append(f"tailored: {terr}")
    note = "; ".join(parts) if parts else None

    if orig_pages is None or tail_pages is None:
        print("ERROR: could not determine page counts", file=sys.stderr)
        if note:
            print(f"NOTE: {note}", file=sys.stderr)
        sys.exit(1)

    delta = tail_pages - orig_pages
    warn = ""
    if delta > 0:
        warn = f" WARNING: tailored resume is {delta} page(s) longer than the original."

    result = {
        "original_pages": orig_pages,
        "tailored_pages": tail_pages,
        "delta": delta,
        "method": "estimate",
        "note": note,
        "warning": bool(delta > 0),
    }

    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(
        f"Pages: original={orig_pages}, tailored={tail_pages}, delta={delta}"
        f" (estimate){warn}"
    )


if __name__ == "__main__":
    main(sys.argv)
