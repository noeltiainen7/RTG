# RTG (Road to Glory)

![Four screens of the app: Today, Sleep, Gym and Goals, all with made-up numbers](screenshot.png)

A simple health dashboard for iPhone, made for the Fitbit Air. It shows only the things I want to check.

**Status:** works with my real data on my own computer. The phone version and the widget are built, and trying them on my iPhone comes next. The picture above uses made-up numbers.

## Why
The Google Health app has a lot in it, and I mostly want to see how I slept, how much I moved and how my training is going. I also want to see how my days affect my sleep, and how my lifts are improving.

## What it does
- **Today:** a power level that starts from last night's sleep and recovery and drops during the day. The sun in the picture sinks with it, and one tap shows the maths
- **Sleep:** a sleep score, where its points come from, and how it compares to my usual
- **Tags:** mark things like late coffee or gym, and compare sleep after days with and without them
- **Gym:** add a workout from a screenshot, check it, and follow the best set of each lift, with the plates to put on the bar
- **Goals:** weight trend, gym days per week and steps
- **Widget:** power level, sleep score, steps and gym days on the iPhone home screen or lock screen
- Three colour looks, dark mode, and something hidden for leg day

## How it works
| File | Job |
|---|---|
| `google_health.py` | Logs in with Google and reads sleep, heart rate, steps, workouts and weight from the Google Health API |
| `server.py` | Small private server: gives the app its data and saves tags, weights and workouts |
| `read_workout.py` | Sends a workout screenshot to the Claude API and gets back exercises, sets, reps and weights |
| `scores.py` | The numbers for the widget, with the same formulas as the app |
| `widget.js` | The widget, which runs in the free app [Scriptable](https://scriptable.app) |
| `index.html` | The whole app. Opened on its own, it runs as a demo with made-up numbers |
| `test_rtg.py` | Tests for the data reading and the server's rules |

The server uses only Python's standard library. The screenshot reading needs the packages in `requirements.txt`.

## Keeping the data private
- Nothing opens without the random key in the link that the server prints
- By default only the computer itself can connect
- Changes are accepted only from the app's own page, and only the app's own script may run on it
- The login, the keys and all health data stay in files that Git ignores
- With `--phone` the connection isn't encrypted, so it's for home Wi-Fi only
- A workout screenshot is sent to Anthropic to be read. Health data isn't

## How the numbers work
The formulas are my own simple ones, not medical measurements.

| Score | Made from |
|---|---|
| Sleep score (0-100) | Time asleep (50), share of deep and REM sleep (25), little time awake (25) |
| Morning power level (0-100) | Sleep score (60), resting heart rate (20) and heart rate variability (20) against the usual |
| Power level during the day | Morning level minus hours awake, steps and time in each heart rate zone during workouts |

The first nights have no "usual" to compare with, so recovery gets a middle score until there are three earlier nights. The tag comparison shows a pattern, not proof that one thing caused another.

## Run it
**The demo:** open `index.html` in a browser. There is nothing to install.

**With real data** (needs Python and a Fitbit synced to Google Health):
1. Create a Google Cloud project, enable the Google Health API and add yourself as a test user
2. Create a Web application client with the redirect address `http://localhost:8765/callback`
3. Save its JSON file here as `client_secret.json`
4. Run `python google_health.py` once to log in
5. Run `python server.py`, or `python server.py --phone` to open it on a phone too

**On the iPhone:** open the phone link in Safari and choose Share, then Add to Home Screen. The steps for the widget are in the app, at the bottom of Goals.

**Screenshot reading:** run `pip install -r requirements.txt`, then copy `.env.example` to `.env` and put a Claude API key in it. Signing in with `ant auth login` works too ([ant CLI](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).

**Tests:** `python -m unittest`

## Next
- [ ] Keep the server running somewhere, so the phone works away from home
- [ ] Bedtime regularity in the sleep score
