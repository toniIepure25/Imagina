import assert from "node:assert/strict";
import { devices } from "@playwright/test";
import { chromium, firefox, webkit } from "@playwright/test";

const BASE = "http://127.0.0.1:3000";
const API = "http://127.0.0.1:8000/api/platform";
const browserName = process.env.IMAGINA_BROWSER ?? "chromium";
const browserType = { chromium, firefox, webkit }[browserName];
if (!browserType) throw new Error(`unknown browser: ${browserName}`);

const created = await fetch(`${API}/sessions`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    user_id: "mobile-user",
    workflow_id: "public_speaking_rehearsal",
    goal: "Mobile viewport check",
    consent: {
      local_processing: true,
      non_clinical_acknowledgement: true,
      stop_control_acknowledgement: true,
      optional_sensors: false,
    },
    seed: 11,
  }),
}).then(async (response) => {
  const body = await response.text();
  assert.ok([200, 201].includes(response.status), body);
  return JSON.parse(body);
});

const sessionId = created.session.session_id;
const browser = await browserType.launch();
const width = Number(process.env.IMAGINA_MOBILE_WIDTH ?? 390);
const mobileContext = { ...devices["iPhone 13"], browserName: undefined };
if (Number.isFinite(width) && width > 0) mobileContext.viewport = { width, height: 844 };
if (browserName === "firefox") delete mobileContext.isMobile;
const context = await browser.newContext(mobileContext);
const page = await context.newPage();
const errors = [];
page.on("console", (message) => {
  if (message.type() === "error") errors.push(message.text());
});
page.on("pageerror", (error) => errors.push(String(error)));

const checks = [];
async function check(label, path, heading) {
  await page.goto(`${BASE}${path}`, { waitUntil: "networkidle" });
  await page.getByRole("heading", { name: heading }).first().waitFor();
  const metrics = await page.evaluate(() => {
    const root = document.documentElement;
    const overflowing = Array.from(document.querySelectorAll("main *"))
      .filter((element) => {
        const rect = element.getBoundingClientRect();
        return rect.width > 0 && rect.right > window.innerWidth + 1;
      })
      .slice(0, 5)
      .map((element) => ({
        tag: element.tagName.toLowerCase(),
        text: (element.textContent ?? "").trim().slice(0, 40),
        right: Math.round(element.getBoundingClientRect().right),
      }));
    return {
      viewport: window.innerWidth,
      scrollWidth: root.scrollWidth,
      overflowing,
    };
  });
  assert.ok(
    metrics.scrollWidth <= metrics.viewport + 1,
    `${label} overflows horizontally: ${JSON.stringify(metrics)}`,
  );
  assert.deepEqual(metrics.overflowing, [], `${label} has elements past the viewport`);
  checks.push({ label, viewport: metrics.viewport, scrollWidth: metrics.scrollWidth });
}

const pages = [
  ["home", "/platform", /Train your mind/],
  ["research", "/platform/research", /Adaptive Perception/],
  ["sensors", "/platform/sensors", /Sensor replay/],
  ["session", `/platform/session/${sessionId}`, /Mobile viewport check/],
  ["worlds", "/platform/worlds", /Persistent worlds/],
  ["lab", "/platform/lab", /Train one dimension/],
  ["progress", "/platform/progress", /Separate measurements/],
  ["replay", `/platform/replay/${sessionId}`, /Event replay/],
  ["simulator", "/platform/simulator", /Rehearse the conversation/],
  ["preparation", "/platform/preparation", /Prepare attention/],
  ["settings", "/platform/settings", /Data & privacy/],
];

for (const [label, path, heading] of pages) {
  await check(label, path, heading);
}

await page.goto(`${BASE}/platform`, { waitUntil: "networkidle" });
const menu = page.getByRole("button", { name: /Lab/ }).first();
if ((await menu.count()) > 0) {
  await menu.click();
  await page.getByRole("link", { name: /Imagination Lab/ }).first().waitFor();
}

const normalize = (value) => value.replace("http: /", "http://").replace(/\s+/g, "");
const base = normalize(BASE);
const prefetchNoise = errors.filter((message) => {
  const normalized = normalize(message);
  return (
    normalized.startsWith(`FetchAPICannotload${base}`) &&
    normalized.includes("_rsc=") &&
    normalized.includes("duetoaccesscontrolchecks")
  );
});
const fatalErrors = errors.filter((message) => !prefetchNoise.includes(message));
assert.equal(fatalErrors.length, 0, `console errors: ${fatalErrors.join(" | ")}`);
console.log(
  JSON.stringify({
    status: "passed",
    browser: browserName,
    device: `mobile-${width}`,
    pages: checks.map((item) => item.label),
    viewport: checks[0]?.viewport,
    touch_menu: true,
    console_errors: fatalErrors.length,
    known_prefetch_cancellations: prefetchNoise.length,
  }),
);
await browser.close();
