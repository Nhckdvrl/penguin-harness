// Looks at the run's conversation in the real Web App while it runs, and saves a screenshot when the driver
// asks for one. It runs in the application container's network and only looks: it signs in, sets the
// account's language and theme, closes the notice about the initial password, opens or closes the panel on the
// right, and never types or sends.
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
    const { over, panel } = JSON.parse(fs.readFileSync(`/shots/${f}`, "utf8"));
    const toggle = page.getByTestId("dock-toggle-right");
    if ((await toggle.getAttribute("aria-expanded", { timeout: 3000 }).catch(() => null)) !== String(panel === "open")) {
      await toggle.click({ timeout: 3000 }).catch((e) => log(`no toggle: ${String(e).slice(0, 120)}`));
      await sleep(600);
    }
    const hints = page.locator('[data-tooltip^="waiting for"]');
    if (over) await (over === "state" ? hints.last() : hints.first()).hover({ timeout: 3000 }).catch((e) => log(`no hover: ${String(e).slice(0, 120)}`));
    else await page.mouse.move(700, 5);
    await sleep(over ? 1200 : 700);
    await page.screenshot({ path: `/shots/${name}.png` });
    fs.writeFileSync(`/shots/${name}.done`, new Date().toISOString());
    log(`saved ${name} (panel ${await toggle.getAttribute("aria-expanded").catch(() => null)})`);
  }
  await sleep(200);
}
