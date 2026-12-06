"""Consultation locale en lecture seule, sans exposer .env, Git ou le code."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path("/opt/app")
STATIC = {"index.html", "app.js", "style.css", "Famille_Bouchaud.html",
          "data/genealogie.json", "data/genealogie.js"}

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def send_head(self):
        # Protection DNS rebinding + requêtes provenant de sites tiers.
        try:
            host = urlsplit("//" + self.headers.get("Host", "")).hostname
        except ValueError:
            host = None
        if host not in ("localhost", "127.0.0.1") or self.headers.get("Sec-Fetch-Site") == "cross-site":
            self.send_error(403)
            return None
        try:
            raw = unquote(urlsplit(self.path).path)
            parts = raw.split("/")
            if any(part.startswith(".") for part in parts) or "\\" in raw or "\x00" in raw:
                raise ValueError()
            rel = raw.strip("/") or "index.html"
            if rel not in STATIC and rel != "preuves" and not rel.startswith("preuves/"):
                raise ValueError()
            path = (ROOT / rel).resolve()
            allowed_root = ROOT / "preuves" if rel == "preuves" or rel.startswith("preuves/") else ROOT
            if not path.is_relative_to(allowed_root.resolve()):
                raise ValueError()
            if path.is_dir():
                index = path / "index.html"
                if not index.is_file() or not index.resolve().is_relative_to(allowed_root.resolve()):
                    raise ValueError()
            if not path.exists():
                raise ValueError()
        except (ValueError, OSError):
            self.send_error(404)
            return None
        return super().send_head()

    def list_directory(self, path):
        self.send_error(403)
        return None

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
