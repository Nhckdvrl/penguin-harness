/**
 * A persistent goal (PRFC-0032) in a real browser against the real server and the shipped goal
 * plugin; the model is the shared mock ("persistent goal test" in mock-llm.mjs).
 *
 * - Given a persistent goal whose model starts a service and a long evaluation in the background
 *   and asks to rest, the goal line reads resting and names the evaluation, and after a reload it
 *   still does. The hints on what it waits for and on the state name the service as well.
 * - Given the goal at rest, the goal line's stop ends it as cancelled, with no further model
 *   request; a reload still says so, until the person writes again.
 * - Given a goal that has ended on a page, or one left before it was sent, the next goal there
 *   starts from the defaults: no budget, not persistent, no time limit.
 * - Given long names and figures, the line keeps the objective readable at every width, and leaves
 *   out the figures in a narrow column. A tap on its details opens the rounds, the Tokens, the time
 *   and all the awaited work.
 * - Given long settings on a small phone, they stay clear of the × that leaves goal mode.
 */
import { test, expect } from "@playwright/test";
import { watchSocket } from "./api-socket.mjs";
import { provisionAndLogin } from "./auth.mjs";

const BASE = process.env.BASE_URL;
const MOCK = process.env.MOCK_URL;
const OBJECTIVE = "persistent goal test: improve validation accuracy";

test.setTimeout(90_000);
test.use({ actionTimeout: 10_000 });

/** Opens a new conversation on the mock model and returns its Session's id. */
async function openConversation(page, user) {
  await provisionAndLogin(page.request, user, "password123");
  const projectId = (await (await page.request.get(`${BASE}/api/projects`)).json()).projects[0]
    .projectId;
  const models = await page.request.put(`${BASE}/api/projects/${projectId}/models`, {
    data: {
      defaultModel: { provider: "custom", modelId: "claude-4-8" },
      models: [
        {
          provider: "custom",
          modelId: "claude-4-8",
          apiKey: "sk-mock",
          baseUrl: MOCK,
          contextWindow: 200000,
        },
      ],
    },
  });
  expect(models.ok(), await models.text()).toBeTruthy();
  const sess = await (
    await page.request.post(`${BASE}/api/projects/${projectId}/agents/default_agent/sessions`, {
      data: { provider: "custom", modelId: "claude-4-8", approvalMode: "allow-all" },
    })
  ).json();
  await page.goto(`${BASE}/chat/${sess.session.sessionId}`);
  await page.getByPlaceholder(/输入消息/).waitFor();
  return sess.session.sessionId;
}

/** Makes the goal on the chip, which has the defaults, persistent with a budget and a time limit. */
async function setPersistent(page, budget = "15000", timeLimit = "1h") {
  await page.getByRole("button", { name: "预算不限", exact: true }).click();
  await page.locator("#goal-budget-input").fill(budget);
  await page.getByRole("switch", { name: "持续" }).click();
  await expect(page.locator("#goal-time-limit-input")).toHaveValue("");
  await page.locator("#goal-time-limit-input").fill(timeLimit);
  await page.locator("#goal-time-limit-input").press("Enter");
  await expect(page.getByRole("button", { name: `持续 ${timeLimit}` })).toBeVisible();
}

/** Starts the objective as a persistent goal and returns its line once it rests. */
async function startPersistentGoal(page) {
  await page.getByRole("button", { name: "更多输入方式" }).click();
  await page.getByRole("button", { name: /^目标模式 / }).click();
  await setPersistent(page);
  await page.getByPlaceholder(/输入消息/).fill(OBJECTIVE);
  await page.getByRole("button", { name: "发送" }).click();
  const line = page.locator(".ui-frame", { hasText: OBJECTIVE }).first();
  await expect(line.getByText("休眠中")).toBeVisible({ timeout: 30_000 });
  return line;
}

test("a persistent goal rests on its evaluation, survives a reload, and stops at rest", async ({
  page,
}) => {
  const sessionId = await openConversation(page, "persistentgoal");
  const line = await startPersistentGoal(page);
  await expect(line.getByText("等待 sleep 120")).toBeVisible();
  await expect(line.getByText(/已用 .+ \/ 1h 00m/)).toBeVisible();

  await page.reload();
  const restored = page.locator(".ui-frame", { hasText: OBJECTIVE }).first();
  await expect(restored.getByText("休眠中")).toBeVisible({ timeout: 15_000 });
  await expect(restored.getByText("等待 sleep 120")).toBeVisible();

  const hint = page.getByText("等待 sleep 120 · sleep 180");
  for (const part of ["+1", "休眠中"]) {
    await restored.getByText(part).hover();
    await expect(hint).toBeVisible();
    await page.mouse.move(0, 0);
    await expect(hint).toBeHidden();
  }

  await restored.getByRole("button", { name: "目标详情" }).click();
  await expect(page.getByRole("group", { name: "目标详情" }).locator("li")).toHaveText([
    "sleep 120",
    "sleep 180",
  ]);

  const goal = await (await page.request.get(`${BASE}/api/sessions/${sessionId}/goal`)).json();
  expect(goal.goal).toMatchObject({
    status: "resting",
    persistent: { awaiting: ["sleep 180", "sleep 120"] },
  });

  await restored.getByRole("button", { name: "停止目标" }).click();
  await expect(restored.getByText("已取消")).toBeVisible();
  const after = await (await page.request.get(`${BASE}/api/sessions/${sessionId}/goal`)).json();
  expect(after.goal.status).toBe("cancelled");

  await page.reload();
  const ended = page.locator(".ui-frame", { hasText: OBJECTIVE }).first();
  await expect(ended.getByText("已取消")).toBeVisible({ timeout: 15_000 });
  await expect(ended.getByText(/已用 .+ \/ 1h 00m/)).toBeVisible();
  await page.getByPlaceholder(/输入消息/).fill("thanks");
  await page.getByRole("button", { name: "发送" }).click();
  await expect(ended.getByText("已取消")).toBeHidden();
});

test("the next goal on the page takes no setting of the one before it", async ({ page }) => {
  const socket = await watchSocket(page);
  const sessionId = await openConversation(page, "nextgoal");
  const ta = page.getByPlaceholder(/输入消息/);
  const goalCommand = async () => {
    await ta.fill("/goal");
    await ta.press("Enter");
  };
  // Set, but left before it is sent: the command that enters goal mode also leaves it.
  await goalCommand();
  await setPersistent(page);
  await goalCommand();

  const line = await startPersistentGoal(page);
  await line.getByRole("button", { name: "停止目标" }).click();
  await expect(line.getByText("已取消")).toBeVisible();

  await goalCommand();
  await expect(page.getByRole("button", { name: "预算不限", exact: true })).toBeVisible();
  const tasks = `/api/sessions/${sessionId}/tasks`;
  socket.answer("POST", tasks, { status: 202, body: { sessionId } });
  const sent = socket.nextCall((call) => call.method === "POST" && call.path === tasks);
  await ta.fill("the next goal");
  await page.getByRole("button", { name: "发送" }).click();
  expect((await sent).body.goal).toEqual({ budget: -1 });
});

test.describe("on a touch screen", () => {
  test.use({ hasTouch: true });

  test("the objective stays readable at any width, and a tap opens the facts in full", async ({
    page,
  }) => {
    const socket = await watchSocket(page);
    const sessionId = await openConversation(page, "narrowgoal");
    const inMinutes = (n) => new Date(Date.now() + n * 60_000).toISOString();
    const server = "Serve the features that the evaluation reads on port 8031";
    const evaluation = "Evaluate candidate A: python evaluate.py --candidate candidates/a.json";
    socket.answer("GET", `/api/sessions/${sessionId}/goal`, {
      status: 200,
      body: {
        goal: {
          objective: OBJECTIVE,
          status: "resting",
          budget: 500_000,
          used: 128_400,
          rounds: 3,
          persistent: {
            startedAt: inMinutes(-83),
            deadline: inMinutes(157),
            endedAt: null,
            wrapUp: null,
            awaiting: [server, evaluation],
          },
        },
      },
    });
    await page.reload();

    const line = page.locator(".ui-frame", { hasText: OBJECTIVE }).first();
    const details = page.getByRole("group", { name: "目标详情" });
    for (const width of [1280, 800, 600, 360]) {
      await page.setViewportSize({ width, height: 800 });
      // Room for some words of it, not for an ellipsis alone.
      expect((await line.getByText(OBJECTIVE).boundingBox()).width).toBeGreaterThan(80);
      await expect(line.getByText("第 3 轮 · tokens 128.4k/500k")).toBeVisible({
        visible: width === 1280,
      });
      await expect(line.getByText("已用 1h 23m / 4h 00m")).toBeVisible({ visible: width === 1280 });

      await line.getByRole("button", { name: "目标详情" }).tap();
      await expect(details).toBeInViewport({ ratio: 1 });
      await expect(details.locator("dt")).toHaveText(["轮次", "Token", "用时", "等待"]);
      await expect(details.locator("dd")).toHaveText([
        "3",
        "128.4k / 500k",
        "1h 23m / 4h 00m",
        `${evaluation}${server}`,
      ]);
      await page.getByPlaceholder(/输入消息/).tap();
      await expect(details).toBeHidden();
    }
  });

  test("long settings stay clear of the goal chip's × on a small phone", async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 640 });
    await openConversation(page, "smallphone");
    const ta = page.getByPlaceholder(/输入消息/);
    await ta.fill("/goal");
    await ta.press("Enter");
    await setPersistent(page, "1500k", "12h30m");
    const settings = page.getByRole("button", { name: "预算 1.5M，持续 12h30m" });
    const leave = page.getByRole("button", { name: "退出目标模式" });
    const { x, width } = await settings.boundingBox();
    expect(x + width).toBeLessThanOrEqual((await leave.boundingBox()).x);
  });
});
