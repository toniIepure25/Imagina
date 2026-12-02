import assert from "node:assert/strict";
import { chromium, firefox, webkit } from "@playwright/test";

const BASE = "http://127.0.0.1:3000";
const API = "http://127.0.0.1:8000/api/platform";

const created = await fetch(`${API}/sessions`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    user_id: "a11y-user",
    workflow_id: "public_speaking_rehearsal",
    goal: "Accessibility smoke test",
    consent: {
      local_processing: true,
      non_clinical_acknowledgement: true,
      stop_control_acknowledgement: true,
      optional_sensors: false,
    },
    seed: 7,
  }),
}).then((response) => response.json());

const browserName = process.env.IMAGINA_BROWSER ?? "chromium";
const browserType = { chromium, firefox, webkit }[browserName];
if (!browserType) throw new Error(`unknown browser: ${browserName}`);
const browser = await browserType.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
const errors = [];
page.on("console", (message) => {
  if (message.type() === "error") errors.push(message.text());
});
page.on("pageerror", (error) => errors.push(String(error)));

const audits = [];

async function audit(label) {
  await page.waitForTimeout(400);
  const result = await page.evaluate(() => {
    const issues = [];
    const nameOf = (element) => {
      const aria = element.getAttribute("aria-label");
      if (aria && aria.trim()) return aria.trim();
      const labelledby = element.getAttribute("aria-labelledby");
      if (labelledby) {
        const text = labelledby
          .split(/\s+/)
          .map((id) => document.getElementById(id)?.textContent ?? "")
          .join(" ")
          .trim();
        if (text) return text;
      }
      if (element.labels?.length) {
        const text = Array.from(element.labels)
          .map((item) => item.textContent ?? "")
          .join(" ")
          .trim();
        if (text) return text;
      }
      return (element.textContent ?? "").trim() || element.getAttribute("placeholder") || "";
    };

    for (const element of document.querySelectorAll("a, button, input, select, textarea")) {
      if (element.closest('[aria-hidden="true"]')) continue;
      if (!nameOf(element)) {
        issues.push(`unnamed ${element.tagName.toLowerCase()}: ${element.outerHTML.slice(0, 120)}`);
      }
      if (Number(element.getAttribute("tabindex") ?? 0) > 0) {
        issues.push(`positive tabindex on ${element.tagName.toLowerCase()}`);
      }
    }
    for (const image of document.querySelectorAll("img")) {
      if (!image.hasAttribute("alt")) issues.push(`image without alt: ${image.getAttribute("src")}`);
    }
    const ids = Array.from(document.querySelectorAll("[id]")).map((item) => item.id);
    const duplicates = ids.filter((id, index) => ids.indexOf(id) !== index);
    if (duplicates.length) issues.push(`duplicate ids: ${[...new Set(duplicates)].join(", ")}`);
    return {
      issues,
      headings: document.querySelectorAll("h1").length,
      main: document.querySelectorAll("main").length,
    };
  });
  assert.equal(result.main, 1, `${label}: expected one main landmark`);
  assert.equal(result.headings, 1, `${label}: expected one h1`);
  assert.deepEqual(result.issues, [], `${label}: accessibility issues`);
  audits.push({ label, ...result });
}

await page.goto(`${BASE}/platform`, { waitUntil: "networkidle" });
await audit("home");

await page.goto(`${BASE}/platform/research`, { waitUntil: "networkidle" });
await page.getByText("Enroll a local pseudonym").waitFor();
await audit("research");

await page.goto(`${BASE}/platform/sensors`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: "Sensor replay lab" }).waitFor();
await audit("sensors");

await page.goto(`${BASE}/platform/session/${created.session.session_id}`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: "Accessibility smoke test" }).waitFor();
await audit("session");

await page.goto(`${BASE}/platform/worlds`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: /Persistent worlds/ }).waitFor();
await audit("worlds");

await page.goto(`${BASE}/platform/lab`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: /Train one dimension/ }).waitFor();
await audit("lab");

await page.goto(`${BASE}/platform/progress`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: /Separate measurements/ }).waitFor();
await audit("progress");

await page.goto(`${BASE}/platform/replay/${created.session.session_id}`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: "Event replay" }).waitFor();
await audit("replay");

await page.goto(`${BASE}/platform/simulator`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: /Rehearse the conversation/ }).waitFor();
await audit("simulator");

await page.goto(`${BASE}/platform/preparation`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: /Prepare attention/ }).waitFor();
await audit("preparation");

await page.goto(`${BASE}/platform/settings`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: /Data & privacy/ }).waitFor();
await audit("settings");

const skipLink = page.getByRole("link", { name: /Skip to (main )?content/ });
let skipLinkTabStop = false;
if (browserName === "webkit") {
  await skipLink.focus();
} else {
  await page.keyboard.press("Home");
  await page.keyboard.press("Tab");
  const focusedText = await page.evaluate(() => document.activeElement?.textContent?.trim() ?? "");
  assert.match(focusedText, /Skip to (main )?content/, "first tab stop should be the skip link");
  skipLinkTabStop = true;
}
await page.keyboard.press("Enter");
assert.equal(await page.evaluate(() => window.location.hash), "#main");

await page.emulateMedia({ reducedMotion: "reduce" });
const motion = await page.evaluate(() => {
  const element = document.querySelector(".platform-root *");
  if (!element) return null;
  const style = getComputedStyle(element);
  return { animation: style.animationDuration, transition: style.transitionDuration };
});
assert.ok(motion, "expected a platform element");

assert.equal(errors.length, 0, `console errors: ${errors.join(" | ")}`);
console.log(
  JSON.stringify({
    status: "passed",
    pages: audits.map((item) => item.label),
    skip_link: true,
    skip_link_tab_stop: skipLinkTabStop,
    reduced_motion: motion,
    console_errors: errors.length,
  }),
);
await browser.close();
