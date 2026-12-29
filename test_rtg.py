"""Tests with made-up data. They never contact Google or Claude. Run: python -m unittest"""
import http.client
import json
import pathlib
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

import google_health
import scores
import server

OFFSET = "7200s"  # two hours ahead of UTC


def stage(kind, start, end):
    return {"type": kind, "startTime": start, "startUtcOffset": OFFSET, "endTime": end, "endUtcOffset": OFFSET}


def sleep(start, end, asleep, **changes):
    night = {
        "type": "STAGES",
        "interval": {"startTime": start, "startUtcOffset": OFFSET, "endTime": end, "endUtcOffset": OFFSET},
        "stages": [stage("LIGHT", start, end)],
        "summary": {"minutesAsleep": str(asleep), "minutesAwake": "10",
                    "stagesSummary": [{"type": "DEEP", "minutes": "60"}, {"type": "REM", "minutes": "90"}]},
    }
    return {"sleep": {**night, **changes}}


class ReadingGoogleData(unittest.TestCase):
    def nights(self, *points):
        with mock.patch.object(google_health, "points", return_value=list(points)):
            return google_health.get_nights("token", "2026-01-01")

    def test_times_are_local_and_numbers_are_numbers(self):
        night = self.nights(sleep("2026-01-01T22:30:00Z", "2026-01-02T05:30:00Z", 400))[0]
        self.assertEqual((night["date"], night["start"], night["end"]),
                         ("2026-01-02", "2026-01-02T00:30", "2026-01-02T07:30"))
        self.assertEqual((night["asleep"], night["deep"], night["rem"]), (400, 60, 90))

    def test_the_longest_sleep_of_the_day_is_the_night(self):
        nights = self.nights(sleep("2026-01-02T12:00:00Z", "2026-01-02T14:00:00Z", 110),
                             sleep("2026-01-01T22:00:00Z", "2026-01-02T05:00:00Z", 390))
        self.assertEqual([n["asleep"] for n in nights], [390])

    def test_naps_without_stages_are_skipped(self):
        self.assertEqual(self.nights(sleep("2026-01-02T12:00:00Z", "2026-01-02T12:30:00Z", 25, type="CLASSIC")), [])

    def test_one_broken_answer_does_not_hide_the_rest(self):
        kinds = ("get_nights", "get_resting_heart_rate", "get_steps_by_hour", "get_steps_by_day",
                 "get_workouts", "get_weights")
        with mock.patch.multiple(google_health, get_access_token=lambda: "token",
                                 get_hrv=mock.Mock(side_effect=KeyError("date")),
                                 **{kind: mock.Mock(return_value=["ok"]) for kind in kinds}):
            data = google_health.get_everything()
        self.assertEqual((data["missing"], data["nights"]), (["hrv"], ["ok"]))


HEALTH = {
    "nights": [{"date": "2026-01-07", "start": "2026-01-06T23:00", "end": "2026-01-07T07:00",
                "asleep": 480, "awake": 20, "deep": 100, "rem": 110}],
    "restingHeartRate": {"2026-01-07": 55}, "hrv": {"2026-01-07": 50},
    "steps": {"2026-01-06T12": 5000, "2026-01-07T08": 2000},
    "workouts": [{"start": "2026-01-07T09:00", "end": "2026-01-07T10:00", "type": "STRENGTH_TRAINING", "minutes": 60,
                  "zones": {"light": 40, "moderate": 20, "vigorous": 0, "peak": 0}}],
    "weights": {}, "updated": "2026-01-07T12:00",
}


class WidgetNumbers(unittest.TestCase):
    def test_power_level(self):
        # sleep 95 gives 57, both recovery parts 15; five hours awake take 10, steps 2, the workout 12
        self.assertEqual(scores.sleep_score(HEALTH["nights"][0]), 95)
        self.assertEqual(scores.power_level(HEALTH), 57 + 15 + 15 - 12 - 12)

    def test_the_same_workout_from_two_apps_counts_once(self):
        copy = {**HEALTH["workouts"][0], "start": "2026-01-07T09:05", "minutes": 720,
                "zones": {"light": 0, "moderate": 0, "vigorous": 0, "peak": 0}}
        twice = {**HEALTH, "workouts": [*HEALTH["workouts"], copy]}
        self.assertEqual(scores.power_level(twice), scores.power_level(HEALTH))

    def test_an_old_night_gives_no_power_level(self):
        self.assertIsNone(scores.power_level({**HEALTH, "updated": "2026-01-09T12:00"}))

    def test_steps_and_gym_days(self):
        numbers = scores.widget(HEALTH, None)
        self.assertEqual((numbers["steps"], numbers["gym"], numbers["gymGoal"]), (2000, 1, 4))


class ServerRules(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        data = pathlib.Path(folder.name)
        for name, value in {"DATA": data, "STATE_FILE": data / "state.json", "HEALTH_FILE": data / "health.json"}.items():
            patch = mock.patch.object(server, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        server.App.key = "right-key"
        self.app = ThreadingHTTPServer(("127.0.0.1", 0), server.App)
        self.addCleanup(self.app.server_close)
        self.addCleanup(self.app.shutdown)
        threading.Thread(target=self.app.serve_forever, daemon=True).start()
        self.host = f"127.0.0.1:{self.app.server_port}"

    def ask(self, method, path, body=None, key="right-key", origin=None, kind="application/json"):
        headers = {"Content-Type": kind, "Origin": origin or f"http://{self.host}", "Cookie": f"rtg={key}"}
        connection = http.client.HTTPConnection(self.host, timeout=10)
        self.addCleanup(connection.close)
        connection.request(method, path, json.dumps(body) if body is not None else None, headers)
        answer = connection.getresponse()
        return answer.status, answer.read(), answer.headers

    def save(self, rev, **options):
        return self.ask("POST", "/api/state", {"rev": rev, "state": {"stepGoal": 9000}}, **options)[0]

    def test_nothing_opens_without_the_key(self):
        for path in ("/", "/api/data"):
            self.assertEqual(self.ask("GET", path, key="wrong")[0], 403)
        self.assertEqual(self.save(0, key="wrong"), 403)

    def test_the_widget_needs_the_key_too(self):
        server.store(server.HEALTH_FILE, HEALTH)
        for key, expected in (("wrong", 403), ("right-key", 200)):
            connection = http.client.HTTPConnection(self.host, timeout=10)
            self.addCleanup(connection.close)
            connection.request("GET", "/api/widget", headers={"Authorization": "Bearer " + key})
            self.assertEqual(connection.getresponse().status, expected)
        self.assertEqual(self.ask("GET", "/widget.js", key="wrong")[0], 403)

    def test_private_files_are_never_served(self):
        for path in ("/token.json", "/client_secret.json", "/data/state.json", "/../token.json", "/.env"):
            self.assertEqual(self.ask("GET", path)[0], 404)

    def test_other_sites_cannot_change_anything(self):
        self.assertEqual(self.save(0, origin="http://localhost:3000"), 403)
        self.assertEqual(self.save(0, kind="text/plain"), 403)

    def test_only_the_apps_own_script_may_run(self):
        status, page, headers = self.ask("GET", "/")
        rules = headers["Content-Security-Policy"]
        nonce = rules.split("'nonce-")[1].split("'")[0]
        self.assertEqual(status, 200)
        self.assertIn(f'<script nonce="{nonce}">'.encode(), page)
        self.assertNotIn(b"<script>", page)

    def test_an_old_copy_cannot_overwrite_a_newer_one(self):
        self.assertEqual(self.save(0), 200)
        self.assertEqual(self.save(0), 409)
        self.assertEqual(self.save(1), 200)

    def test_a_backup_is_made_before_saving_over_something(self):
        self.save(0)
        self.save(1)
        backup = next(server.DATA.glob("state-*.json"))
        self.assertEqual(json.loads(backup.read_text())["rev"], 1)

    def test_the_last_good_data_is_shown_when_google_is_down(self):
        server.store(server.HEALTH_FILE, {"nights": ["old"]})
        with mock.patch.object(server, "FRESH_SECONDS", -1), \
             mock.patch.object(google_health, "get_everything", side_effect=google_health.HealthError("No internet")):
            answer = json.loads(self.ask("GET", "/api/data")[1])
        self.assertEqual((answer["health"], answer["problem"]), ({"nights": ["old"]}, "No internet"))


if __name__ == "__main__":
    unittest.main()
