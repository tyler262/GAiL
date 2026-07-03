"""Multi-user support for server mode: accounts, sessions, AI spend budgets.

Local mode stays open: as long as no users exist, no login is required and
usage is tracked under 'leader'. The moment an account is created (server
setup), the war room requires login. Passwords are scrypt-hashed; sessions are
HMAC-signed cookies with a secret generated into the database.
"""

import hashlib
import hmac
import json
import os
import sqlite3
import time
from datetime import datetime, timezone

from . import db

SESSION_TTL = 14 * 24 * 3600  # 14 days

# claude-opus-4-8 pricing per token (USD)
PRICE_IN = 5.00 / 1e6
PRICE_OUT = 25.00 / 1e6
PRICE_CACHE_READ = 0.50 / 1e6
PRICE_CACHE_WRITE = 6.25 / 1e6


def _secret(conn: sqlite3.Connection) -> bytes:
    s = db.get_meta(conn, "session_secret", "")
    if not s:
        s = os.urandom(32).hex()
        db.set_meta(conn, "session_secret", s)
        conn.commit()
    return bytes.fromhex(s)


def _hash_password(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def enabled(conn: sqlite3.Connection) -> bool:
    """Login is required once any account exists."""
    return conn.execute("SELECT COUNT(*) n FROM users").fetchone()["n"] > 0


def add_user(conn: sqlite3.Connection, username: str, password: str,
             is_admin: bool = False, daily_budget_usd: float = 3.0):
    username = username.strip().lower()
    if not username or not password:
        raise ValueError("username and password required")
    if len(password) < 8:
        raise ValueError("password must be at least 8 characters")
    salt = os.urandom(16)
    conn.execute(
        "INSERT INTO users(username,pass_hash,salt,is_admin,daily_budget_usd,created_at) "
        "VALUES(?,?,?,?,?,?) ON CONFLICT(username) DO UPDATE SET "
        "pass_hash=excluded.pass_hash, salt=excluded.salt, is_admin=excluded.is_admin, "
        "daily_budget_usd=excluded.daily_budget_usd",
        (username, _hash_password(password, salt), salt.hex(), int(is_admin),
         float(daily_budget_usd), datetime.now(timezone.utc).isoformat(timespec="seconds")))
    conn.commit()


def remove_user(conn: sqlite3.Connection, username: str):
    conn.execute("DELETE FROM users WHERE username = ?", (username.strip().lower(),))
    conn.commit()


def verify_password(conn: sqlite3.Connection, username: str, password: str):
    row = conn.execute("SELECT * FROM users WHERE username = ?",
                       (username.strip().lower(),)).fetchone()
    if not row:
        return None
    calc = _hash_password(password, bytes.fromhex(row["salt"]))
    if hmac.compare_digest(calc, row["pass_hash"]):
        return dict(row)
    return None


def make_token(conn: sqlite3.Connection, username: str) -> str:
    expiry = str(int(time.time()) + SESSION_TTL)
    payload = f"{username}|{expiry}"
    sig = hmac.new(_secret(conn), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}|{sig}"


def check_token(conn: sqlite3.Connection, token: str):
    """Returns the user row for a valid session token, else None."""
    try:
        username, expiry, sig = token.split("|")
    except (ValueError, AttributeError):
        return None
    payload = f"{username}|{expiry}"
    want = hmac.new(_secret(conn), payload.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(want, sig) or int(expiry) < time.time():
        return None
    row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    return dict(row) if row else None


# ── spend tracking ───────────────────────────────────────────────────────────

def estimate_cost(usage: dict) -> float:
    return (usage.get("input_tokens", 0) * PRICE_IN
            + usage.get("output_tokens", 0) * PRICE_OUT
            + usage.get("cache_read_input_tokens", 0) * PRICE_CACHE_READ
            + usage.get("cache_creation_input_tokens", 0) * PRICE_CACHE_WRITE)


def record_usage(conn: sqlite3.Connection, username: str, usage: dict):
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    conn.execute(
        "INSERT INTO ai_usage(username,day,input_tokens,output_tokens,cost_usd) "
        "VALUES(?,?,?,?,?) ON CONFLICT(username,day) DO UPDATE SET "
        "input_tokens = input_tokens + excluded.input_tokens, "
        "output_tokens = output_tokens + excluded.output_tokens, "
        "cost_usd = cost_usd + excluded.cost_usd",
        (username, day, usage.get("input_tokens", 0), usage.get("output_tokens", 0),
         estimate_cost(usage)))
    conn.commit()


def spend_today(conn: sqlite3.Connection, username: str) -> float:
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    row = conn.execute("SELECT cost_usd FROM ai_usage WHERE username=? AND day=?",
                       (username, day)).fetchone()
    return row["cost_usd"] if row else 0.0


def budget_left(conn: sqlite3.Connection, user: dict) -> float:
    """Remaining budget today; admins and local mode get a high default."""
    budget = float(user.get("daily_budget_usd") or 3.0) if user else 1e9
    return budget - spend_today(conn, user["username"] if user else "leader")
