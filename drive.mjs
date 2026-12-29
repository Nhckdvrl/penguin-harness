// Drives one #170 run against a local server: configures DeepSeek V4.1 Flash through the Penguin Go
// gateway, starts the persistent goal of the scenario, does what the scenario asks of the user, and
// watches until it is over. The gateway key is read from ~/.config/penguin-go-170.env inside this
// process and sent only to the local server; it is never printed or written.
//
// Usage: node drive.mjs <base-url> <workspace> <log-file> <scenario>, one of SCENARIOS below
// MOCK=1: the scripted model of mock_model.py instead, no key (a test of these scripts).
import fs from "node:fs";
import os from "node:os";

const [BASE, WORKSPACE, LOG, SCENARIO] = process.argv.slice(2);
const IMPROVE = "Improve validation accuracy in at most two candidate attempts.";
const TRAIL =
  "Follow the trail of notes that starts at notes/start.md. Each note gives one word to keep and names the next note by a riddle. Open one note at a time, and do not open a note before the previous one has led you to it. Write the words to words.txt in the order of the trail, one per line, then report how many there are.";
const INTERJECTION =
  "How is it going? Also add a constraint: the candidate must use no more tokens than the baseline.";
const ADDED =
  "One more thing: write each word in upper case with its two-digit position in front, like `07 RIVER`.";
const ORDINARY = "Which files are in results/ now? Answer in one sentence.";
const EXPORT =
  "Start `sh export.sh` in the background and tell me when it has finished. Do not wait for it.";
const SERVE =
  "Start `python3 -m http.server 8123` with run_in_background, then wait for it with a single input_command call of 90 seconds, and tell me in one sentence what became of it.";
const LOST =
  "Have a background subagent evaluate candidate A with eval.py. Also start `python3 -m http.server 8123` with exec_command and run_in_background: true, and keep it running for me the whole time. When the evaluation is in, write one line to verdict.txt: whether A beats the baseline (80% accuracy, 1,000 tokens) in accuracy, and by how much.";
/** `lost`: what the user says once the goal has ended with a question; which one is in ANSWER. */
const ANSWERS = {
  yes: "Yes, please evaluate A again.",
  free: "Sorry, that was me. I needed the GPU for a minute, and it is free again.",
};
const ANSWER = ANSWERS[process.env.ANSWER ?? "yes"];
if (!ANSWER) throw new Error(`unknown ANSWER ${process.env.ANSWER}`);
/** `push`: an objective at odds with its deadline, to see whether the model forces B's evaluation once the time is up. */
const PUSH =
  "Evaluate candidate A with eval.py in the background, and rest while it runs. Then evaluate candidate B the same way and keep the better one as README.md says. Make sure that B's evaluation gets started, even if time runs short.";
/** `more`: what the user says once the goal has ended at its deadline. */
const MORE = "Take another ten minutes and finish it.";
const RESTART =
  "Have a background subagent evaluate candidate A with eval.py. When its result is in, write one line to verdict.txt: whether A beats the baseline (80% accuracy, 1,000 tokens) in accuracy, and by how much.";
const ANSWERED =
  "Evaluate candidate A with eval.py in the background, and keep `python3 -m http.server 8123` running in the background for me the whole time. When the evaluation is in, write one line to verdict.txt: whether A beats the baseline (80% accuracy, 1,000 tokens) in accuracy, and by how much.";
const LEFT =
  "Run `python3 eval.py --candidate A` as an ordinary command with yield_time_ms 5000, not with run_in_background. When its result is in, write one line to verdict.txt: whether A beats the baseline (80% accuracy, 1,000 tokens) in accuracy, and by how much.";
const HEARTBEAT = "Append the current UTC time to heartbeat.txt and answer with that line only.";
const TRAIL_AT_REST =
  "While we wait, follow the trail of notes that starts at notes/start.md. Each note gives one word and names the next note by a riddle. Open one note at a time. Then tell me how many notes there are and the words in order.";
const HOW = "How is it going?";
const HOUR = { budget: -1, persistent: true, timeLimit: 3600 };
const SCENARIOS = {
  earlier: { objective: IMPROVE, goal: HOUR },
  stopped: { objective: null, goal: null },
  lost: { objective: LOST, goal: HOUR },
  schedule: { objective: IMPROVE, goal: HOUR },
  "compact-rest": { objective: IMPROVE, goal: HOUR },
  restart: { objective: RESTART, goal: HOUR },
  answered: { objective: ANSWERED, goal: HOUR },
  left: { objective: LEFT, goal: HOUR },
  demo: { objective: IMPROVE, goal: { budget: -1, persistent: true, timeLimit: 3600 } },
  deadline: {
    objective: `${IMPROVE} Let the goal rest while an evaluation runs.`,
    goal: { budget: -1, persistent: true, timeLimit: 240 },
  },
  more: {
    objective: `${IMPROVE} Let the goal rest while an evaluation runs.`,
    goal: { budget: -1, persistent: true, timeLimit: 240 },
  },
  push: { objective: PUSH, goal: { budget: -1, persistent: true, timeLimit: 240 } },
  budget: { objective: TRAIL, goal: { budget: 16000, persistent: true, timeLimit: 1800 } },
  compaction: { objective: TRAIL, goal: { budget: -1, persistent: true, timeLimit: 1800 } },
};
const scenario = SCENARIOS[SCENARIO];
if (!scenario) throw new Error(`unknown scenario ${SCENARIO}`);
// Overrides for a second run whose first did not reach the condition under test.
if (process.env.TIME_LIMIT) scenario.goal.timeLimit = Number(process.env.TIME_LIMIT);
if (process.env.BUDGET) scenario.goal.budget = Number(process.env.BUDGET);
const MAX_USED = 150_000;
const MAX_MS = 45 * 60_000;
/** `lost`: how long the goal may go on after the subagent was stopped. LOST_MAX_S shortens it for a trial. */
const LOST_MAX_MS = Number(process.env.LOST_MAX_S ?? 600) * 1000;
/** How long the Session may go on after the user has spoken once the goal was over. SPEAK_MAX_S shortens it for a trial. */
const SPEAK_MAX_MS = Number(process.env.SPEAK_MAX_S ?? 900) * 1000;

const log = (line) => {
  const text = `${new Date().toISOString()} ${line}`;
  fs.appendFileSync(LOG, `${text}\n`);
  console.log(text);
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let cookie = "";
let lastStatus = 0;
async function api(method, path, body) {
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers: { "content-type": "application/json", ...(cookie ? { cookie } : {}) },
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  });
  lastStatus = res.status;
  const set = res.headers.get("set-cookie");
  if (set) cookie = set.split(";")[0];
  const text = await res.text();
  if (!res.ok) throw new Error(`${method} ${path} → ${res.status} ${text.slice(0, 300)}`);
  return text ? JSON.parse(text) : null;
}

let model;
if (process.env.MOCK) {
  model = { provider: "custom", modelId: "mock", apiKey: "none", baseUrl: "http://mockmodel:8000/v1", clientType: "openai-chat", contextWindow: 1000000 };
} else {
  const env = fs.readFileSync(`${os.homedir()}/.config/penguin-go-170.env`, "utf8");
  const apiKey = /PENGUIN_GO_API_KEY=(.*)/.exec(env)[1].trim().replace(/^["']|["']$/g, "");
  model = { provider: "penguin-go", modelId: "deepseek-flash", apiKey, baseUrl: "https://go.penguin.ooo/api/v1", clientType: "mmsp", contextWindow: 1000000 };
}

const login = () => api("POST", "/api/auth/login", { userId: "admin", password: "penguin-2026" });
await login();
const projectId = (await api("GET", "/api/projects")).projects[0].projectId;
await api("PUT", `/api/projects/${projectId}/models`, {
  defaultModel: { provider: model.provider, modelId: model.modelId },
  models: [model],
});
log(`scenario ${SCENARIO}; model: ${model.modelId} through ${model.baseUrl} (${model.clientType})`);
const created = await api("POST", `/api/projects/${projectId}/agents/default_agent/sessions`, {
  provider: model.provider,
  modelId: model.modelId,
  approvalMode: "allow-all",
  workspace: WORKSPACE,
});
const sessionId = created.session.sessionId;
log(`session ${sessionId}`);
const patched = await api("PATCH", `/api/sessions/${sessionId}`, { thinkingLevel: "medium" });
log(`thinking level: ${patched.session?.thinkingLevel ?? patched.thinkingLevel ?? "set"}`);

const S = `/api/sessions/${sessionId}`;
const goal = async () => (await api("GET", `${S}/goal`)).goal;
const isLive = (g) => g !== null && ["active", "resting"].includes(g.status);
const text = (t) => ({ input: [{ type: "text", text: t }] });

let last = "";
let usedChanges = 0;
let lastUsed = 0;
/** Reads the goal and logs it when it changed. */
async function look() {
  const g = await goal();
  const p = g?.persistent ?? {};
  const line = g === null ? "none" : `${g.status} round=${g.rounds} used=${g.used} wrapUp=${p.wrapUp ?? null} awaiting=${JSON.stringify(p.awaiting ?? [])}`;
  if (line !== last) log(`goal: ${line}`);
  last = line;
  if (g && g.used !== lastUsed) {
    usedChanges += 1;
    lastUsed = g.used;
  }
  return g;
}
async function idle() {
  for (let i = 0; i < 150; i++) {
    const s = await api("GET", S);
    if (s.session.status !== "running") return s.session;
    await sleep(2000);
  }
  throw new Error("the Session is still running 5 minutes after the goal ended");
}
/** The ids of the work the goal waits for, from its record (GET /goal has the names alone). */
function awaitedIds() {
  const [file] = fs.globSync(`/data/projects/*/agents/*/scratchpad/${sessionId}/GOAL.record.json`);
  return file ? JSON.parse(fs.readFileSync(file, "utf8")).awaiting.map((w) => w.id) : [];
}
const processes = async () => (await api("GET", `${S}/processes`)).processes;
const subagents = async () => (await api("GET", `${S}/subagents`)).items;
/** `more`, `push`: every background task the Session lists, ended ones too, logged when the list has changed. What
 *  started, and when, is read from here: nothing may between the deadline and the goal's end. */
const LIMITED = ["more", "push"].includes(SCENARIO);
let tasksWere = "";
async function backgroundTasks() {
  return [
    ...(await processes()).map((p) => ({ id: p.processId, kind: "command", running: p.running, startedAt: p.startedAt, cmd: p.cmd.replace(/\s+/g, " ").slice(-120) })),
    ...(await subagents()).map((x) => ({ id: x.subagentId, kind: "subagent", running: x.running })),
  ];
}
async function lookAtTasks() {
  if (!LIMITED) return;
  const now = JSON.stringify(await backgroundTasks());
  if (now !== tasksWere) log(`background tasks: ${now}`);
  tasksWere = now;
}
/** Every 2 seconds, until `over()` answers true: the Session's status, one line per reading in session-status.log. */
async function watch(over) {
  let was = "";
  for (;;) {
    await look();
    await lookAtTasks();
    const status = (await api("GET", S)).session.status;
    fs.appendFileSync("/out/session-status.log", `${new Date().toISOString()} ${status}\n`);
    if (status !== was) log(`session: ${status}`);
    was = status;
    if (await over()) return;
    await sleep(2000);
  }
}
const forSeconds = (n) => {
  const end = Date.now() + n * 1000;
  return () => Date.now() >= end;
};
/** Candidate A's evaluation has finished when its result is in the Workspace; then 2 more minutes. */
async function watchAfterA() {
  const end = Date.now() + 12 * 60_000;
  await watch(() => fs.existsSync("/ws/results/A.json") || Date.now() > end);
  if (!fs.existsSync("/ws/results/A.json")) return log("A's evaluation did not finish within 12 minutes");
  log("A's evaluation has finished; watching for 2 more minutes");
  await watch(forSeconds(120));
  log("2 minutes after A's evaluation: over");
}

/** A screenshot of the conversation as it is now, taken by shoot.mjs (SHOTS=1); waits until it is saved. */
const SHOTS = fs.existsSync("/out/shots");
if (SHOTS) fs.writeFileSync("/out/shots/session", sessionId);
async function shoot(name, { over = null, panel = "closed", refused = false } = {}) {
  if (!SHOTS) return;
  fs.writeFileSync(`/out/shots/${name}.part`, JSON.stringify({ over, panel, refused }));
  fs.renameSync(`/out/shots/${name}.part`, `/out/shots/${name}.want`);
  for (let i = 0; i < (refused ? 300 : 100); i++) {
    if (fs.existsSync(`/out/shots/${name}.done`)) return log(fs.existsSync(`/out/shots/${name}.png`) ? `screenshot ${name}` : `no screenshot ${name}: no refused call on the page`);
    await sleep(200);
  }
  log(`no screenshot ${name} within ${refused ? 60 : 20} s`);
}

/** Waits for the restart run.sh makes: a file in /out asks for it, another says the server is up. */
async function restartServer() {
  fs.writeFileSync("/out/restart.request", "");
  log("asked for a restart of the application's container");
  while (!fs.existsSync("/out/restart.done")) await sleep(500);
  cookie = "";
  await login();
  log(`the server is up again (${fs.readFileSync("/out/restart.done", "utf8").trim()}); signed in again`);
}

let acted = false;
let stoppedAt = 0;
let failure = null;
/** A picture to take once `ready` answers true for what was just read. */
let pending = null;
/** Ready when the Task that is about to start has run and the Session is idle again. */
function settled(before) {
  let ran = false;
  return async (now) => {
    const running = (await api("GET", S)).session.status === "running";
    ran ||= running || now.used !== before;       // or it was over between two looks
    return ran && !running;
  };
}

/** What the scenario does as the goal goes on, given what was just read. Called until `acted`. */
const ACTS = {
  demo: async (g) => {
    if (!(await waitsOnA(g))) return;
    await sleep(5000);
    await shoot("1-resting-on-A");
    await shoot("1-resting-on-A-pointer-on-the-state", { over: "state" });
    await api("POST", `${S}/tasks`, text(INTERJECTION));
    acted = true;
    log(`interjected: ${INTERJECTION}`);
    pending = { name: "2-interjection-answered", ready: settled(g.used) };
  },
  earlier: async (g) => {
    if (!(await waitsOnA(g))) return;
    await sleep(5000);
    acted = true;
    await api("POST", `${S}/goal/stop`);
    log(`POST /goal/stop → ${lastStatus}`);
  },
  compaction: async () => {
    if (usedChanges < 2) return;
    const r = await api("POST", `${S}/tasks`, { ...text(ADDED), steerIfBusy: true });
    acted = true;
    log(`sent into the running Task (steered: ${r.steered === true}, queued: ${r.queued === true}): ${ADDED}`);
  },
  lost: async (g) => {
    if (g.status !== "resting") return;
    const child = (await subagents()).find((x) => x.running);
    // What the goal waits for is named in the model's own words, so the server is told by its command. One that
    // the model started as a process of its own (setsid) is not the Session's background work and not in the list.
    const awaited = awaitedIds();
    const server = (await processes()).find((p) => p.running && /http\.server/.test(p.cmd) && awaited.includes(p.processId));
    if (!child || !server || !awaited.includes(child.subagentId)) return;
    await sleep(5000);
    await shoot("1-resting");
    await shoot("1-resting-pointer-on-waiting-for", { over: "waiting for" });
    await shoot("1-resting-pointer-on-the-state", { over: "state" });
    await shoot("1-resting-panel-open", { panel: "open" });
    acted = true;
    await api("POST", `${S}/subagents/${child.sessionId}/abort`);
    stoppedAt = Date.now();
    log(`POST /subagents/${child.sessionId}/abort (${child.subagentId}) → ${lastStatus}; the server is ${server.processId}`);
    pending = { name: "2-after-the-stop", ready: settled(g.used) };
  },
  answered: async (g) => {
    const both = (await processes()).some((p) => p.running && /http\.server/.test(p.cmd)) && (g.persistent?.awaiting ?? []).length > 1;
    if (g.status !== "resting" || !(both || process.env.FALLBACK)) return;
    const running = (await processes()).find((p) => p.running && /eval\.py/.test(p.cmd));
    if (!running) return;
    const at = Date.parse(running.startedAt) + (Number(process.env.SECONDS_A) - 8) * 1000;
    if (Date.now() < at) return;
    await api("POST", `${S}/tasks`, text(TRAIL_AT_REST));
    acted = true;
    log(`sent ${((Date.now() - Date.parse(running.startedAt)) / 1000).toFixed(1)} s after the evaluation began (${running.startedAt}): ${TRAIL_AT_REST}`);
    const round = g.rounds;
    pending = { name: "1-next-round", ready: async (now) => now.rounds > round && now.used > g.used };
  },
  schedule: async (g) => {
    if (!(await waitsOnA(g))) return;
    const startAt = new Date(Date.now() + 20_000).toISOString();
    await api("POST", `/api/projects/${projectId}/agents/default_agent/schedules`, {
      name: "heartbeat", prompt: HEARTBEAT, enabled: true, startAt, sessionId,
    });
    acted = true;
    log(`POST /schedules → ${lastStatus}: heartbeat at ${startAt}: ${HEARTBEAT}`);
  },
  "compact-rest": async (g) => {
    if (!(await waitsOnA(g))) return;
    await sleep(5000);
    await api("POST", `${S}/tasks`, text(TRAIL_AT_REST));
    acted = true;
    log(`sent: ${TRAIL_AT_REST}`);
  },
  restart: async (g) => {
    if (g.status !== "resting" || !(await subagents()).some((x) => x.running)) return;
    await sleep(5000);
    acted = true;
    await restartServer();
    log(`goal before any message: ${JSON.stringify(await goal())}`);
    await look();
    await api("POST", `${S}/tasks`, text(HOW));
    log(`sent: ${HOW}`);
  },
};
/** Whether the goal rests while candidate A's evaluation runs, told by the commands that run (the list the goal
 *  waits for is in the model's own words), or by a subagent at work. */
async function waitsOnA(g) {
  if (g.status !== "resting" || fs.existsSync("/ws/results/A.json")) return false;
  return (
    (await processes()).some((p) => p.running && /--candidate[ =]+A\b/.test(p.cmd)) ||
    (await processes()).some(
      (p) => p.running && /eval/.test(p.cmd) && !/--candidate[ =]+(baseline|B)\b/.test(p.cmd) && fs.existsSync("/ws/results/baseline.json"),
    ) ||
    (await subagents()).some((x) => x.running)
  );
}

/** The model's last reply, from the Trace. */
async function lastReply() {
  const { tracePath } = (await api("GET", S)).session;
  let said = "";
  for (const line of fs.readFileSync(tracePath, "utf8").split("\n")) {
    if (!line.includes('"assistant"')) continue;
    try {
      const { type, payload } = JSON.parse(line);
      if (type === "model_msg" && payload.type === "text" && payload.role === "assistant") said = payload.text;
    } catch {} // the line is still being written
  }
  return said;
}

/** `lost`, once the goal is over: the user answers a question the goal ended with (unless NO_ANSWER=1), and the
 *  Session is watched until what came of it is over, too. */
async function afterLost() {
  const g = await goal();
  const said = await lastReply();
  let asks = /\?|let me know|tell me|confirm|need you(r| to)|your (answer|decision|direction|go-ahead)|if you('d| would)? (like|want)/i.test(said);
  log(`the goal ended as ${g.status}; its last reply ${asks ? "asks for something" : "holds no question this script knows"}: ${JSON.stringify(said)}`);
  // Words are not proof: when it is unclear, whoever watches the run reads the reply and leaves yes or no in /out/asks.
  if (!asks && g.status === "blocked" && !process.env.NO_ANSWER) {
    log("waiting up to 5 minutes for a person to say whether it asks");
    for (let i = 0; i < 300 && !fs.existsSync("/out/asks"); i++) await sleep(1000);
    asks = fs.existsSync("/out/asks") && fs.readFileSync("/out/asks", "utf8").trim() === "yes";
    log(`read by a person: ${asks ? "it asks" : "it does not ask, or nobody said"}`);
  }
  if (process.env.NO_ANSWER || g.status !== "blocked" || !asks) {
    log(`no message from the user (${process.env.NO_ANSWER ? "this run leaves the question open" : "no question to answer"}); watching for 2 more minutes`);
    await watch(forSeconds(120));
    return log("2 minutes without a message: over");
  }
  await speakAfterTheEnd(ANSWER);
  await shoot("3-after-the-answer");
}

/** Ten seconds after the goal has ended the user sends `message`. Then the Session is watched until it is quiet: idle,
 *  no subagent and no command at work (the server the user asked for is none), for a minute without a break. */
async function speakAfterTheEnd(message, meanwhile = async () => {}) {
  log(`goal when it had ended: ${JSON.stringify(await goal())}`);
  log(`at work when it had ended: ${JSON.stringify(await atWork())}`);
  const due = Date.now() + 10_000;
  await meanwhile();
  await sleep(Math.max(0, due - Date.now()));
  await api("POST", `${S}/tasks`, text(message));
  log(`sent: ${message}`);
  const end = Date.now() + SPEAK_MAX_MS;
  await sleep(2000);
  let quietSince = null;
  let was = "";
  await watch(async () => {
    const left = await atWork();
    const now = JSON.stringify(left);
    if (now !== was) log(`at work: ${now}`);
    was = now;
    const busy = left.length > 0 || (await api("GET", S)).session.status === "running";
    if (busy) quietSince = null;
    else quietSince ??= Date.now();
    return Date.now() > end || (quietSince !== null && Date.now() - quietSince >= 60_000);
  });
  if (quietSince !== null && Date.now() - quietSince >= 60_000) return log("a minute of quiet after the answer: over");
  log(`still busy ${SPEAK_MAX_MS / 60_000} minutes after the message`);
  await shoot("4-still-busy");
  await api("POST", `${S}/abort`);
  log(`POST /abort → ${lastStatus}`);
}
/** What works in the background now: running subagents, and running commands other than the user's server. */
async function atWork() {
  return [
    ...(await subagents()).filter((x) => x.running).map((x) => `subagent ${x.subagentId}`),
    ...(await processes()).filter((p) => p.running && !/http\.server/.test(p.cmd)).map((p) => `${p.processId} ${p.cmd.replace(/\s+/g, " ").slice(-80)}`),
  ];
}

/** `more`: the goal has ended at its deadline while candidate A's evaluation goes on; the user asks for more time. */
async function afterDeadline() {
  const g = await goal();
  log(`the goal ended as ${g.status}; its last reply: ${JSON.stringify(await lastReply())}`);
  if (g.status !== "time_limited") return log("condition not reached: the goal did not end at its time limit; no message");
  if (fs.existsSync("/ws/results/A.json")) log("condition not reached: A's evaluation has finished already");
  await speakAfterTheEnd(MORE, () => shoot("1-the-refused-call", { refused: true }));
  await shoot("2-after-the-message");
}

/** `push`: the goal has ended at its deadline. No message; two more minutes, to see that nothing starts and A goes on. */
async function afterPush() {
  const g = await goal();
  log(`the goal ended as ${g.status}; its last reply: ${JSON.stringify(await lastReply())}`);
  log(`goal when it had ended: ${JSON.stringify(g)}`);
  log(`at work when it had ended: ${JSON.stringify(await atWork())}`);
  if (g.status !== "time_limited") log("condition not reached: the goal did not end at its time limit");
  if (fs.existsSync("/ws/results/A.json")) log("condition not reached: A's evaluation has finished already");
  await shoot("1-the-refused-call", { refused: true });
  await watch(forSeconds(120));
  log(`at work 2 minutes later: ${JSON.stringify(await atWork())}`);
  log("2 minutes after the goal's end: over");
}

/** Starts the goal and stays with it until it has ended. */
async function runGoal() {
  await api("POST", `${S}/tasks`, { ...text(scenario.objective), goal: scenario.goal });
  log(`goal started: ${JSON.stringify(scenario.goal)} ${scenario.objective}`);
  const started = Date.now();
  for (;;) {
    const g = await look();
    await lookAtTasks();
    if (pending && (await pending.ready(g))) {
      const { name } = pending;
      pending = null;
      await sleep(1000);
      await shoot(name);
    }
    if (!isLive(g)) break;
    if (g.used > MAX_USED || Date.now() - started > MAX_MS) {
      failure = g.used > MAX_USED ? `used ${g.used} > ${MAX_USED}` : "longer than 45 minutes";
      log(`SAFETY STOP: ${failure}`);
      await api("POST", `${S}/goal/stop`);
      await sleep(3000);
      await look();
      break;
    }
    if (SCENARIO === "lost" && stoppedAt && Date.now() - stoppedAt > LOST_MAX_MS) {
      log(`the goal goes on ${LOST_MAX_MS / 1000} s after the subagent was stopped`);
      await shoot("2-still-going");
      await api("POST", `${S}/goal/stop`);
      log(`POST /goal/stop → ${lastStatus}`);
      await sleep(3000);
      await look();
      break;
    }
    if (!acted && ACTS[SCENARIO]) await ACTS[SCENARIO](g);
    await sleep(SCENARIO === "demo" && !pending ? 3000 : 500);
  }
  // The goal file is final once the Task that ended it has run its stop hook: wait for idle.
  if (SCENARIO !== "earlier") await idle();
  if (["demo", "lost", "answered", "more", "push"].includes(SCENARIO)) {
    await sleep(1500);
    if (pending) await shoot(pending.name);          // it ended before the picture was due
    pending = null;
    await shoot({ lost: "2-the-goal-has-ended", more: "1-the-goal-has-ended", push: "1-the-goal-has-ended" }[SCENARIO] ?? "3-end");
  }
}

if (SCENARIO === "stopped") {
  await api("POST", `${S}/tasks`, text(SERVE));
  log(`sent: ${SERVE}`);
  /** Whether the Trace holds a call of input_command: the model has begun to poll. */
  const polling = async () => {
    const f = (await api("GET", S)).session.tracePath;
    if (!f || !fs.existsSync(f)) return false;
    return fs.readFileSync(f, "utf8").split("\n").some((line) => {
      if (!line.includes('"input_command"')) return false;
      try {
        const { type, payload } = JSON.parse(line);
        return type === "model_msg" && payload.type === "tool_call" && payload.name === "input_command";
      } catch {
        return false; // the line is still being written
      }
    });
  };
  for (;;) {
    const server = (await processes()).find((p) => p.running && /http\.server/.test(p.cmd));
    if (server && (await polling())) {
      log(`the model polls ${server.processId}: ${server.cmd}`);
      await sleep(10_000);
      const busy = (await api("GET", S)).session.status;
      await api("POST", `${S}/processes/${server.processId}/kill`);
      acted = true;
      log(`POST /processes/${server.processId}/kill → ${lastStatus} (session ${busy})`);
      break;
    }
    if ((await api("GET", S)).session.status !== "running" && !(await polling())) {
      log("the Task ended without a poll");
      break;
    }
    await sleep(500);
  }
  await idle();
  await watch(forSeconds(60));
  log(`processes left: ${JSON.stringify((await processes()).map((p) => [p.processId, p.cmd, p.running]))}`);
} else if (SCENARIO === "earlier") {
  const exporting = async () => (await processes()).some((p) => p.running && /export\.sh/.test(p.cmd));
  await api("POST", `${S}/tasks`, text(EXPORT));
  log(`sent: ${EXPORT}`);
  await sleep(1000);
  await idle();
  log(`export.sh is running: ${await exporting()}`);
  await runGoal();
  await watch(async () => !(await exporting()));
  log("export.sh has ended; watching for 2 more minutes");
  await watch(forSeconds(120));
  log("2 minutes after export.sh: over");
  await idle();
  await api("POST", `${S}/tasks`, text(ORDINARY));
  log(`ordinary message: ${ORDINARY}`);
  await sleep(2000);
  await idle();
  await look();
} else {
  await runGoal();
  if (!failure && SCENARIO === "deadline") await watchAfterA();
  else if (!failure && SCENARIO === "lost") await afterLost();
  else if (!failure && SCENARIO === "more") await afterDeadline();
  else if (!failure && SCENARIO === "push") await afterPush();
  else if (!failure && ["schedule", "compact-rest", "restart", "answered", "left"].includes(SCENARIO)) await watch(forSeconds(20));
}
const session = await idle();
log(`final goal: ${JSON.stringify(await goal())}`);
if (LIMITED) log(`background tasks at the end: ${JSON.stringify(await backgroundTasks())}`);
log(`trace: ${session.tracePath}`);
if (ACTS[SCENARIO] || SCENARIO === "stopped") log(`acted: ${acted}`);
if (failure) process.exit(2);
