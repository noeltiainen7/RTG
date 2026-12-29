"""Log in with Google and download my recent sleep from the Google Health API.

First run: opens the browser so I can log in, then saves the login to token.json.
Later runs: reuse token.json, so no browser is needed.
The answer from Google is saved as it is to data/sleep.json.

client_secret.json, token.json and data/ are private and are in .gitignore.
"""
import datetime
import json
import pathlib
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = pathlib.Path(__file__).parent
SECRET_FILE = HERE / "client_secret.json"
TOKEN_FILE = HERE / "token.json"
SLEEP_FILE = HERE / "data" / "sleep.json"

LOGIN_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API_URL = "https://health.googleapis.com/v4/users/me"
PORT = 8765
REDIRECT = f"http://localhost:{PORT}/callback"
SCOPES = " ".join(
    "https://www.googleapis.com/auth/googlehealth." + name
    for name in (
        "sleep.readonly",
        "activity_and_fitness.readonly",
        "health_metrics_and_measurements.readonly",
    )
)


def send(url, form=None, token=None):
    """Send a request and return the JSON answer. With a form it is a POST."""
    body = urllib.parse.urlencode(form).encode() if form else None
    request = urllib.request.Request(url, data=body, headers={"Accept": "application/json"})
    if token:
        request.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        sys.exit(f"Google answered with error {error.code}:\n{error.read().decode(errors='replace')}")
    except urllib.error.URLError as error:
        sys.exit(f"Could not reach Google: {error.reason}")


def load_client():
    if not SECRET_FILE.exists():
        sys.exit(f"Put the file you downloaded from Google here:\n{SECRET_FILE}")
    client = json.loads(SECRET_FILE.read_text(encoding="utf-8")).get("web")
    if not client:
        sys.exit("client_secret.json is not for a 'Web application' client.")
    return client


def save_token(token):
    token["expires_at"] = time.time() + token["expires_in"] - 60
    TOKEN_FILE.write_text(json.dumps(token, indent=2), encoding="utf-8")


def log_in(client):
    """Open Google's login page and wait for the browser to come back with a code."""
    state = secrets.token_urlsafe(24)  # proves that the answer belongs to this login
    result = {}

    class Callback(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urllib.parse.urlparse(self.path)
            query = dict(urllib.parse.parse_qsl(url.query))
            if url.path != "/callback" or query.get("state") != state:
                self.send_error(404)
                return
            result.update(query)
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Done. You can close this tab and go back to the terminal.")

        def log_message(self, *args):
            pass  # the default log would print the login code

    address = LOGIN_URL + "?" + urllib.parse.urlencode({
        "client_id": client["client_id"],
        "redirect_uri": REDIRECT,
        "response_type": "code",
        "scope": SCOPES,
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    })
    with HTTPServer(("localhost", PORT), Callback) as server:
        print("Opening Google's login page. If nothing opens, use this link:\n" + address)
        webbrowser.open(address)
        while not result:
            server.handle_request()
    if "code" not in result:
        sys.exit("Login was not finished: " + result.get("error", "no code from Google"))
    save_token(send(TOKEN_URL, {
        "client_id": client["client_id"],
        "client_secret": client["client_secret"],
        "code": result["code"],
        "redirect_uri": REDIRECT,
        "grant_type": "authorization_code",
    }))


def get_access_token():
    client = load_client()
    if not TOKEN_FILE.exists():
        log_in(client)
    token = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
    if time.time() > token["expires_at"]:
        new = send(TOKEN_URL, {
            "client_id": client["client_id"],
            "client_secret": client["client_secret"],
            "refresh_token": token["refresh_token"],
            "grant_type": "refresh_token",
        })
        token.update(new)
        save_token(token)
    return token["access_token"]


def get_sleep(access_token, days=7):
    first_day = datetime.date.today() - datetime.timedelta(days=days)
    query = urllib.parse.urlencode({
        "dataSourceFamily": "users/me/dataSourceFamilies/google-wearables",
        "filter": f'sleep.interval.civil_end_time >= "{first_day}"',
    })
    return send(f"{API_URL}/dataTypes/sleep/dataPoints:reconcile?{query}", token=access_token)


if __name__ == "__main__":
    sleep = get_sleep(get_access_token())
    SLEEP_FILE.parent.mkdir(exist_ok=True)
    SLEEP_FILE.write_text(json.dumps(sleep, indent=2), encoding="utf-8")
    print(f"Got {len(sleep.get('dataPoints', []))} sleep records. Saved to {SLEEP_FILE}")
