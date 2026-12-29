// Tests for the phone version. Run: node --test phone/test_rtg.mjs
// Scriptable's own parts are replaced with small stand-ins, and nothing is sent anywhere.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const code = readFileSync(new URL("rtg.js", import.meta.url), "utf8").split("\nif (config.runsInWidget ||")[0];
const AsyncFunction = (async () => {}).constructor;
const two = (n) => String(n).padStart(2, "0");
const day = (ago) => {
  const d = new Date();
  d.setDate(d.getDate() - ago);
  return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
};

// `answer` decides what the internet says: it gets the request and returns [code, value]
export async function open(answer, disk = new Map(), keys = new Map()) {
  class Request {
    constructor(url) {
      this.url = url;
    }
    async loadString() {
      const [code, value] = await answer(this);
      this.response = { statusCode: code };
      return typeof value === "string" ? value : JSON.stringify(value);
    }
  }
  const manager = {
    libraryDirectory: () => "library",
    joinPath: (a, b) => `${a}/${b}`,
    createDirectory: (path) => disk.set(path, ""),
    fileExists: (path) => disk.has(path),
    readString: (path) => disk.get(path),
    writeString: (path, text) => disk.set(path, text),
    remove: (path) => disk.delete(path),
    listContents: (path) => [...disk.keys()].filter((p) => p.startsWith(path + "/")).map((p) => p.slice(path.length + 1)),
  };
  const Keychain = {
    contains: (k) => keys.has(k), get: (k) => keys.get(k), set: (k, v) => keys.set(k, v), remove: (k) => keys.delete(k),
  };
  const parts = "getHealth, loadState, saveState, readWorkout, saveClaudeKey, powerLevel, sleepScore, widgetNumbers, getAccessToken";
  const run = new AsyncFunction("Request", "FileManager", "Keychain", "config", `${code}\nreturn { ${parts} };`);
  return { ...(await run(Request, { local: () => manager }, Keychain, {})), disk, keys };
}

const LOGIN = () => new Map([["rtg-login", JSON.stringify({ id: "i", secret: "s", login: "1//r" })]]);

// The night ends at 07:00 where I slept, in UTC+2
const night = {
  sleep: {
    type: "STAGES",
    interval: { startTime: `${day(1)}T21:00:00Z`, startUtcOffset: "7200s", endTime: `${day(0)}T05:00:00Z`, endUtcOffset: "7200s" },
    summary: { minutesAsleep: "450", minutesAwake: "30", stagesSummary: [{ type: "DEEP", minutes: "90" }, { type: "REM", minutes: "100" }] },
    stages: [{ type: "LIGHT", startTime: `${day(1)}T21:00:00Z`, startUtcOffset: "7200s", endTime: `${day(1)}T21:30:30Z`, endUtcOffset: "7200s" }],
  },
};
const google = (changes = {}) => (request) => {
  if (request.url.includes("/token")) return changes.token || [200, { access_token: "a", expires_in: 3599 }];
  const kind = request.url.match(/dataTypes\/([\w-]+)/)[1];
  if (changes[kind]) return changes[kind](request);
  if (kind === "sleep") return [200, { dataPoints: [night] }];
  return [200, {}];
};

test("reads a night in the clock time I slept in", async () => {
  const { health, problem } = await (await open(google(), undefined, LOGIN())).getHealth();
  assert.equal(problem, null);
  assert.deepEqual(health.nights, [{
    date: day(0), start: `${day(1)}T23:00`, end: `${day(0)}T07:00`,
    asleep: 450, awake: 30, deep: 90, rem: 100, stages: [["LIGHT", 30.5]],
  }]);
});

test("reads every page of an answer", async () => {
  const weight = (d, grams) => ({ weight: { weightGrams: grams, sampleTime: { physicalTime: `${day(d)}T08:00:00Z`, utcOffset: "0s" } } });
  const pages = (r) => (r.url.includes("pageToken=n%2F1") ? [200, { dataPoints: [weight(1, 80040)] }] : [200, { dataPoints: [weight(2, 81000)], nextPageToken: "n/1" }]);
  const { health } = await (await open(google({ weight: pages }), undefined, LOGIN())).getHealth();
  assert.deepEqual(health.weights, { [day(2)]: 81, [day(1)]: 80 });
});

test("one failing kind doesn't hide the rest", async () => {
  const { health, problem } = await (await open(google({ steps: () => [500, {}] }), undefined, LOGIN())).getHealth();
  assert.equal(health.nights.length, 1);
  assert.equal(problem, "Couldn’t update: steps, daily steps.");
});

test("keeps the last numbers without internet or login", async () => {
  const rtg = await open(google(), undefined, LOGIN());
  await rtg.getHealth();
  const last = JSON.parse(rtg.disk.get("library/RTG/health.json"));
  rtg.disk.set("library/RTG/health.json", JSON.stringify({ ...last, saved: 0 }));
  rtg.keys.delete("rtg-access");
  const offline = await (await open(() => { throw Error("offline"); }, rtg.disk, rtg.keys)).getHealth();
  assert.equal(offline.health.nights.length, 1);
  assert.match(offline.problem, /internet/);
  const expired = await (await open(google({ token: [400, { error: "invalid_grant" }] }), rtg.disk, rtg.keys)).getHealth();
  assert.equal(expired.health.nights.length, 1);
  assert.match(expired.problem, /run out/);
  const unconnected = await (await open(google())).getHealth();
  assert.equal(unconnected.health, null);
  assert.match(unconnected.problem, /Not connected/);
});

test("saves notes, refuses old ones and survives a damaged file", async () => {
  const rtg = await open(google());
  assert.deepEqual(rtg.saveState({ rev: 0, state: { name: "A" } }).body, { rev: 1 });
  assert.equal(rtg.saveState({ rev: 1, state: { name: "B" } }).status, 200);
  const old = rtg.saveState({ rev: 1, state: { name: "C" } });
  assert.equal(old.status, 409);
  assert.equal(old.body.state.name, "B");
  rtg.disk.set("library/RTG/state.json", '{"rev":');
  assert.equal(rtg.loadState().state.name, "A"); // today's backup
});

test("power level", async () => {
  const { powerLevel, sleepScore } = await open(google());
  const zones = { light: 40, moderate: 20, vigorous: 0, peak: 0 };
  const workout = { start: "2026-01-07T09:00", type: "STRENGTH_TRAINING", minutes: 60, zones };
  const health = {
    nights: [{ date: "2026-01-07", end: "2026-01-07T07:00", asleep: 480, awake: 20, deep: 100, rem: 110 }],
    restingHeartRate: { "2026-01-07": 55 }, hrv: { "2026-01-07": 50 },
    steps: { "2026-01-06T12": 5000, "2026-01-07T08": 2000 }, workouts: [workout], updated: "2026-01-07T12:00",
  };
  // sleep 95 gives 57, both recovery parts 15; five hours awake take 10, steps 2, the workout 12
  assert.equal(sleepScore(health.nights[0]), 95);
  assert.equal(powerLevel(health), 57 + 15 + 15 - 12 - 12);
  const copy = { ...workout, start: "2026-01-07T09:05", minutes: 720, zones: { light: 0, moderate: 0, vigorous: 0, peak: 0 } };
  assert.equal(powerLevel({ ...health, workouts: [copy, workout] }), powerLevel(health));
  assert.equal(powerLevel({ ...health, updated: "2026-01-09T12:00" }), null);
});

test("reads a workout and explains what went wrong", async () => {
  const keys = new Map([["rtg-claude", "sk-ant-test"]]);
  const claude = (answer) => async () => (await open(() => answer, undefined, keys)).readWorkout({ images: ["x"], type: "image/jpeg" });
  const says = (value, stop_reason = "end_turn") => [200, { stop_reason, content: [{ type: "text", text: JSON.stringify(value) }] }];
  const sets = [{ kilograms: 80, reps: 6 }, { kilograms: 80, reps: 0 }];
  assert.deepEqual(await claude(says({ title: "Push", exercises: [{ name: "Bench press", sets }] }))(), { name: "Push", ex: [{ n: "Bench press", sets: [[80, 6]] }] });
  await assert.rejects(claude(says({ title: "", exercises: [] })), /couldn’t find any sets/);
  await assert.rejects(claude(says({}, "refusal")), /another screenshot/);
  let content;
  const { readWorkout: readTwo } = await open((request) => {
    content = JSON.parse(request.body).messages[0].content;
    return says({ title: "Push", exercises: [{ name: "Bench press", sets }] });
  }, undefined, keys);
  await readTwo({ images: ["one", "two"], type: "image/jpeg" });
  assert.deepEqual(content.map((part) => part.source?.data || part.type), ["one", "two", "text"]);
  await assert.rejects(claude([401, {}]), /isn’t working/);
  await assert.rejects(claude([429, {}]), /Too many/);
  await assert.rejects(claude([400, { error: { message: "low credit" } }]), /low credit/);
  const { saveClaudeKey, readWorkout } = await open(google());
  assert.throws(() => saveClaudeKey({ key: "hello" }), /doesn’t look like/);
  await assert.rejects(readWorkout({}), /Add your Claude key/);
});
