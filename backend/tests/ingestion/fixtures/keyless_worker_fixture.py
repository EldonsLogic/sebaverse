"""An authored subprocess fixture for keyless PDF request/result framing."""

import signal
import sys
from pathlib import Path


class AuthoredDocument:
    """A fixed one-page document shape exposing the final authored source line."""

    def __init__(self, data):
        self.text = data.rsplit(b"\n", 1)[-1].decode("utf-8", errors="strict")

    def __len__(self):
        return 1

    def get_page(self, index):
        assert index == 0
        return self

    def get_textpage(self):
        return self

    def count_chars(self):
        return len(self.text)

    def get_text_range(self, *, index, count, errors):
        assert errors == "strict"
        return self.text[index:index + count]

    def close(self):
        pass


def main():
    signal.alarm(5)
    # The guarded interpreter starts in isolated mode outside the checkout.
    root = Path(__file__).resolve().parents[4]
    sys.path[:0] = [str(root), str(root / "backend")]

    from modules.ingestion.contracts import canonical
    from workers.parser.keyless_pdf import ExtractionError, extract_source
    from workers.parser.keyless_transport import KeylessTransportError, read_request

    try:
        data, expected = read_request(sys.stdin.buffer)
        result = extract_source(data, expected, document_factory=AuthoredDocument)
    except (KeylessTransportError, ExtractionError):
        return 2

    sys.stdout.buffer.write(canonical(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
