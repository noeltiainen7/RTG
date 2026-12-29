"""Log in with Google and read my Fitbit data from the Google Health API.

First run: opens the browser so I can log in, then saves the login to token.json.
Later runs: reuse token.json, so no browser is needed.

client_secret.json, token.json and data/ are private and are in .gitignore.
"""
import base64
import concurrent.futures
import datetime as dt
import hashlib
import json
import os
import pathlib
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = pathlib.Path(__file__).parent
SECRET_FILE = HERE / "client_secret.json"
TOKEN_FILE = HERE / "token.json"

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


class HealthError(Exception):
    """Something went wrong that I should be told about in plain words."""


class LoginNeeded(HealthError):
    """The saved login is missing or too old."""


def send(url, form=None, token=None, body=None):
    """Send a request and return the JSON answer. With a form or a body it is a POST."""
    headers = {"Accept": "application/json"}
    data = None
    if form:
        data = urllib.parse.urlencode(form).encode()
    if body:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=30) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        text = error.read().decode(errors="replace")
        if error.code == 401 or "invalid_grant" in text:
            raise LoginNeeded("The Google login has run out. Run: python google_health.py") from None
        raise HealthError(f"Google answered with error {error.code}: {text[:300]}") from None
    except OSError as error:
        raise HealthError(f"Could not reach Google: {error}") from None


def load_client():
    if not SECRET_FILE.exists():
        raise HealthError(f"Put the file you downloaded from Google here:\n{SECRET_FILE}")
    client = json.loads(SECRET_FILE.read_text(encoding="utf-8")).get("web")
    if not client:
        raise HealthError("client_secret.json is not for a 'Web application' client.")
    return client


def save_token(token):
    token["expires_at"] = time.time() + token["expires_in"] - 60
    temporary = TOKEN_FILE.with_suffix(".tmp.json")  # a crash can't leave half a login behind
    temporary.write_text(json.dumps(token, indent=2), encoding="utf-8")
    os.replace(temporary, TOKEN_FILE)


def log_in(client):
    """Open Google's login page and wait for the browser to come back with a code."""
    state = secrets.token_urlsafe(24)  # proves that the answer belongs to this login
    verifier = secrets.token_urlsafe(48)  # PKCE: a stolen login code is useless without this
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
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
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })
    class Server(HTTPServer):
        allow_reuse_address = os.name != "nt"  # on Windows this would let another program share the port

    with Server(("localhost", PORT), Callback) as server:
        print("Opening Google's login page. If nothing opens, use this link:\n" + address)
        webbrowser.open(address)
        while not result:
            server.handle_request()
    if "code" not in result:
        raise HealthError("Login was not finished: " + result.get("error", "no code from Google"))
    save_token(send(TOKEN_URL, {
        "client_id": client["client_id"],
        "client_secret": client["client_secret"],
        "code": result["code"],
        "code_verifier": verifier,
        "redirect_uri": REDIRECT,
        "grant_type": "authorization_code",
    }))


def get_access_token():
    client = load_client()
    if not TOKEN_FILE.exists():
        raise LoginNeeded("Not logged in to Google yet. Run: python google_health.py")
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


# ---- reading the data ----

WEARABLE = "users/me/dataSourceFamilies/google-wearables"


def points(token, kind, condition, reconcile=False):
    """Get every data point of one kind, page by page."""
    query = {"filter": condition}
    if reconcile:
        query["dataSourceFamily"] = WEARABLE
    found = []
    while True:
        address = f"{API_URL}/dataTypes/{kind}/dataPoints{':reconcile' if reconcile else ''}?"
        answer = send(address + urllib.parse.urlencode(query), token=token)
        found += answer.get("dataPoints", [])
        if not answer.get("nextPageToken"):
            return found
        query["pageToken"] = answer["nextPageToken"]


def local(moment, offset):
    """Turn Google's UTC time and offset ("7200s") into the clock time I lived in."""
    utc = dt.datetime.fromisoformat(moment.replace("Z", "+00:00")).replace(tzinfo=None)
    return utc + dt.timedelta(seconds=int(offset.rstrip("s")))


def date_text(date):
    return f"{date['year']}-{date['month']:02}-{date['day']:02}"


def minutes(seconds_text):
    return float(seconds_text.rstrip("s")) / 60


def get_nights(token, first_day):
    nights = {}
    for point in points(token, "sleep", f'sleep.interval.civil_end_time >= "{first_day}"', reconcile=True):
        sleep = point["sleep"]
        summary = sleep.get("summary", {})
        if sleep.get("type") != "STAGES" or not sleep.get("stages") or "minutesAsleep" not in summary:
            continue  # short naps have no stages, so they can't be scored
        start = local(sleep["interval"]["startTime"], sleep["interval"]["startUtcOffset"])
        end = local(sleep["interval"]["endTime"], sleep["interval"]["endUtcOffset"])
        total = {s["type"]: int(s["minutes"]) for s in summary.get("stagesSummary", [])}
        night = {
            "date": end.date().isoformat(),
            "start": start.isoformat(timespec="minutes"),
            "end": end.isoformat(timespec="minutes"),
            "asleep": int(summary["minutesAsleep"]),  # Google sends numbers as text
            "awake": int(summary.get("minutesAwake", 0)),
            "deep": total.get("DEEP", 0),
            "rem": total.get("REM", 0),
            "stages": [
                [s["type"], round((local(s["endTime"], s["endUtcOffset"])
                                   - local(s["startTime"], s["startUtcOffset"])).total_seconds() / 60, 1)]
                for s in sleep["stages"]
            ],
        }
        # Two sleeps on one day: keep the longer one as the night
        if night["asleep"] > nights.get(night["date"], {"asleep": 0})["asleep"]:
            nights[night["date"]] = night
    return [nights[day] for day in sorted(nights)]


def get_resting_heart_rate(token, first_day):
    result = {}
    for point in points(token, "daily-resting-heart-rate", f'daily_resting_heart_rate.date >= "{first_day}"'):
        day = point["dailyRestingHeartRate"]
        # Days without sleep data give a much higher number, so they can't be compared
        if day.get("dailyRestingHeartRateMetadata", {}).get("calculationMethod") == "WITH_SLEEP":
            result[date_text(day["date"])] = int(day["beatsPerMinute"])
    return result


def get_hrv(token, first_day):
    result = {}
    for point in points(token, "daily-heart-rate-variability", f'daily_heart_rate_variability.date >= "{first_day}"'):
        day = point["dailyHeartRateVariability"]
        if "averageHeartRateVariabilityMilliseconds" in day:
            result[date_text(day["date"])] = round(day["averageHeartRateVariabilityMilliseconds"])
    return result


def get_steps_by_hour(token, today):
    """Steps for each hour since yesterday, so a day that goes past midnight still counts."""
    midnight = dt.datetime.combine(today - dt.timedelta(days=1), dt.time()).astimezone()
    window = {
        "startTime": midnight.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "endTime": (midnight + dt.timedelta(days=2)).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    answer = send(f"{API_URL}/dataTypes/steps/dataPoints:rollUp", token=token,
                  body={"range": window, "windowSize": "3600s", "dataSourceFamily": WEARABLE})
    hours = {}
    for point in answer.get("rollupDataPoints", []):
        start = dt.datetime.fromisoformat(point["startTime"].replace("Z", "+00:00")).astimezone()
        hour = start.strftime("%Y-%m-%dT%H")
        hours[hour] = hours.get(hour, 0) + int(point.get("steps", {}).get("countSum", 0))
    return hours


def get_steps_by_day(token, first_day, today):
    def midnight(day):
        return {"date": {"year": day.year, "month": day.month, "day": day.day}, "time": {}}

    answer = send(f"{API_URL}/dataTypes/steps/dataPoints:dailyRollUp", token=token, body={
        "range": {"start": midnight(first_day), "end": midnight(today + dt.timedelta(days=1))},
        "windowSizeDays": 1, "dataSourceFamily": WEARABLE})
    return {date_text(point["civilStartTime"]["date"]): int(point.get("steps", {}).get("countSum", 0))
            for point in answer.get("rollupDataPoints", [])}


def get_workouts(token, first_day):
    result = []
    for point in points(token, "exercise", f'exercise.interval.civil_start_time >= "{first_day}"'):
        workout = point["exercise"]
        interval = workout["interval"]
        start = local(interval["startTime"], interval["startUtcOffset"])
        end = local(interval["endTime"], interval["endUtcOffset"])
        zones = workout.get("metricsSummary", {}).get("heartRateZoneDurations", {})
        result.append({
            "start": start.isoformat(timespec="minutes"),
            "end": end.isoformat(timespec="minutes"),
            "type": workout.get("exerciseType", "WORKOUT"),
            "minutes": round((end - start).total_seconds() / 60),
            "zones": {name: round(minutes(zones.get(name + "Time", "0s")), 1)
                      for name in ("light", "moderate", "vigorous", "peak")},
        })
    return sorted(result, key=lambda w: w["start"])


def get_weights(token, first_day):
    result = {}
    for point in points(token, "weight", f'weight.sample_time.civil_time >= "{first_day}"'):
        weight = point["weight"]
        when = local(weight["sampleTime"]["physicalTime"], weight["sampleTime"]["utcOffset"])
        result[when.date().isoformat()] = round(weight["weightGrams"] / 1000, 1)
    return result


def get_everything():
    """Collect what the app needs. The questions to Google are sent at the same time."""
    token = get_access_token()
    now = dt.datetime.now()
    month_ago = now.date() - dt.timedelta(days=30)
    with concurrent.futures.ThreadPoolExecutor(7) as pool:
        jobs = {
            "nights": pool.submit(get_nights, token, month_ago),
            "restingHeartRate": pool.submit(get_resting_heart_rate, token, month_ago),
            "hrv": pool.submit(get_hrv, token, month_ago),
            "steps": pool.submit(get_steps_by_hour, token, now.date()),
            "stepsByDay": pool.submit(get_steps_by_day, token, now.date() - dt.timedelta(days=13), now.date()),
            "workouts": pool.submit(get_workouts, token, month_ago),
            "weights": pool.submit(get_weights, token, now.date() - dt.timedelta(days=60)),
        }
    data, missing = {}, []
    for name, job in jobs.items():
        try:
            data[name] = job.result()
        except LoginNeeded:
            raise
        except (HealthError, LookupError, TypeError, ValueError, AttributeError) as error:
            missing.append((name, error))  # one odd answer shouldn't hide everything else
    if not data:
        known = [str(error) for _, error in missing if isinstance(error, HealthError)]
        raise HealthError(known[0] if known else "Google's answers looked different than expected.")
    data["missing"] = [name for name, _ in missing]
    data["updated"] = now.isoformat(timespec="minutes")
    return data


if __name__ == "__main__":
    try:
        try:
            get_access_token()
        except LoginNeeded:
            log_in(load_client())
        data = get_everything()
        print(f"Logged in. Google has {len(data['nights'])} scored nights and "
              f"{len(data['workouts'])} workouts from the last month.\nNow run: python server.py")
    except HealthError as error:
        raise SystemExit(str(error))
