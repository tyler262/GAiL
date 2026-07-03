"""Local war-room server: serves the UI and a small JSON API on 127.0.0.1.

No terminal needed once it's running — everything (settings, sync, imports,
diplomacy, talking to the AI leader) happens in the browser. Chat responses
stream back as NDJSON lines over chunked HTTP.
"""

import json
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import config as config_mod
from . import db, importers, twdata
from .webui import HTML

_ai = None            # persistent GailAI conversation
_ai_lock = threading.Lock()


def _reset_ai():
    global _ai
    with _ai_lock:
        _ai = None


def _get_ai():
    global _ai
    with _ai_lock:
        if _ai is None:
            from .ai import GailAI
            _ai = GailAI(config_mod.load())
        return _ai


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    # ── plumbing ────────────────────────────────────────────────────────────

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    def _json(self, obj, status=200):
        body = json.dumps(obj, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        return json.loads(self.rfile.read(length) or b"{}")

    # ── routes ──────────────────────────────────────────────────────────────

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/":
            body = HTML.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif url.path == "/api/state":
            self._json(self._state())
        elif url.path == "/api/tribes":
            q = (parse_qs(url.query).get("q") or [""])[0]
            self._json({"tribes": self._search_tribes(q)})
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        url = urlparse(self.path)
        try:
            body = self._read_body()
            if url.path == "/api/settings":
                self._save_settings(body)
            elif url.path == "/api/sync":
                cfg = config_mod.load()
                conn = db.connect(cfg.db_path)
                logs = []
                twdata.sync_all(cfg, conn, log=logs.append)
                _reset_ai()  # new data -> fresh briefing
                self._json({"ok": True, "log": logs})
            elif url.path.startswith("/api/import/"):
                self._import(url.path.rsplit("/", 1)[-1], body)
            elif url.path == "/api/diplomacy":
                self._diplomacy(body)
            elif url.path == "/api/chat":
                self._chat(body)
            elif url.path == "/api/chat/reset":
                _reset_ai()
                self._json({"ok": True})
            else:
                self._json({"error": "not found"}, 404)
        except BrokenPipeError:
            pass
        except Exception as e:
            try:
                self._json({"error": f"{type(e).__name__}: {e}"}, 500)
            except BrokenPipeError:
                pass

    # ── handlers ────────────────────────────────────────────────────────────

    def _state(self) -> dict:
        cfg = config_mod.load()
        conn = db.connect(cfg.db_path)
        counts = {t: conn.execute(f"SELECT COUNT(*) n FROM {t}").fetchone()["n"]
                  for t in ("tribes", "players", "villages", "conquers",
                            "troops", "incomings", "buildings")}
        diplomacy = [dict(r) for r in conn.execute(
            "SELECT tribe_tag AS tag, relation FROM diplomacy ORDER BY relation, tribe_tag")]
        my_tribe_row = None
        if cfg.my_tribe:
            r = conn.execute("SELECT tag,name,members,villages,points,rank FROM tribes "
                             "WHERE UPPER(tag)=UPPER(?)", (cfg.my_tribe,)).fetchone()
            my_tribe_row = dict(r) if r else None
        return {
            "config": {
                "world": cfg.world,
                "my_tribe": cfg.my_tribe,
                "server_utc_offset_hours": cfg.server_utc_offset_hours,
            },
            "has_api_key": bool(cfg.anthropic_api_key or
                                __import__("os").environ.get("ANTHROPIC_API_KEY")),
            "last_sync": db.get_meta(conn, "last_sync_utc", ""),
            "counts": counts,
            "diplomacy": diplomacy,
            "my_tribe_row": my_tribe_row,
        }

    def _search_tribes(self, q: str) -> list:
        cfg = config_mod.load()
        conn = db.connect(cfg.db_path)
        like = f"%{q}%"
        rows = conn.execute(
            "SELECT tag,name,members,villages,points,rank FROM tribes "
            "WHERE tag LIKE ? OR name LIKE ? ORDER BY rank LIMIT 15", (like, like))
        return [dict(r) for r in rows]

    def _save_settings(self, body: dict):
        cfg = config_mod.load()
        old_world = cfg.world
        for key in ("world", "my_tribe", "base_url"):
            if key in body:
                setattr(cfg, key, str(body[key]).strip())
        if "server_utc_offset_hours" in body:
            cfg.server_utc_offset_hours = float(body["server_utc_offset_hours"] or 0)
        if body.get("anthropic_api_key"):  # empty field = keep existing key
            cfg.anthropic_api_key = body["anthropic_api_key"].strip()
        config_mod.save(cfg)
        db.connect(cfg.db_path).commit()  # make sure schema exists
        _reset_ai()
        self._json({"ok": True, "world_changed": cfg.world != old_world})

    def _import(self, kind: str, body: dict):
        csv_text = body.get("csv", "")
        if not csv_text.strip():
            return self._json({"error": "empty CSV"}, 400)
        cfg = config_mod.load()
        conn = db.connect(cfg.db_path)
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False,
                                         newline="") as f:
            f.write(csv_text)
            tmp = f.name
        try:
            if kind == "troops":
                n = importers.import_troops(conn, tmp)
            elif kind == "incomings":
                n = importers.import_incomings(conn, tmp, replace=bool(body.get("replace")))
            elif kind == "buildings":
                n = importers.import_buildings(conn, tmp)
            else:
                return self._json({"error": f"unknown import kind '{kind}'"}, 400)
        finally:
            Path(tmp).unlink(missing_ok=True)
        _reset_ai()
        self._json({"ok": True, "count": n})

    def _diplomacy(self, body: dict):
        tag = (body.get("tag") or "").strip()
        relation = body.get("relation")
        if not tag:
            return self._json({"error": "tag required"}, 400)
        cfg = config_mod.load()
        conn = db.connect(cfg.db_path)
        if relation:
            if relation not in ("ally", "nap", "enemy"):
                return self._json({"error": "relation must be ally|nap|enemy"}, 400)
            conn.execute(
                "INSERT INTO diplomacy(tribe_tag, relation) VALUES(?, ?) "
                "ON CONFLICT(tribe_tag) DO UPDATE SET relation = excluded.relation",
                (tag, relation))
        else:
            conn.execute("DELETE FROM diplomacy WHERE tribe_tag = ?", (tag,))
        conn.commit()
        _reset_ai()
        self._json({"ok": True})

    def _chat(self, body: dict):
        message = (body.get("message") or "").strip()
        if not message:
            return self._json({"error": "empty message"}, 400)

        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()

        def emit(obj):
            data = (json.dumps(obj) + "\n").encode()
            self.wfile.write(f"{len(data):X}\r\n".encode() + data + b"\r\n")
            self.wfile.flush()

        try:
            ai = _get_ai()
            ai.ask(message,
                   on_text=lambda t: emit({"type": "text", "text": t}),
                   on_tool=lambda name, args: emit({"type": "tool", "name": name,
                                                    "input": args}))
            emit({"type": "done"})
        except BrokenPipeError:
            return
        except Exception as e:
            hint = ""
            msg = str(e)
            if "api_key" in msg or "authentication" in msg.lower() or "401" in msg:
                hint = " — add your Anthropic API key in Settings."
            try:
                emit({"type": "error", "message": f"{type(e).__name__}: {msg}{hint}"})
            except BrokenPipeError:
                return
        try:
            self.wfile.write(b"0\r\n\r\n")
        except BrokenPipeError:
            pass


def serve(port: int = 8765, open_browser: bool = True):
    cfg = config_mod.load()
    db.connect(cfg.db_path).commit()  # create db/schema on first run
    if not Path(config_mod.CONFIG_FILE).exists():
        config_mod.save(cfg)

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}"
    print(f"GAiL war room: {url}   (Ctrl-C to stop)")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
