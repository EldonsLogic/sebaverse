"""AUTH-038 P4 candidate probe (authored). Runs only inside the gated, restricted P2-2 container run.

Stdlib + pypdfium2 only. Opens the authored one-page synthetic fixture, asserts exactly one page and that the
extracted text contains the fixture string, and prints one bounded JSON line. Exit 0 only when every check holds.
"""

import json
import sys

DIST_PACKAGES = "/usr/local/lib/python3.13/dist-packages"
FIXTURE = "/opt/parser-probe/fixture.pdf"
EXPECTED_TEXT = "Sebaverse synthetic fixture"


def main() -> int:
    sys.path.insert(0, DIST_PACKAGES)
    import pypdfium2

    pdf = pypdfium2.PdfDocument(FIXTURE)
    try:
        pages = len(pdf)
        text = ""
        if pages == 1:
            page = pdf[0]
            textpage = page.get_textpage()
            text = textpage.get_text_bounded()
            textpage.close()
            page.close()
    finally:
        pdf.close()
    found = EXPECTED_TEXT in text
    ok = pages == 1 and found
    print(json.dumps({
        "probe": "P4",
        "ok": ok,
        "pages": pages,
        "text_contains_fixture": found,
        "text_chars": len(text),
        "text_sample": text[:64],
        "pypdfium2_module": getattr(pypdfium2, "__file__", "")[:120],
    }, sort_keys=True))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
