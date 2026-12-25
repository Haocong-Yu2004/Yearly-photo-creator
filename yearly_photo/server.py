"""Local-only HTTP server for the built UI and authorised image resources."""

from __future__ import annotations

import hmac
import mimetypes
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import __version__


class ResourceRegistry:
    """Maps opaque photo IDs and kinds to files; never accepts a caller path."""

    def __init__(self) -> None:
        self._items: dict[tuple[str, str], Path] = {}
        self._lock = threading.RLock()

    def register(self, photo_id: str, kind: str, path: str | Path) -> None:
        safe_id = "".join(c for c in str(photo_id) if c.isalnum() or c in "-_")
        if safe_id != photo_id or kind not in {"thumb", "preview", "original"}:
            raise ValueError("invalid resource identifier")
        resolved = Path(path).resolve()
        with self._lock:
            self._items[(safe_id, kind)] = resolved

    def lookup(self, photo_id: str, kind: str) -> Path | None:
        with self._lock:
            path = self._items.get((photo_id, kind))
        return path if path and path.is_file() else None

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


class LocalResourceServer:
    def __init__(self, static_dir: str | Path, resources_dir: str | Path, registry: ResourceRegistry):
        self.static_dir = Path(static_dir).resolve()
        self.resources_dir = Path(resources_dir).resolve()
        self.registry = registry
        self.session = secrets.token_urlsafe(24)
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.port = 0

    @property
    def origin(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> "LocalResourceServer":
        owner = self

        class Handler(_RequestHandler):
            app = owner

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self.port = int(self._server.server_address[1])
        self._thread = threading.Thread(target=self._server.serve_forever, name="yearly-photo-http", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None

    def __enter__(self):
        return self.start()

    def __exit__(self, *_exc):
        self.stop()


class _RequestHandler(BaseHTTPRequestHandler):
    app: LocalResourceServer
    protocol_version = "HTTP/1.1"

    def log_message(self, _fmt, *_args):  # keep the desktop console quiet
        return

    def _send(self, status: int, body: bytes, content_type: str, *, cache="no-store", head=False):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.end_headers()
        if not head:
            self.wfile.write(body)

    def _json(self, status: int, text: str, head: bool = False):
        self._send(status, text.encode("utf-8"), "application/json; charset=utf-8", head=head)

    def _file(self, path: Path, *, cache: str, head: bool = False):
        try:
            data = path.read_bytes()
        except OSError:
            self._json(404, '{"error":"not found"}', head=head)
            return
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if path.suffix.lower() == ".js":
            mime = "application/javascript"
        if mime.startswith("text/") or mime in {"application/javascript", "application/json", "image/svg+xml"}:
            mime += "; charset=utf-8"
        self._send(200, data, mime, cache=cache, head=head)

    def do_HEAD(self):
        self._handle(head=True)

    def do_GET(self):
        self._handle(head=False)

    def _handle(self, *, head: bool):
        parsed = urlsplit(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)
        app = self.app

        if path == "/health":
            self._json(200, f'{{"ok":true,"version":"{__version__}"}}', head=head)
            return

        if path.startswith("/res/"):
            parts = path.strip("/").split("/")
            if len(parts) != 4:
                self._json(403, '{"error":"forbidden"}', head=head)
                return
            _, session, photo_id, kind = parts
            supplied = (query.get("token") or [""])[0]
            if not hmac.compare_digest(session, app.session) or not hmac.compare_digest(supplied, app.session):
                self._json(403, '{"error":"forbidden"}', head=head)
                return
            target = app.registry.lookup(photo_id, kind)
            if target is None:
                self._json(404, '{"error":"not found"}', head=head)
                return
            # Browsers should not retain a resource after the random session ends.
            self._file(target, cache="private, max-age=3600", head=head)
            return

        if path == "/" or path == "/index.html":
            index = app.static_dir / "index.html"
            if not index.is_file():
                body = (
                    "<!doctype html><meta charset='utf-8'><title>Yearly Photo</title>"
                    "<body style='font:16px sans-serif;padding:40px'>前端资源尚未构建，请先运行 frontend 的 npm run build。</body>"
                ).encode("utf-8")
                self._send(200, body, "text/html; charset=utf-8", head=head)
            else:
                self._file(index, cache="no-store", head=head)
            return

        if path.startswith("/fonts/"):
            name = path.removeprefix("/fonts/")
            root = (app.resources_dir / "fonts").resolve()
        else:
            name = path.lstrip("/")
            root = app.static_dir.resolve()

        if not name or "/" in name.replace("\\", "/").strip("/").split("/") or name.startswith("."):
            # Static assets may live in one nested directory; reject traversal.
            pass
        try:
            target = (root / name).resolve()
            target.relative_to(root)
        except (ValueError, OSError):
            self._json(403, '{"error":"forbidden"}', head=head)
            return
        if not target.is_file():
            # Single-page app fallback for routes without a file extension.
            index = app.static_dir / "index.html"
            if "." not in Path(name).name and index.is_file():
                self._file(index, cache="no-store", head=head)
            else:
                self._json(404, '{"error":"not found"}', head=head)
            return
        cache = "public, max-age=31536000, immutable" if "/assets/" in path else "public, max-age=3600"
        self._file(target, cache=cache, head=head)
