import path from "node:path";
import { chromium } from "@playwright/test";

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 1100 }, deviceScaleFactor: 1 });
const errors = [];
page.on("console", (message) => {
  if (message.type() === "error") errors.push(message.text());
});
page.on("pageerror", (error) => errors.push(String(error)));

const out = path.join("D:", "ComputaCenter", "Imagina", "docs", "platform", "assets");
await page.goto("http://127.0.0.1:3000/platform", { waitUntil: "networkidle" });
await page.waitForTimeout(800);
await page.screenshot({ path: path.join(out, "platform-home.png"), fullPage: true });

await page.goto("http://127.0.0.1:3000/platform/research", { waitUntil: "networkidle" });
await page.getByText("Enroll a local pseudonym").waitFor();
await page.getByPlaceholder("e.g. pilot-001").fill(`capture-${Date.now()}`);
const consents = page.locator('input[type="checkbox"]');
for (let index = 0; index < 3; index += 1) await consents.nth(index).check();
await page.getByRole("button", { name: /Enroll and reveal condition/ }).click();
await page.getByText("Assigned condition").waitFor();
await page.locator("select").selectOption("transfer");
await page.getByRole("button", { name: /^Start trial$/ }).click();
await page.getByTestId("apit-sequence").waitFor();
await page.waitForTimeout(300);
await page.screenshot({ path: path.join(out, "platform-research.png"), fullPage: true });

await page.goto("http://127.0.0.1:3000/platform/worlds", { waitUntil: "networkidle" });
await page.getByRole("heading", { name: /Persistent worlds/ }).waitFor();
await page.waitForTimeout(500);
await page.screenshot({ path: path.join(out, "platform-worlds.png"), fullPage: true });

await page.goto("http://127.0.0.1:3000/platform/lab", { waitUntil: "networkidle" });
await page.getByRole("heading", { name: /Train one dimension/ }).waitFor();
await page.getByRole("button", { name: /Mental rotation/ }).click();
await page.waitForTimeout(300);
await page.screenshot({ path: path.join(out, "platform-lab.png"), fullPage: true });

await page.goto("http://127.0.0.1:3000/platform/progress", { waitUntil: "networkidle" });
await page.getByLabel("Local pseudonym").fill("e2e-ui-user");
await page.getByRole("button", { name: "Load progress" }).click();
await page.waitForTimeout(500);
await page.screenshot({ path: path.join(out, "platform-progress.png"), fullPage: true });

await page.goto("http://127.0.0.1:3000/platform/simulator", { waitUntil: "networkidle" });
await page.getByText("Scenario library").waitFor();
await page.waitForTimeout(300);
await page.screenshot({ path: path.join(out, "platform-simulator.png"), fullPage: true });

await page.goto("http://127.0.0.1:3000/platform/preparation", { waitUntil: "networkidle" });
await page.getByText("Available protocols").waitFor();
await page.waitForTimeout(300);
await page.screenshot({ path: path.join(out, "platform-preparation.png"), fullPage: true });

await page.goto("http://127.0.0.1:3000/platform/settings", { waitUntil: "networkidle" });
await page.getByText("Local records").waitFor();
await page.waitForTimeout(300);
await page.screenshot({ path: path.join(out, "platform-settings.png"), fullPage: true });

console.log(JSON.stringify({ errors, home: "ok", research: "ok", settings: "ok" }));
await browser.close();
