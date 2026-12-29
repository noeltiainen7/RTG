"""Run RTG with my real data.

python server.py           only this computer can open it
python server.py --phone   my phone can open it too, on the same Wi-Fi

Health data is private, so every page needs the key in data/key.txt. The link printed
at the start already has it.
"""
import argparse
import http.cookies
import json
import os
import pathlib
import secrets
import socket
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import google_health
import scores

HERE = pathlib.Path(__file__).parent
DATA = HERE / "data"
KEY_FILE = DATA / "key.txt"
STATE_FILE = DATA / "state.json"    # tags, weights, workouts and goals
HEALTH_FILE = DATA / "health.json"  # the last answer from Google
BACKUPS = 14                        # days of state.json to keep
PORT = 8000
FRESH_SECONDS = 5 * 60
MAX_PICTURE = 12_000_000
MAX_STATE = 2_000_000
IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp")

state_lock = threading.Lock()
health_lock = threading.Lock()


def load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def store(path, value):
    """Write to a temporary file first, so a crash can't leave half a file."""
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value), encoding="utf-8")
    os.replace(temporary, path)


def get_health():
    """Ask Google at most every five minutes. If that fails, use the last answer."""
    with health_lock:
        if HEALTH_FILE.exists() and time.time() - HEALTH_FILE.stat().st_mtime < FRESH_SECONDS:
            return load(HEALTH_FILE, None), None
        try:
            health = google_health.get_everything()
        except google_health.HealthError as error:
            return load(HEALTH_FILE, None), str(error)
        except Exception as error:  # a surprise in the data must not stop the app from opening
            return load(HEALTH_FILE, None), f"Couldn't read Google's answer ({type(error).__name__})."
        missing = health.pop("missing", [])
        old = load(HEALTH_FILE, None) or {}
        for name in missing:
            health[name] = old.get(name, [] if name in ("nights", "workouts") else {})
        store(HEALTH_FILE, health)
        names = {"nights": "sleep", "restingHeartRate": "resting heart rate", "hrv": "heart rate variability",
                 "stepsByDay": "daily steps"}
        problem = "Couldn't update: " + ", ".join(names.get(n, n) for n in missing) + "." if missing else None
        return health, problem


def back_up():
    """Keep one copy of my own notes per day, so a mistake can be undone."""
    copy = DATA / f"state-{time.strftime('%Y-%m-%d')}.json"
    if STATE_FILE.exists() and not copy.exists():
        copy.write_bytes(STATE_FILE.read_bytes())
        for old in sorted(DATA.glob("state-*.json"))[:-BACKUPS]:
            old.unlink()


class App(BaseHTTPRequestHandler):
    key = ""
    timeout = 30  # drop connections that go quiet

    def reply(self, code, body, kind="application/json", extra=()):
        if kind == "application/json":
            body = json.dumps(body)
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind if kind.startswith("image/") else kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        for name, value in extra:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def has_key(self, given):
        return secrets.compare_digest(given.encode(), self.key.encode())

    def allowed(self):
        """The app sends the key as a cookie, the widget sends it as a header."""
        if self.has_key(self.headers.get("Authorization", "").removeprefix("Bearer ")):
            return True
        try:
            cookie = http.cookies.SimpleCookie(self.headers.get("Cookie", "")).get("rtg")
        except http.cookies.CookieError:
            return False
        return bool(cookie) and self.has_key(cookie.value)

    def from_the_app(self):
        """Other sites, and other programs on localhost, must not be able to change anything."""
        origin = urllib.parse.urlparse(self.headers.get("Origin", "")).netloc
        kind = self.headers.get("Content-Type", "").split(";")[0]
        return origin == self.headers.get("Host") and kind == "application/json"

    def send_page(self, extra=()):
        nonce = secrets.token_urlsafe(16)  # only the script with this code may run
        page = (HERE / "index.html").read_text(encoding="utf-8")
        page = page.replace("<html ", "<html data-live ", 1)  # real data instead of the demo
        page = page.replace("<script>", f'<script nonce="{nonce}">')
        rules = (f"default-src 'none'; script-src 'nonce-{nonce}'; connect-src 'self'; img-src 'self' data: blob:; "
                 "style-src 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
                 "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.reply(200, page, "text/html", [("Content-Security-Policy", rules), *extra])

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        if url.path == "/":
            given = urllib.parse.parse_qs(url.query).get("key", [""])[0]
            if self.has_key(given):
                cookie = f"rtg={self.key}; HttpOnly; SameSite=Strict; Path=/; Max-Age=31536000"
                self.send_page([("Set-Cookie", cookie)])
            elif self.allowed():
                self.send_page()
            else:
                self.reply(403, "Open RTG with the full link that server.py prints.", "text/plain")
        elif url.path == "/icon.png":  # the phone asks for the icon without the key
            self.reply(200, (HERE / "icon.png").read_bytes(), "image/png")
        elif not self.allowed():
            self.reply(403, {"error": "Open RTG with the full link that server.py prints."})
        elif url.path == "/api/data":
            health, problem = get_health()
            with state_lock:
                saved = load(STATE_FILE, {"rev": 0, "state": None})
            self.reply(200, {"health": health, "problem": problem, **saved})
        elif url.path == "/api/widget":
            health, problem = get_health()
            with state_lock:
                state = load(STATE_FILE, {"state": None})["state"]
            if health:
                self.reply(200, scores.widget(health, state))
            else:
                self.reply(503, {"error": problem})
        elif url.path == "/widget.js":
            code = (HERE / "widget.js").read_text(encoding="utf-8").replace("KEY_GOES_HERE", self.key)
            self.reply(200, code, "text/plain")
        else:
            self.reply(404, {"error": "Not found"})

    def do_POST(self):
        if not self.allowed():
            return self.reply(403, {"error": "Open RTG with the full link that server.py prints."})
        if not self.from_the_app():
            return self.reply(403, {"error": "Only the app itself can do that."})
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= (MAX_PICTURE if self.path == "/api/workout" else MAX_STATE):
                self.close_connection = True
                return self.reply(413, {"error": "That file is too big."})
            sent = json.loads(self.rfile.read(size))
            if self.path == "/api/state":
                self.save_state(sent["rev"], sent["state"])
            elif self.path == "/api/workout":
                self.read_picture(sent["image"], sent["type"])
            else:
                self.reply(404, {"error": "Not found"})
        except (ValueError, KeyError, TypeError):
            self.reply(400, {"error": "The app sent something the server didn't understand."})

    def save_state(self, rev, state):
        if not isinstance(state, dict):
            raise ValueError
        with state_lock:
            saved = load(STATE_FILE, {"rev": 0, "state": None})
            if rev != saved["rev"]:  # another device saved in between
                return self.reply(409, saved)
            back_up()
            store(STATE_FILE, {"rev": rev + 1, "state": state})
        self.reply(200, {"rev": rev + 1})

    def read_picture(self, image, kind):
        if kind not in IMAGE_TYPES or not isinstance(image, str):
            raise ValueError
        import read_workout  # only needed here, so the app also runs without the anthropic package
        try:
            self.reply(200, read_workout.read_workout(image, kind))
        except read_workout.ReadingError as error:
            self.reply(502, {"error": str(error)})

    def log_message(self, *args):
        pass  # the default log would print the key


class Server(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"  # on Windows this would let another program share the port


def get_key():
    if not KEY_FILE.exists():
        KEY_FILE.write_text(secrets.token_urlsafe(24), encoding="utf-8")
    return KEY_FILE.read_text(encoding="utf-8").strip()


def wifi_address():
    """Find this computer's address on the Wi-Fi. Nothing is actually sent."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("192.0.2.1", 9))
        return probe.getsockname()[0]


def main():
    options = argparse.ArgumentParser(description="Run RTG with real data")
    options.add_argument("--phone", action="store_true", help="let my phone open it on the same Wi-Fi")
    options.add_argument("--no-browser", action="store_true", help="don't open the browser")
    options = options.parse_args()
    DATA.mkdir(exist_ok=True)
    App.key = get_key()
    try:
        server = Server(("0.0.0.0" if options.phone else "127.0.0.1", PORT), App)
    except OSError:
        raise SystemExit(f"Port {PORT} is busy. Is RTG already running in another window?")
    here = f"http://localhost:{PORT}/?key={App.key}"
    print("RTG is running. Press Ctrl+C to stop it.\n\nOn this computer:\n" + here)
    if options.phone:
        print(f"\nOn your phone (same Wi-Fi):\nhttp://{wifi_address()}:{PORT}/?key={App.key}")
    if not options.no_browser:
        webbrowser.open(here)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
