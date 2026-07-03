"""Local war-room server: serves the UI and a small JSON API.

Modes:
- Local (default): binds 127.0.0.1, no login required while no accounts exist.
- Server: create accounts (`python -m gail user add ...`) and the whole UI goes
  behind login with per-user daily AI budgets. Deploy guide: docs/SERVER.md.

Chat responses stream back as NDJSON lines over chunked HTTP.
"""

import json
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import auth
from . import config as config_mod
from . import db, discord_ingest, importers, twdata
from .webui import HTML, LOGIN_HTML

_ais = {}             # username -> GailAI conversation
_ai_lock = threading.Lock()
_sync_lock = threading.Lock()


def _reset_ai(username=None):
    with _ai_lock:
        if username:
            _ais.pop(username, None)
        else:
            _ais.clear()


def _get_ai(username: str):
    with _ai_lock:
        if username not in _ais:
            from .ai import GailAI
            _ais[username] = GailAI(config_mod.load())
        return _ais[username]


def _run_sync(cfg, conn, log):
    """World sync + Discord ingest, serialized (UI button and scheduler share it)."""
    with _sync_lock:
        twdata.sync_all(cfg, conn, log=log)
        if cfg.discord_bot_token and cfg.discord_channel_id:
            result = discord_ingest.ingest(cfg, conn, log=log)
            log(f"Discord intel: {result}")
        _reset_ai()  # new data -> fresh briefings


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    # ── plumbing ────────────────────────────────────────────────────────────

    def _json(self, obj, status=200, cookie=None):
        body = json.dumps(obj, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body)

    def _html(self, text: str):
        body = text.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        return json.loads(self.rfile.read(length) or b"{}")

    def _user(self, conn):
        """Current user dict, or None. In local mode (no accounts) returns the
        implicit 'leader' pseudo-user with admin rights."""
        if not auth.enabled(conn):
            return {"username": "leader", "is_admin": 1, "daily_budget_usd": 1e9,
                    "_local": True}
        cookie = SimpleCookie(self.headers.get("Cookie") or "")
        token = cookie["gail_session"].value if "gail_session" in cookie else ""
        return auth.check_token(conn, token)

    # ── routes ──────────────────────────────────────────────────────────────

    def do_GET(self):
        url = urlparse(self.path)
        conn = db.connect(config_mod.load().db_path)
        user = self._user(conn)
        if url.path == "/":
            return self._html(HTML if user else LOGIN_HTML)
        if not user:
            return self._json({"error": "login required"}, 401)
        if url.path == "/api/state":
            self._json(self._state(conn, user))
        elif url.path == "/api/tribes":
            q = (parse_qs(url.query).get("q") or [""])[0]
            self._json({"tribes": self._search_tribes(conn, q)})
        elif url.path == "/api/packages":
            rows = conn.execute(
                "SELECT id,player,captured_at,world,sections,source,imported_at "
                "FROM intel_packages ORDER BY id DESC LIMIT 50").fetchall()
            self._json({"packages": [dict(r) for r in rows]})
        elif url.path == "/api/users":
            if not user.get("is_admin"):
                return self._json({"error": "admin only"}, 403)
            rows = conn.execute(
                "SELECT username,is_admin,daily_budget_usd,created_at FROM users").fetchall()
            users = []
            for r in rows:
                d = dict(r)
                d["spent_today"] = round(auth.spend_today(conn, r["username"]), 2)
                users.append(d)
            self._json({"users": users})
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        url = urlparse(self.path)
        try:
            body = self._read_body()
            conn = db.connect(config_mod.load().db_path)

            if url.path == "/api/login":
                return self._login(conn, body)

            user = self._user(conn)
            if not user:
                return self._json({"error": "login required"}, 401)

            if url.path == "/api/logout":
                self._json({"ok": True},
                           cookie="gail_session=; Path=/; Max-Age=0; HttpOnly")
            elif url.path == "/api/settings":
                self._require_admin(user)
                self._save_settings(body)
            elif url.path == "/api/sync":
                self._require_admin(user)
                cfg = config_mod.load()
                logs = []
                _run_sync(cfg, conn, logs.append)
                self._json({"ok": True, "log": logs})
            elif url.path == "/api/ingest/discord":
                self._require_admin(user)
                cfg = config_mod.load()
                result = discord_ingest.ingest(cfg, conn)
                _reset_ai()
                self._json(result, 200 if not result.get("error") else 400)
            elif url.path.startswith("/api/import/package"):
                self._import_package(conn, body)
            elif url.path.startswith("/api/import/"):
                self._require_admin(user)
                self._import(conn, url.path.rsplit("/", 1)[-1], body)
            elif url.path == "/api/diplomacy":
                self._require_admin(user)
                self._diplomacy(conn, body)
            elif url.path == "/api/users":
                self._require_admin(user)
                self._users_admin(conn, body)
            elif url.path == "/api/chat":
                self._chat(conn, user, body)
            elif url.path == "/api/chat/reset":
                _reset_ai(user["username"])
                self._json({"ok": True})
            else:
                self._json({"error": "not found"}, 404)
        except PermissionError as e:
            self._json({"error": str(e)}, 403)
        except BrokenPipeError:
            pass
        except Exception as e:
            try:
                self._json({"error": f"{type(e).__name__}: {e}"}, 500)
            except BrokenPipeError:
                pass

    @staticmethod
    def _require_admin(user):
        if not user.get("is_admin"):
            raise PermissionError("admin only")

    # ── handlers ────────────────────────────────────────────────────────────

    def _login(self, conn, body):
        user = auth.verify_password(conn, body.get("username", ""),
                                    body.get("password", ""))
        if not user:
            time.sleep(0.8)  # slow down guessing
            return self._json({"error": "wrong username or password"}, 401)
        token = auth.make_token(conn, user["username"])
        self._json({"ok": True},
                   cookie=f"gail_session={token}; Path=/; Max-Age={auth.SESSION_TTL}; "
                          f"HttpOnly; SameSite=Lax")

    def _state(self, conn, user) -> dict:
        cfg = config_mod.load()
        counts = {t: conn.execute(f"SELECT COUNT(*) n FROM {t}").fetchone()["n"]
                  for t in ("tribes", "players", "villages", "conquers",
                            "troops", "support", "incomings", "commands", "buildings")}
        diplomacy = [dict(r) for r in conn.execute(
            "SELECT tribe_tag AS tag, relation FROM diplomacy ORDER BY relation, tribe_tag")]
        my_tribe_row = None
        if cfg.my_tribe:
            r = conn.execute("SELECT tag,name,members,villages,points,rank FROM tribes "
                             "WHERE UPPER(tag)=UPPER(?)", (cfg.my_tribe,)).fetchone()
            my_tribe_row = dict(r) if r else None
        import os
        return {
            "config": {
                "world": cfg.world,
                "my_tribe": cfg.my_tribe,
                "server_utc_offset_hours": cfg.server_utc_offset_hours,
                "discord_channel_id": cfg.discord_channel_id,
                "discord_webhook_url": cfg.discord_webhook_url,
                "auto_sync_minutes": cfg.auto_sync_minutes,
            },
            "has_api_key": bool(cfg.anthropic_api_key or os.environ.get("ANTHROPIC_API_KEY")),
            "has_bot_token": bool(cfg.discord_bot_token),
            "last_sync": db.get_meta(conn, "last_sync_utc", ""),
            "counts": counts,
            "diplomacy": diplomacy,
            "my_tribe_row": my_tribe_row,
            "user": {"username": user["username"], "is_admin": bool(user.get("is_admin")),
                     "local_mode": bool(user.get("_local")),
                     "budget_left": (None if user.get("_local")
                                     else round(auth.budget_left(conn, user), 2))},
        }

    def _search_tribes(self, conn, q: str) -> list:
        like = f"%{q}%"
        rows = conn.execute(
            "SELECT tag,name,members,villages,points,rank FROM tribes "
            "WHERE tag LIKE ? OR name LIKE ? ORDER BY rank LIMIT 15", (like, like))
        return [dict(r) for r in rows]

    def _save_settings(self, body: dict):
        cfg = config_mod.load()
        for key in ("world", "my_tribe", "base_url", "discord_channel_id",
                    "discord_webhook_url"):
            if key in body:
                setattr(cfg, key, str(body[key]).strip())
        if "server_utc_offset_hours" in body:
            cfg.server_utc_offset_hours = float(body["server_utc_offset_hours"] or 0)
        if "auto_sync_minutes" in body:
            cfg.auto_sync_minutes = int(body["auto_sync_minutes"] or 0)
        for secret in ("anthropic_api_key", "discord_bot_token"):
            if body.get(secret):  # empty field = keep existing
                setattr(cfg, secret, body[secret].strip())
        config_mod.save(cfg)
        db.connect(cfg.db_path).commit()
        _reset_ai()
        self._json({"ok": True})

    def _import(self, conn, kind: str, body: dict):
        csv_text = body.get("csv", "")
        if not csv_text.strip():
            return self._json({"error": "empty CSV"}, 400)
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

    def _import_package(self, conn, body: dict):
        pkg = body.get("package")
        if isinstance(pkg, str):
            pkg = json.loads(pkg)
        if not (isinstance(pkg, dict) and pkg.get("gail_intel")):
            return self._json({"error": "not a GAiL intel package"}, 400)
        result = importers.import_package(conn, pkg, source="file")
        _reset_ai()
        self._json({"ok": True, **result})

    def _diplomacy(self, conn, body: dict):
        tag = (body.get("tag") or "").strip()
        relation = body.get("relation")
        if not tag:
            return self._json({"error": "tag required"}, 400)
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

    def _users_admin(self, conn, body: dict):
        action = body.get("action", "add")
        if action == "add":
            auth.add_user(conn, body.get("username", ""), body.get("password", ""),
                          is_admin=bool(body.get("is_admin")),
                          daily_budget_usd=float(body.get("daily_budget_usd") or 3.0))
        elif action == "remove":
            auth.remove_user(conn, body.get("username", ""))
        else:
            return self._json({"error": "unknown action"}, 400)
        self._json({"ok": True})

    def _chat(self, conn, user, body: dict):
        message = (body.get("message") or "").strip()
        if not message:
            return self._json({"error": "empty message"}, 400)
        if not user.get("_local") and auth.budget_left(conn, user) <= 0:
            return self._json({"error": "daily AI budget used up — resets at midnight UTC; "
                                        "ask an admin to raise it"}, 429)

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
            ai = _get_ai(user["username"])
            ai.ask(message,
                   on_text=lambda t: emit({"type": "text", "text": t}),
                   on_tool=lambda name, args: emit({"type": "tool", "name": name,
                                                    "input": args}))
            auth.record_usage(conn, user["username"], ai.last_usage)
            emit({"type": "done", "cost_usd": round(auth.estimate_cost(ai.last_usage), 3)})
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


def _scheduler(minutes: int):
    """Background world sync + Discord ingest every N minutes (server mode)."""
    while True:
        time.sleep(minutes * 60)
        try:
            cfg = config_mod.load()
            conn = db.connect(cfg.db_path)
            _run_sync(cfg, conn, log=lambda *a: None)
        except Exception as e:
            print(f"[scheduler] sync failed: {e}")


def serve(port: int = 8765, open_browser: bool = True, host: str | None = None):
    cfg = config_mod.load()
    db.connect(cfg.db_path).commit()  # create db/schema on first run
    if not Path(config_mod.CONFIG_FILE).exists():
        config_mod.save(cfg)

    if cfg.auto_sync_minutes > 0:
        threading.Thread(target=_scheduler, args=(cfg.auto_sync_minutes,),
                         daemon=True).start()

    host = host or cfg.listen_host or "127.0.0.1"
    server = ThreadingHTTPServer((host, port), Handler)
    url = f"http://{'127.0.0.1' if host in ('0.0.0.0', '') else host}:{port}"
    print(f"GAiL war room: {url}   (Ctrl-C to stop)")
    if open_browser and host == "127.0.0.1":
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
