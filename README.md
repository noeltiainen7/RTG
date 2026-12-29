# RTG (Road to Glory)

![Four screens of the app: Today, Sleep, Gym and Goals, all with made-up numbers](screenshot.png)

A simple health dashboard for iPhone, made for the Fitbit Air. It shows only the things I want to check.

**Status:** I use it on my iPhone with my real data. The picture above uses made-up numbers.

## Why
The Google Health app has a lot in it, and I mostly want to see how I slept, how much I moved and how my training is going. I also want to see how my days affect my sleep, and how my lifts are improving.

## What it does
- **Today:** a power level that starts from last night's sleep and recovery and drops during the day. The sun in the picture sinks with it, and one tap shows the maths
- **Sleep:** a sleep score, where its points come from, and how it compares to my usual
- **Tags:** mark things like late coffee or gym, and compare sleep after days with and without them
- **Gym:** add a workout from up to six screenshots, check it, and follow the best set of each lift, with the plates to put on the bar. Older workouts can be added with their own date
- **Next workout:** suggests what to train next. The split, exercises and weights come from my own earlier workouts, and it holds back when a muscle group is close to 20 sets in a week
- **Goals:** weight trend, gym days per week and steps
- **Widget:** power level, sleep score, steps and gym days on the iPhone home screen or lock screen
- Three colour looks, dark mode, and something hidden for leg day

## How it works
There are two ways to run it, and both show the same page.

**On the iPhone, without a server.** The free app [Scriptable](https://scriptable.app) runs one script that talks to Google, saves my notes, opens the app and draws the widget. The page can't call the script directly, so it "knocks" by trying to open an address that doesn't exist. The script notices, collects the page's questions and answers them.

**On a computer.** A small private server does the same job in the browser.

| File | Job |
|---|---|
| `index.html` | The whole app. Opened on its own, it runs as a demo with made-up numbers |
| `phone/rtg.js` | The phone version: Google, saving, screenshot reading and the widget |
| `phone_setup.py`, `qr.py` | Log in on the computer and hand the login to the phone as a QR code, made without any packages |
| `google_health.py` | Logs in with Google and reads sleep, heart rate, steps, workouts and weight from the Google Health API |
| `server.py` | Small private server: gives the app its data and saves tags, weights and workouts |
| `read_workout.py` | Sends workout screenshots to the Claude API and gets back exercises, sets, reps and weights |
| `test_rtg.py`, `phone/test_rtg.mjs` | Tests for both versions |

The server uses only Python's standard library. The screenshot reading needs the packages in `requirements.txt`.

## Keeping the data private
**On the phone**
- The logins are in the iPhone's Keychain, and notes and health data stay on the phone
- The QR code is only drawn on the screen, never saved or sent
- The page can't load or send anything over the internet by itself

**On the computer**
- Nothing opens without the random key in the link that the server prints
- Only the computer itself can connect
- Changes are accepted only from the app's own page, and only the app's own script may run on it
- The login, the keys and all health data stay in files that Git ignores

**In both**
- Workout screenshots are sent to Anthropic to be read. Health data isn't

The full [privacy policy](PRIVACY.md) is short.

## How the numbers work
The formulas are my own simple ones, not medical measurements.

| Score | Made from |
|---|---|
| Sleep score (0-100) | Time asleep (50), share of deep and REM sleep (25), little time awake (25) |
| Morning power level (0-100) | Sleep score (60), resting heart rate (20) and heart rate variability (20) against the usual |
| Power level during the day | Morning level minus hours awake, steps and time in each heart rate zone during workouts |

The first nights have no "usual" to compare with, so recovery gets a middle score until there are three earlier nights. The tag comparison shows a pattern, not proof that one thing caused another.

The next workout is the one I usually do after the last one, or the one I've waited longest to do. If I did at least my usual reps last time, it adds the smallest weight step I've used before. If not, it aims for one more rep. The 20 set limit is the only outside rule, from [a review of training volume studies](https://pubmed.ncbi.nlm.nih.gov/35291645/) that suggests 12 to 20 sets a week for each muscle group.

## Run it
**The demo:** open `index.html` in a browser. There is nothing to install.

**With real data** (needs Python and a Fitbit synced to Google Health):
1. Create a Google Cloud project, enable the Google Health API and add yourself as a test user
2. Create a Web application client with the redirect address `http://localhost:8765/callback`
3. Save its JSON file here as `client_secret.json`
4. Run `python google_health.py` once to log in
5. Run `python server.py`

While the Google project is in testing, the login ends after 7 days. Publishing the app under Audience removes that limit. For personal use Google doesn't need to verify it, but the login page shows a warning.

**On the iPhone** (after steps 1-3):
1. Put `phone/rtg.js` in Scriptable as a script called `RTG`
2. Run `python phone_setup.py`, log in and scan the code with the iPhone's camera
3. Add a Scriptable widget to the home screen and pick RTG. A tap opens the app

To get a newer version later, tap **Update RTG** at the bottom of Goals.

**Screenshot reading:** on the phone, paste a Claude API key at the bottom of Goals. On the computer, run `pip install -r requirements.txt`, then copy `.env.example` to `.env` and put a Claude API key in it. Signing in with `ant auth login` works too ([ant CLI](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).

**Tests:** `python -m unittest` and `node --test phone/test_rtg.mjs`

## Next
- [ ] Use the phone version every day and fix what feels off
- [ ] Bedtime regularity in the sleep score
