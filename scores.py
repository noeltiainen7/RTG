"""The numbers for the phone widget: the same formulas as in index.html, which draws the full app."""
import datetime as dt
import math
import re

GYM = re.compile("STRENGTH|WEIGHT|WORKOUT|CROSSFIT|HIIT|CIRCUIT")
HOUR = 3600


def rounded(x):
    return math.floor(x + 0.5)  # like JavaScript: a half always goes up


def between(x, low, high):
    return max(low, min(high, x))


def moment(text):
    return dt.datetime.fromisoformat(text).timestamp()


def sleep_score(night):
    good = (night["deep"] + night["rem"]) / (night["asleep"] or 1)
    return (min(50, rounded(50 * night["asleep"] / 480))
            + min(25, rounded(25 * good / 0.42))
            + between(rounded(25 - night["awake"] / 4), 0, 25))


def workout_cost(workout):
    zones = workout["zones"]
    if not sum(zones.values()):
        return min(40, min(workout["minutes"], 120) * 0.2)
    return min(40, zones["light"] * 0.15 + zones["moderate"] * 0.3 + zones["vigorous"] * 0.45 + zones["peak"] * 0.6)


def usual(values, day):
    """My normal value, once there are at least three earlier days."""
    earlier = [value for date, value in values.items() if date < day]
    return rounded(sum(earlier) / len(earlier)) if len(earlier) > 2 else None


def power_level(health):
    """What is left right now, or None when there is no fresh night to start from."""
    if not health["nights"]:
        return None
    night = health["nights"][-1]
    day, wake, now = night["date"], moment(night["end"]), moment(health["updated"])
    if not 0 <= now - wake < 24 * HOUR:
        return None
    heart, heart_usual = health["restingHeartRate"].get(day), usual(health["restingHeartRate"], day)
    hrv, hrv_usual = health["hrv"].get(day), usual(health["hrv"], day)
    start = (rounded(sleep_score(night) * 0.6)
             + (between(rounded(15 + (heart_usual - heart) * 1.5), 0, 20) if heart and heart_usual else 15)
             + (between(rounded(15 + (hrv - hrv_usual) * 0.5), 0, 20) if hrv and hrv_usual else 15))

    awake = (now - wake) / HOUR * 2
    for hour, steps in health["steps"].items():
        begin = moment(hour + ":00")
        if begin + HOUR > wake:
            awake += steps / 1000 * between((now - begin) / HOUR, 0, 1)

    counted, gym = [], 0
    for workout in sorted(health["workouts"], key=lambda w: (any(w["zones"].values()), workout_cost(w)), reverse=True):
        begin = moment(workout["start"])
        end = begin + min(workout["minutes"], 120) * 60
        # The band and the gym app can both send the same workout: count it once,
        # and use the band's version, because it knows my heart rate
        if begin < wake or any(begin < other_end and end > other_begin for other_begin, other_end in counted):
            continue
        counted.append((begin, end))
        gym += workout_cost(workout) * between((now - begin) / ((end - begin) or 0.001), 0, 1)
    return max(0, start - rounded(awake) - rounded(gym))


def gym_days_this_week(health, state, today):
    days = {(dt.datetime.fromisoformat(w["start"]) - dt.timedelta(hours=6)).date()
            for w in health["workouts"] if GYM.search(w["type"])}
    days |= {dt.datetime.fromtimestamp(s["t"] / 1000).date() for s in state.get("sessions") or []}
    monday = today - dt.timedelta(days=today.weekday())
    return sum(monday <= day <= today for day in days)


def widget(health, state):
    state = state or {}
    updated = dt.datetime.fromisoformat(health["updated"])
    night = health["nights"][-1] if health["nights"] else None
    today = updated.date().isoformat()
    return {
        "power": power_level(health),
        "sleep": sleep_score(night) if night else None,
        "asleep": night["asleep"] if night else None,
        "steps": sum(steps for hour, steps in health["steps"].items() if hour.startswith(today)),
        "stepGoal": state.get("stepGoal", 9000),
        "gym": gym_days_this_week(health, state, updated.date()),
        "gymGoal": state.get("perWeek", 4),
        "look": state.get("look", "sunrise"),
        "updated": health["updated"],
    }
