"""Print layout-preserving text from one physical page of a local PDF."""
import argparse
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("page", type=int, help="physical PDF page, starting at 1")
    args = parser.parse_args()
    try:
        from pypdf import PdfReader
        from pypdf.errors import PyPdfError
    except ImportError:
        parser.exit(1, "Layout extraction needs pypdf or a PDF viewer.\n")
    try:
        with args.pdf.open("rb") as source:
            pages = PdfReader(source).pages
            if not 1 <= args.page <= len(pages):
                parser.error(f"Choose a physical page from 1 to {len(pages)}.")
            page = pages[args.page - 1]
            text = page.extract_text(extraction_mode="layout") if "/Contents" in page else ""
    except (OSError, PyPdfError, ValueError) as exc:
        parser.exit(1, f"Could not read the selected PDF page: {exc}\n")
    except TypeError as exc:
        if "extraction_mode" in str(exc):
            parser.exit(1, "Layout extraction needs a pypdf version with layout mode.\n")
        parser.exit(1, f"Could not extract the selected PDF page: {exc}\n")
    if not text.strip():
        parser.exit(1, "No text layer found on this page. Inspect the original page image.\n")
    sys.stdout.write(text.rstrip() + "\n")


if __name__ == "__main__":
    main()
