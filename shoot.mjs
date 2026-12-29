// Looks at the run's conversation in the real Web App while it runs, and saves a screenshot when the driver
// asks for one. It runs in the application container's network and only looks: it signs in, sets the
// account's language and theme, closes the notice about the initial password, opens or closes the panel on the
// right, opens the steps that hold a refused call, and never types or sends.
// Desktop width, light theme, English.
//
// The driver leaves files in /shots: `session` with the Session's id, then `<name>.want` for each picture;
// the answer is `<name>.png`, and `<name>.done` once it is written.
import fs from "node:fs";
import { createRequire } from "node:module";
const require = createRequire("/harness/packages/web/");
const { chromium } = require("/harness/node_modules/.pnpm/playwright-core@1.61.1/node_modules/playwright-core");
const BASE = "http://localhost:17369";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const log = (x) => console.log(new Date().toISOString(), x);

while (!fs.existsSync("/shots/session")) await sleep(200);
const sid = fs.readFileSync("/shots/session", "utf8").trim();
const browser = await chromium.launch({ executablePath: "/ms-playwright/chromium-1255/chrome-linux64/chrome", args: ["--no-sandbox"] });
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: "light", deviceScaleFactor: 1.5 });
await ctx.request.post(`${BASE}/api/auth/login`, { data: { userId: "admin", password: "penguin-2026" } });
await ctx.request.put(`${BASE}/api/me/prefs`, { data: { lang: "en", themeId: "github", colorMode: "light" } });
const page = await ctx.newPage();
await page.goto(`${BASE}/chat/${sid}`);
log(`looking at ${sid}`);
const notice = page.getByText("Change now");
// The notice comes a moment after the page; its close button stands at the right end of the bar.
await notice.waitFor({ timeout: 8000 }).catch(() => log("no notice about the password"));
/** Opens, in the conversation, each call that the goal's hook refused, with the group of steps it stands in, and puts
 *  the first such group at the top. A click on a head or a row only folds it out. Answers how many it opened. */
async function openRefused() {
  const groups = page.locator("div[data-step-view]");
  let opened = 0;
  let first = null;
  for (let g = 0; g < (await groups.count()); g++) {
    const card = groups.nth(g);
    const head = card.locator("button[data-group-header]");
    if ((await head.count()) === 0) continue;
    if ((await head.getAttribute("aria-expanded")) === "false") await head.click({ timeout: 3000 });
    await sleep(350);
    const failed = card.locator('[data-kind="tool"][data-state="error"]');
    let here = 0;
    for (let k = 0; k < (await failed.count()); k++) {
      const row = failed.nth(k);
      const toggle = row.locator("button[aria-expanded]").first();
      if ((await toggle.getAttribute("aria-expanded")) === "false") await toggle.click({ timeout: 3000 });
      await sleep(350);
      const body = await row.locator("xpath=..").innerText();
      if (/denied by the goal hook/.test(body)) here += 1;
      else await toggle.click({ timeout: 3000 });      // it failed for a reason of its own
    }
    if (here === 0) await head.click({ timeout: 3000 });
    else first ??= card;
    opened += here;
    await sleep(250);
  }
  if (first) await first.evaluate((el) => el.scrollIntoView({ block: "start" }));
  return opened;
}

for (;;) {
  if (await notice.isVisible().catch(() => false)) {
    await page.mouse.click(1421, 14);
    log("closed the notice about the password");
    await sleep(300);
  }
  for (const f of fs.readdirSync("/shots").filter((x) => x.endsWith(".want") && !fs.existsSync(`/shots/${x.slice(0, -5)}.done`))) {
    const name = f.slice(0, -5);
    // `over`: where on the goal's line to point the mouse, for what the page shows only then: at the words
    // "waiting for ..." or at the state behind them, which carry the same hint. `panel`: whether the panel on the
    // right is to be open; it opens by itself when a subagent starts.
    // `refused`: open the calls that the goal's hook refused, so that the picture shows the reason.
    const { over, panel, refused } = JSON.parse(fs.readFileSync(`/shots/${f}`, "utf8"));
    const toggle = page.getByTestId("dock-toggle-right");
    if ((await toggle.getAttribute("aria-expanded", { timeout: 3000 }).catch(() => null)) !== String(panel === "open")) {
      await toggle.click({ timeout: 3000 }).catch((e) => log(`no toggle: ${String(e).slice(0, 120)}`));
      await sleep(600);
    }
    const hints = page.locator('[data-tooltip^="waiting for"]');
    if (over) await (over === "state" ? hints.last() : hints.first()).hover({ timeout: 3000 }).catch((e) => log(`no hover: ${String(e).slice(0, 120)}`));
    else await page.mouse.move(700, 5);
    const opened = refused ? await openRefused().catch((e) => log(`could not open the refused calls: ${String(e).slice(0, 200)}`) ?? -1) : null;
    if (refused) await page.mouse.move(700, 5);
    await sleep(over ? 1200 : 700);
    if (opened !== 0) await page.screenshot({ path: `/shots/${name}.png` });
    fs.writeFileSync(`/shots/${name}.done`, new Date().toISOString());
    log(`${opened === 0 ? "nothing to open for" : "saved"} ${name} (panel ${await toggle.getAttribute("aria-expanded").catch(() => null)}${refused ? `, refused calls opened: ${opened}` : ""})`);
    // Everything folded again and the page back at the end of the conversation, as for a reader who just came.
    if (refused) await page.reload().catch((e) => log(`no reload: ${String(e).slice(0, 120)}`));
  }
  await sleep(200);
}
