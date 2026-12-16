#!/usr/bin/env python3
"""verify.py - Compare original vs tailored page count.

Deterministic helper for the cv-editor skill.

Tries LibreOffice (soffice/libreoffice) to convert both DOCX files to PDF and
count pages. If LibreOffice is unavailable, falls back to a labeled line/
character estimate and states it is an estimate.

Usage:
    python scripts/verify.py <original.docx> <tailored.docx>

Exits 0 with a comparison; exits non-zero only on hard errors.
"""

import sys
import os
import json
import subprocess
import shutil
import tempfile
import re

PAGE_ESTIMATE_CHARS = 2200   # rough chars per page
PAGE_ESTIMATE_LINES = 50     # rough lines per page


def count_pdf_pages(pdf_path):
    """Count pages in a PDF by reading the /Pages tree count from raw bytes.

    Falls back to counting '/Type /Page' markers if the tree count is absent.
    """
    with open(pdf_path, "rb") as f:
        data = f.read()
    # Try the /Count in the Pages root object: e.g. ... /Type /Pages /Count N ...
    m = re.search(rb"/Type\s*/Pages\s*/Count\s*/?(\d+)", data)
    if m:
        return int(m.group(1))
    # Fallback: count page objects
    return len(re.findall(rb"/Type\s*/Page\b", data))


def convert_to_pdf(docx_path, out_dir):
    """Use LibreOffice to convert a DOCX to PDF. Returns PDF path or None."""
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        return None
    try:
        subprocess.run(
            [exe, "--headless", "--convert-to", "pdf", "--outdir", out_dir, docx_path],
            check=True,
            capture_output=True,
            timeout=180,
        )
    except Exception:
        return None
    base = os.path.splitext(os.path.basename(docx_path))[0]
    pdf_path = os.path.join(out_dir, base + ".pdf")
    return pdf_path if os.path.isfile(pdf_path) else None


def estimate_pages(docx_path):
    """Line/character estimate (NOT a true page count)."""
    try:
        import docx  # python-docx
    except ImportError:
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


import math  # noqa: E402  (used above)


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

    orig_pages = None
    tail_pages = None
    method = None
    note = None

    with tempfile.TemporaryDirectory() as tmp:
        opdf = convert_to_pdf(original, tmp)
        tpdf = convert_to_pdf(tailored, tmp)
        if opdf and tpdf:
            orig_pages = count_pdf_pages(opdf)
            tail_pages = count_pdf_pages(tpdf)
            method = "libreoffice-pdf"
        else:
            orig_pages, oerr = estimate_pages(original)
            tail_pages, terr = estimate_pages(tailored)
            method = "estimate"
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
        "method": method,
        "note": note,
        "warning": bool(delta > 0),
    }

    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(
        f"Pages: original={orig_pages}, tailored={tail_pages}, delta={delta}"
        f" ({method}){warn}"
    )


if __name__ == "__main__":
    main(sys.argv)
