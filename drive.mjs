// Drives the #170 demo against a local server: configures step-5 through Step Plan, starts the
// persistent goal, interjects while candidate A's evaluation runs and the goal rests, and waits
// for the goal to end. The StepFun key is read from ~/.config/stepfun.env inside this process
// and sent only to the local server; it is never printed or written.
//
// Usage: node drive.mjs <base-url> <workspace> <log-file>
import fs from "node:fs";
import os from "node:os";

const [BASE, WORKSPACE, LOG] = process.argv.slice(2);
const OBJECTIVE = "Improve validation accuracy in at most two candidate attempts.";
const INTERJECTION =
  "How is it going? Also add a constraint: the candidate must use no more tokens than the baseline.";
const STEP_PLAN = "https://api.stepfun.com/step_plan/v1";

const log = (line) => {
  const text = `${new Date().toISOString()} ${line}`;
  fs.appendFileSync(LOG, `${text}\n`);
  console.log(text);
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let cookie = "";
async function api(method, path, body) {
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers: { "content-type": "application/json", ...(cookie ? { cookie } : {}) },
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  });
  const set = res.headers.get("set-cookie");
  if (set) cookie = set.split(";")[0];
  const text = await res.text();
  if (!res.ok) throw new Error(`${method} ${path} → ${res.status} ${text.slice(0, 300)}`);
  return text ? JSON.parse(text) : null;
}

const env = fs.readFileSync(`${os.homedir()}/.config/stepfun.env`, "utf8");
const apiKey = /STEPFUN_API_KEY=(.*)/.exec(env)[1].trim().replace(/^["']|["']$/g, "");

await api("POST", "/api/auth/login", { userId: "admin", password: "penguin-2026" });
const projectId = (await api("GET", "/api/projects")).projects[0].projectId;
await api("PUT", `/api/projects/${projectId}/models`, {
  defaultModel: { provider: "custom", modelId: "step-5" },
  models: [
    {
      provider: "custom",
      modelId: "step-5",
      apiKey,
      baseUrl: STEP_PLAN,
      clientType: "openai-chat",
      contextWindow: 256000,
    },
  ],
});
log(`models: step-5 through ${STEP_PLAN}`);
const created = await api("POST", `/api/projects/${projectId}/agents/default_agent/sessions`, {
  provider: "custom",
  modelId: "step-5",
  approvalMode: "allow-all",
  workspace: WORKSPACE,
});
const sessionId = created.session.sessionId;
log(`session ${sessionId}`);

await api("POST", `/api/sessions/${sessionId}/tasks`, {
  input: [{ type: "text", text: OBJECTIVE }],
  goal: { budget: -1, persistent: true, timeLimit: 3600 },
});
log(`goal started: ${OBJECTIVE}`);

const goal = async () => (await api("GET", `/api/sessions/${sessionId}/goal`)).goal;
const live = (g) => g && ["active", "resting", "wrapping_up"].includes(g.status);
let last = "";
let interjected = false;
const started = Date.now();
while (Date.now() - started < 50 * 60_000) {
  const g = await goal();
  const line = `${g?.status} round=${g?.rounds} used=${g?.used} awaiting=${JSON.stringify(g?.persistent?.awaiting ?? [])}`;
  if (line !== last) log(`goal: ${line}`);
  last = line;
  const waitingOnA = (g?.persistent?.awaiting ?? []).some((w) => /candidate[ =]+A\b|--candidate A/.test(w));
  if (!interjected && g?.status === "resting" && waitingOnA) {
    await sleep(5000);
    await api("POST", `/api/sessions/${sessionId}/tasks`, {
      input: [{ type: "text", text: INTERJECTION }],
    });
    interjected = true;
    log(`interjected: ${INTERJECTION}`);
  }
  if (!live(g)) break;
  await sleep(3000);
}
// The goal file is final once the Task that ended it has run its stop hook: wait for idle.
for (let i = 0; i < 60; i++) {
  const s = await api("GET", `/api/sessions/${sessionId}`);
  if (s.session.status !== "running") break;
  await sleep(2000);
}
const session = await api("GET", `/api/sessions/${sessionId}`);
log(`final goal: ${JSON.stringify(await goal())}`);
log(`trace: ${session.session.tracePath}`);
log(`interjected: ${interjected}`);
