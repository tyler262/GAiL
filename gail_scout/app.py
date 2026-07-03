"""GAiL Scout — clipboard companion for tribe members.

How it works (no login, no game-server requests, nothing against the rules):
  1. The member clicks a section button — Scout opens the right in-game
     overview page in their normal browser, where they're already logged in.
  2. They press Ctrl+A then Ctrl+C on that page.
  3. Scout watches the clipboard, parses the copied page, ticks the section ✓.
  4. One click sends the package to the tribe's Discord intel channel
     (webhook) — or saves it as a file to send any other way.
"""

import json
import os
import sys
import threading
import urllib.request
import uuid
import webbrowser
from datetime import datetime

try:  # GUI deps — present on members' Windows machines; helpers work without
    import tkinter as tk
    from tkinter import filedialog, messagebox
except ImportError:
    tk = None

from gail.intelformat import PARSERS, build_package

CONFIG_FILE = "scout_config.json"

SECTIONS = [
    # key, label, in-game overview URL path, what the member should do
    ("troops", "Troops at home",
     "game.php?screen=overview_villages&mode=units",
     "Open the Troops overview ('Own' tab), Ctrl+A, Ctrl+C"),
    ("support", "Troops in other villages",
     "game.php?screen=overview_villages&mode=units",
     "Same page, switch to the 'In other villages' tab, Ctrl+A, Ctrl+C"),
    ("buildings", "Building levels",
     "game.php?screen=overview_villages&mode=buildings",
     "Open the Buildings overview, Ctrl+A, Ctrl+C"),
    ("incomings", "Incoming attacks",
     "game.php?screen=overview_villages&mode=incomings&subtype=attacks",
     "Open Incomings, Ctrl+A, Ctrl+C (skip if none)"),
    ("commands", "My commands",
     "game.php?screen=overview_villages&mode=commands",
     "Open Commands, Ctrl+A, Ctrl+C (skip if none)"),
]

BG, PANEL, TEXT, DIM, GOLD, GREEN = "#161a21", "#1d232d", "#dde3ec", "#93a0b2", "#e0a458", "#84b56e"


def app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.getcwd()


def load_config() -> dict:
    path = os.path.join(app_dir(), CONFIG_FILE)
    if os.path.exists(path):
        try:
            with open(path) as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError):
            pass
    return {"world": "en154", "player": "", "webhook_url": ""}


def save_config(cfg: dict):
    with open(os.path.join(app_dir(), CONFIG_FILE), "w") as f:
        json.dump(cfg, f, indent=2)


def world_url(world: str) -> str:
    market = "".join(c for c in world if c.isalpha()) or "en"
    domains = {"en": "tribalwars.net", "us": "tribalwars.us", "uk": "tribalwars.co.uk",
               "de": "die-staemme.de", "nl": "tribalwars.nl", "pl": "plemiona.pl"}
    return f"https://{world}.{domains.get(market, 'tribalwars.net')}"


def post_to_discord(webhook_url: str, package: dict) -> None:
    """Upload the package as a file attachment via a Discord webhook (multipart)."""
    filename = f"{package['player'] or 'member'}_{datetime.now():%Y%m%d_%H%M}.gailintel.json"
    file_bytes = json.dumps(package).encode()
    payload = json.dumps({
        "content": f"📦 intel from **{package['player'] or 'unknown'}** — "
                   f"{', '.join(package['sections'].keys()) or 'raw only'}"})
    boundary = uuid.uuid4().hex
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"payload_json\"\r\n"
        f"Content-Type: application/json\r\n\r\n{payload}\r\n"
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"files[0]\"; "
        f"filename=\"{filename}\"\r\nContent-Type: application/json\r\n\r\n"
    ).encode() + file_bytes + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        webhook_url, data=body, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}",
                 "User-Agent": "GAiL-Scout/0.1"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        if resp.status >= 300:
            raise RuntimeError(f"Discord answered {resp.status}")


class ScoutApp:
    def __init__(self):
        self.cfg = load_config()
        self.captured = {}     # section -> parsed rows
        self.raw = {}          # section -> raw clipboard text
        self.armed = None      # section waiting for a clipboard copy
        self.last_clip = ""

        self.root = tk.Tk()
        self.root.title("GAiL Scout — tribe intel collector")
        self.root.configure(bg=BG)
        self.root.geometry("560x600")
        self._build_ui()
        self._poll_clipboard()

    # ── UI ──────────────────────────────────────────────────────────────────

    def _build_ui(self):
        r = self.root
        tk.Label(r, text="⚔️ GAiL Scout", font=("Georgia", 18, "bold"),
                 fg=GOLD, bg=BG).pack(pady=(14, 0))
        tk.Label(r, text="Collect your village data for the tribe — about a minute.",
                 fg=DIM, bg=BG).pack(pady=(0, 10))

        top = tk.Frame(r, bg=PANEL, padx=12, pady=10)
        top.pack(fill="x", padx=14)
        self.player_var = tk.StringVar(value=self.cfg.get("player", ""))
        self.hook_var = tk.StringVar(value=self.cfg.get("webhook_url", ""))
        for label, var, show in (("Your player name", self.player_var, None),
                                 ("Tribe webhook URL", self.hook_var, "•")):
            row = tk.Frame(top, bg=PANEL)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=label, width=18, anchor="w", fg=DIM, bg=PANEL).pack(side="left")
            tk.Entry(row, textvariable=var, show=show, bg="#252d3a", fg=TEXT,
                     insertbackground=TEXT, relief="flat").pack(side="left", fill="x", expand=True)

        body = tk.Frame(r, bg=BG)
        body.pack(fill="both", expand=True, padx=14, pady=10)
        self.rows = {}
        for key, label, path, hint in SECTIONS:
            row = tk.Frame(body, bg=PANEL, padx=10, pady=8)
            row.pack(fill="x", pady=3)
            status = tk.Label(row, text="—", width=3, fg=DIM, bg=PANEL,
                              font=("Segoe UI", 12, "bold"))
            status.pack(side="left")
            info = tk.Frame(row, bg=PANEL)
            info.pack(side="left", fill="x", expand=True)
            tk.Label(info, text=label, anchor="w", fg=TEXT, bg=PANEL,
                     font=("Segoe UI", 10, "bold")).pack(fill="x")
            detail = tk.Label(info, text=hint, anchor="w", fg=DIM, bg=PANEL,
                              font=("Segoe UI", 8))
            detail.pack(fill="x")
            btn = tk.Button(row, text="Open page", bg=GOLD, fg="#1a1408", relief="flat",
                            padx=10, command=lambda k=key, p=path: self._arm(k, p))
            btn.pack(side="right")
            self.rows[key] = {"status": status, "detail": detail, "hint": hint}

        bottom = tk.Frame(r, bg=BG)
        bottom.pack(fill="x", padx=14, pady=(0, 12))
        self.send_btn = tk.Button(bottom, text="📤 Send to tribe (Discord)", bg=GREEN,
                                  fg="#10230d", relief="flat", padx=14, pady=6,
                                  font=("Segoe UI", 10, "bold"), command=self._send)
        self.send_btn.pack(side="left")
        tk.Button(bottom, text="Save to file…", bg="#252d3a", fg=TEXT, relief="flat",
                  padx=12, pady=6, command=self._save_file).pack(side="left", padx=8)
        self.status_var = tk.StringVar(value="Click a section, copy the page, watch it turn green.")
        tk.Label(r, textvariable=self.status_var, fg=DIM, bg=BG,
                 wraplength=520).pack(pady=(0, 10))

    # ── capture flow ────────────────────────────────────────────────────────

    def _arm(self, key: str, path: str):
        self.armed = key
        for k, widgets in self.rows.items():
            if k == key and k not in self.captured:
                widgets["detail"].config(text="… now press Ctrl+A then Ctrl+C on that page",
                                         fg=GOLD)
        self.status_var.set(f"Waiting for you to copy the {key} page…")
        webbrowser.open(f"{world_url(self.cfg.get('world', 'en154'))}/{path}")

    def _poll_clipboard(self):
        try:
            clip = self.root.clipboard_get()
        except tk.TclError:
            clip = ""
        if clip and clip != self.last_clip and self.armed and len(clip) > 80:
            self.last_clip = clip
            self._capture(self.armed, clip)
        self.root.after(700, self._poll_clipboard)

    def _capture(self, key: str, text: str):
        rows = PARSERS[key](text)
        self.raw[key] = text
        widgets = self.rows[key]
        if rows:
            self.captured[key] = rows
            widgets["status"].config(text="✓", fg=GREEN)
            widgets["detail"].config(text=f"parsed {len(rows)} rows ✓ (re-copy to redo)",
                                     fg=GREEN)
            self.status_var.set(f"{key}: {len(rows)} rows captured. Next section!")
        else:
            widgets["status"].config(text="!", fg=GOLD)
            widgets["detail"].config(
                text="couldn't parse — raw text will be sent anyway (leader can fix)", fg=GOLD)
            self.status_var.set(f"{key}: parse failed, but the raw copy is kept and sent.")
        self.armed = None

    # ── output ──────────────────────────────────────────────────────────────

    def _package(self) -> dict:
        self.cfg["player"] = self.player_var.get().strip()
        self.cfg["webhook_url"] = self.hook_var.get().strip()
        save_config(self.cfg)
        return build_package(self.cfg.get("world", "en154"), self.cfg["player"],
                             self.captured, self.raw)

    def _send(self):
        pkg = self._package()
        if not pkg["player"]:
            messagebox.showwarning("GAiL Scout", "Enter your player name first.")
            return
        if not self.cfg["webhook_url"].startswith("https://"):
            messagebox.showwarning("GAiL Scout",
                                   "Paste the tribe webhook URL (your leader gives you this).")
            return
        if not self.captured and not self.raw:
            messagebox.showwarning("GAiL Scout", "Capture at least one section first.")
            return
        self.send_btn.config(state="disabled", text="sending…")

        def work():
            try:
                post_to_discord(self.cfg["webhook_url"], pkg)
                msg, ok = "Sent to the tribe ✓ — you're done.", True
            except Exception as e:
                msg, ok = f"Send failed: {e} — use 'Save to file…' instead.", False
            self.root.after(0, lambda: (
                self.status_var.set(msg),
                self.send_btn.config(state="normal",
                                     text="📤 Send to tribe (Discord)")))
        threading.Thread(target=work, daemon=True).start()

    def _save_file(self):
        pkg = self._package()
        if not self.captured and not self.raw:
            messagebox.showwarning("GAiL Scout", "Capture at least one section first.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".json",
            initialfile=f"{pkg['player'] or 'member'}_intel.gailintel.json",
            filetypes=[("GAiL intel", "*.json")])
        if path:
            with open(path, "w") as f:
                json.dump(pkg, f, indent=2)
            self.status_var.set(f"Saved. Send that file to your leader. ({path})")

    def run(self):
        self.root.mainloop()


def main():
    if tk is None:
        sys.exit("GAiL Scout needs tkinter (included with Python on Windows).")
    ScoutApp().run()


if __name__ == "__main__":
    main()
