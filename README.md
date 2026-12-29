# RTG (Road to Glory)

![Four screens of the app: Today, Sleep, Gym and Goals, all with made-up numbers](screenshot.png)

A simple health dashboard for iPhone, made for the Fitbit Air. It shows only the things I want to check.

**Status:** clickable prototype. Every number in it is made up. A separate script can already download real sleep data from the Google Health API, but the app doesn't use it yet.

## Why
The Google Health app has a lot in it, and I mostly want to see how I slept, how much I moved and how my training is going. I also want to see how my days affect my sleep, and how my lifts are improving.

## What the prototype does
- **Today:** a power level that starts from last night's sleep and recovery and drops during the day, with the maths shown
- **Sleep:** a sleep score, where its points come from, and how it compares to my usual
- **Tags:** mark things like late coffee or gym, and compare sleep after days with and without them
- **Gym:** the best set for each lift over time
- **Goals:** weight trend, gym sessions per week and steps

## Planned
- [x] Log in with Google and download sleep data from the Google Health API
- [ ] Show the real data in the app
- [ ] Small private server for the Google login and saved data
- [ ] Turn a workout screenshot into exercises, sets, reps and weights, with a check before saving
- [ ] Put it on the iPhone home screen

## How the numbers work
The formulas are my own simple ones, not medical measurements.

| Score | Made from |
|---|---|
| Sleep score (0-100) | Time asleep (50), share of deep and REM sleep (25), little time awake (25) |
| Morning power level (0-100) | Sleep score (60), resting heart rate (20) and heart rate variability (20) against the usual |

The tag comparison shows a pattern, not proof that one thing caused another.

## Run it
**The prototype:** open `index.html` in a browser. There is nothing to install.

**The sleep download** (needs Python and a Fitbit synced to Google Health):
1. Create a Google Cloud project, enable the Google Health API and add yourself as a test user
2. Create a Web application client with the redirect address `http://localhost:8765/callback`
3. Save its JSON file here as `client_secret.json`
4. Run `python fetch_sleep.py`

The login and the downloaded data stay on your own computer and are ignored by Git.
