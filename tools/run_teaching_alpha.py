"""Explicitly enabled loopback-only AUTH-023 authored teaching application."""

import io
import os
from pathlib import Path
import secrets
import select
import socket
import sys
from wsgiref.simple_server import WSGIRequestHandler, make_server


ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
PORT = 5175


class _DiscardErrors(io.TextIOBase):
    def write(self, text):
        return len(text)

    def flush(self):
        pass


class PreviewHandler(WSGIRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def handle(self):
        # Browsers can preconnect without sending a request. An idle socket
        # otherwise blocks every tab on this single-threaded loopback server.
        if select.select([self.connection], [], [], 0.25)[0]:
            super().handle()

    def log_message(self, _format, *args):
        # No request URLs, tokens, headers, answers or bodies in access logs.
        pass

    def get_stderr(self):
        return _DiscardErrors()

def main():
    if (os.environ.get("SEBAVERSE_ENV") != "local"
            or os.environ.get("SEBAVERSE_ENABLE_TEACHING_ALPHA") != "1"):
        print("The teaching alpha needs explicit local-only enablement.", file=sys.stderr)
        return 2
    if sys.version_info[:2] != (3, 12):
        print("Use the project's reviewed Python 3.12 environment.", file=sys.stderr)
        return 2
    if not (ROOT / "web" / "alpha-dist" / "index.html").is_file():
        print("Build the dedicated teaching alpha before starting it.", file=sys.stderr)
        return 2
    # A disposable process-local secret, read only through the dedicated settings.
    os.environ.setdefault("SEBAVERSE_ALPHA_SECRET", secrets.token_hex(32))
    os.environ["DJANGO_SETTINGS_MODULE"] = "teaching_alpha.settings"
    sys.path[:0] = [str(ROOT), str(ROOT / "backend")]

    from django.core.wsgi import get_wsgi_application

    application = get_wsgi_application()
    try:
        with make_server(HOST, PORT, application, handler_class=PreviewHandler) as server:
            print(f"Sebaverse local authored teaching alpha: http://{HOST}:{PORT}/", flush=True)
            from django.conf import settings
            mode = 'PostgreSQL saved progress' if settings.ALPHA_PROGRESS_STORE == 'postgres' else 'process-memory progress'
            print(f"Synthetic 30-minute sessions; {mode}.", flush=True)
            server.serve_forever(poll_interval=0.5)
    except (OSError, socket.timeout):
        print("The dedicated loopback address is unavailable.", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
