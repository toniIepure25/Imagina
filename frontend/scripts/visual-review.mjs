import { mkdirSync } from "node:fs";
import { chromium } from "playwright";

const BASE = process.env.IMAGINA_BASE ?? "http://localhost:3000";
const OUT = process.env.IMAGINA_SHOTS ?? "../.pytest_tmp2/screens";
mkdirSync(OUT, { recursive: true });

const pages = [
  ["home", "/platform"],
  ["lab", "/platform/lab"],
  ["worlds", "/platform/worlds"],
  ["preparation", "/platform/preparation"],
  ["simulator", "/platform/simulator"],
  ["progress", "/platform/progress"],
  ["research", "/platform/research"],
  ["settings", "/platform/settings"],
];

const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
const page = await context.newPage();
const errors = [];
page.on("console", (message) => {
  if (message.type() === "error") errors.push(message.text());
});
page.on("pageerror", (error) => errors.push(String(error)));

for (const [name, path] of pages) {
  await page.goto(`${BASE}${path}`, { waitUntil: "networkidle" });
  await page.waitForTimeout(1200);
  await page.screenshot({ path: `${OUT}/${name}.png`, fullPage: true });
  console.log(`captured ${name}`);
}

await browser.close();
console.log(JSON.stringify({ status: errors.length === 0 ? "passed" : "errors", errors }));
