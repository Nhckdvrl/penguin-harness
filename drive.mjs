// Drives one #170 run against a local server: configures DeepSeek V4.1 Flash through the Penguin Go
// gateway, starts the persistent goal of the scenario, does what the scenario asks of the user, and
// watches until it is over. The gateway key is read from ~/.config/penguin-go-170.env inside this
// process and sent only to the local server; it is never printed or written.
//
// Usage: node drive.mjs <base-url> <workspace> <log-file> <demo|deadline|budget|compaction|cancel>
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
const SCENARIOS = {
  demo: { objective: IMPROVE, goal: { budget: -1, persistent: true, timeLimit: 3600 } },
  deadline: { objective: IMPROVE, goal: { budget: -1, persistent: true, timeLimit: 180 } },
  budget: { objective: TRAIL, goal: { budget: 16000, persistent: true, timeLimit: 1800 } },
  compaction: { objective: TRAIL, goal: { budget: -1, persistent: true, timeLimit: 1800 } },
  cancel: { objective: IMPROVE, goal: { budget: -1, persistent: true, timeLimit: 3600 } },
};
const scenario = SCENARIOS[SCENARIO];
if (!scenario) throw new Error(`unknown scenario ${SCENARIO}`);
// Overrides for a second run whose first did not reach the condition under test.
if (process.env.TIME_LIMIT) scenario.goal.timeLimit = Number(process.env.TIME_LIMIT);
if (process.env.BUDGET) scenario.goal.budget = Number(process.env.BUDGET);
const MAX_USED = 150_000;
const MAX_MS = 45 * 60_000;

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

await api("POST", "/api/auth/login", { userId: "admin", password: "penguin-2026" });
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
  const line = `${g?.status} round=${g?.rounds} used=${g?.used} wrapUp=${p.wrapUp ?? null} awaiting=${JSON.stringify(p.awaiting ?? [])}`;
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
/** Candidate A's evaluation has finished when its result is in the Workspace; then 2 more minutes. */
async function watchAfterA() {
  const t0 = Date.now();
  while (!fs.existsSync("/ws/results/A.json")) {
    if (Date.now() - t0 > 12 * 60_000) return log("A's evaluation did not finish within 12 minutes");
    await look();
    await sleep(1000);
  }
  log("A's evaluation has finished; watching for 2 more minutes");
  const t1 = Date.now();
  while (Date.now() - t1 < 120_000) {
    await look();
    const s = await api("GET", S);
    if (s.session.status === "running") log("UNEXPECTED: the Session is running");
    await sleep(2000);
  }
  log("2 minutes after A's evaluation: over");
}

await api("POST", `${S}/tasks`, { ...text(scenario.objective), goal: scenario.goal });
log(`goal started: ${JSON.stringify(scenario.goal)} ${scenario.objective}`);

const started = Date.now();
let acted = false;
let failure = null;
for (;;) {
  const g = await look();
  if (!isLive(g)) break;
  if (g.used > MAX_USED || Date.now() - started > MAX_MS) {
    failure = g.used > MAX_USED ? `used ${g.used} > ${MAX_USED}` : "longer than 45 minutes";
    log(`SAFETY STOP: ${failure}`);
    await api("POST", `${S}/goal/stop`);
    await sleep(3000);
    await look();
    break;
  }
  // A label is cut to its first characters, so an evaluation at the end of a longer command does not
  // show in it: then the goal waits on A if the baseline's result is there and A's is not.
  const waitingOnA =
    g.status === "resting" &&
    (g.persistent?.awaiting ?? []).some(
      (w) =>
        /--candidate[ =]+A\b/.test(w) ||
        (w.endsWith("…") &&
          !/--candidate[ =]+(baseline|B)\b/.test(w) &&
          fs.existsSync("/ws/results/baseline.json") &&
          !fs.existsSync("/ws/results/A.json")),
    );
  if (SCENARIO === "demo" && !acted && waitingOnA) {
    await sleep(5000);
    await api("POST", `${S}/tasks`, text(INTERJECTION));
    acted = true;
    log(`interjected: ${INTERJECTION}`);
  }
  if (SCENARIO === "cancel" && !acted && waitingOnA) {
    await sleep(5000);
    acted = true;
    await api("POST", `${S}/goal/stop`);
    log(`POST /goal/stop → ${lastStatus}`);
    continue;
  }
  if (SCENARIO === "compaction" && !acted && usedChanges >= 2) {
    const r = await api("POST", `${S}/tasks`, { ...text(ADDED), steerIfBusy: true });
    acted = true;
    log(`sent into the running Task (steered: ${r.steered === true}, queued: ${r.queued === true}): ${ADDED}`);
  }
  await sleep(SCENARIO === "demo" ? 3000 : 500);
}
// The goal file is final once the Task that ended it has run its stop hook: wait for idle.
await idle();
if (!failure && (SCENARIO === "deadline" || SCENARIO === "cancel")) await watchAfterA();
if (!failure && SCENARIO === "cancel") {
  await api("POST", `${S}/tasks`, text(ORDINARY));
  log(`ordinary message: ${ORDINARY}`);
  await sleep(2000);
  await idle();
  await look();
}
const session = await idle();
log(`final goal: ${JSON.stringify(await goal())}`);
log(`trace: ${session.tracePath}`);
if (["demo", "cancel", "compaction"].includes(SCENARIO)) log(`acted: ${acted}`);
if (failure) process.exit(2);
