import assert from "node:assert/strict";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { chromium, firefox, webkit } from "@playwright/test";

const API = "http://127.0.0.1:8000/api/platform";
const BASE = "http://127.0.0.1:3000";

async function clickButton(page, name) {
  const button = page.getByRole("button", { name }).first();
  await button.waitFor({ state: "visible", timeout: 15000 });
  await button.click();
}

async function answerCurrentTrial(page) {
  const hideScene = page.getByRole("button", { name: /Hide scene and reconstruct/ });
  if ((await hideScene.count()) > 0) {
    await hideScene.first().click();
    await page.locator("#reconstruction").waitFor();
  }
  const hideSequence = page.getByRole("button", { name: /Hide sequence and reconstruct/ });
  if ((await hideSequence.count()) > 0) {
    await hideSequence.first().click();
    await page.locator("#sequence-answer").waitFor();
  }
  const hideStudy = page.getByRole("button", { name: /Hide study list and show probe/ });
  if ((await hideStudy.count()) > 0) {
    await hideStudy.first().click();
    await page.getByRole("button", { name: "seen", exact: true }).waitFor();
  }
  if ((await page.locator("#reconstruction").count()) > 0) {
    await page.locator("#reconstruction").fill("lantern: brass");
    return;
  }
  if ((await page.locator("#sequence-answer").count()) > 0) {
    await page.locator("#sequence-answer").fill("A B C");
    return;
  }
  if ((await page.getByText("Which configuration results?").count()) > 0) {
    await page.getByRole("button", { name: /^Peg/ }).first().click();
    return;
  }
  if ((await page.getByText("Which cells are pierced after unfolding?").count()) > 0) {
    await page.getByRole("button", { name: /^\(/ }).first().click();
    return;
  }
  for (const label of ["seen", "rotated"]) {
    const option = page.getByRole("button", { name: label, exact: true });
    if ((await option.count()) > 0) {
      await option.first().click();
      return;
    }
  }
  const numbers = page.locator('input[type="number"]');
  if ((await numbers.count()) >= 2) {
    await numbers.nth(0).fill("0");
    await numbers.nth(1).fill("0");
    return;
  }
  const visibleText = (await page.locator("body").innerText()).slice(0, 600);
  throw new Error(`No recognized trial input on screen: ${visibleText}`);
}

async function assertSecurityHeaders(url, label) {
  const response = await fetch(url);
  assert.equal(response.status, 200, `${label} header probe returned ${response.status}`);
  for (const [name, expected] of Object.entries({
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "x-frame-options": "DENY",
    "permissions-policy": "camera=(), microphone=(), geolocation=()",
    "cross-origin-opener-policy": "same-origin",
    "cross-origin-resource-policy": "same-origin",
    "x-permitted-cross-domain-policies": "none",
  })) {
    assert.equal(response.headers.get(name), expected, `${label} missing ${name}`);
  }
  if (label === "backend") {
    assert.equal(response.headers.get("cache-control"), "no-store", `${label} missing cache-control`);
  }
}

await assertSecurityHeaders("http://127.0.0.1:8000/api/health", "backend");
await assertSecurityHeaders(`${BASE}/platform`, "frontend");

const created = await fetch(`${API}/sessions`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    user_id: "e2e-ui-user",
    workflow_id: "public_speaking_rehearsal",
    goal: "UI end-to-end rehearsal check",
    consent: {
      local_processing: true,
      non_clinical_acknowledgement: true,
      stop_control_acknowledgement: true,
      optional_sensors: true,
    },
    seed: 20261125,
  }),
}).then((response) => {
  assert.equal(response.status, 200, `create session returned ${response.status}`);
  return response.json();
});

const sessionProbe = await fetch(`${API}/sessions/${created.session.session_id}`);
assert.equal(sessionProbe.status, 200, `session probe returned ${sessionProbe.status}`);
assert.equal(sessionProbe.headers.get("cache-control"), "no-store", "session response missing cache-control");

const browserName = process.env.IMAGINA_BROWSER ?? "chromium";
const browserType = { chromium, firefox, webkit }[browserName];
if (!browserType) throw new Error(`unknown browser: ${browserName}`);
const browser = await browserType.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 1200 } });
const errors = [];
let lastRscRequest = "";
const failedRscRequests = new Map();
page.on("requestfailed", (request) => {
  if (request.url().includes("_rsc=")) {
    failedRscRequests.set(request.url(), request.failure()?.errorText ?? "unknown");
  }
});
page.on("request", (request) => {
  if (request.url().includes("_rsc=")) lastRscRequest = request.url();
});
page.on("console", (message) => {
  if (message.type() !== "error") return;
  const location = message.location();
  errors.push(
    `${message.text()} @ ${location.url || "unknown"}:${location.lineNumber ?? 0}:${location.columnNumber ?? 0} page=${page.url()} lastRsc=${lastRscRequest}`,
  );
});
page.on("pageerror", (error) => errors.push(String(error)));

await page.goto(`${BASE}/platform`, { waitUntil: "networkidle" });
await page.getByText("Recommended next practice").waitFor();
await page.getByRole("link", { name: "Open Imagination Lab" }).waitFor();
assert.match(await page.locator("body").innerText(), /Seven deterministic exercise families/);
const labHref = await page.getByRole("link", { name: "Open Imagination Lab" }).getAttribute("href");
assert.match(labHref ?? "", /\/platform\/lab\?dimension=/);
await page.getByRole("link", { name: "Open Imagination Lab" }).click();
await page.waitForURL(/\/platform\/lab\?dimension=/);
await page.locator('button[aria-pressed="true"]').first().waitFor();

await page.goto(`${BASE}/platform/research`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: /Adaptive Perception-to-Imagination/ }).waitFor();
await page.getByText("Enroll a local pseudonym").waitFor();
assert.match(await page.locator("body").innerText(), /held out/i);

const manifestBefore = await (await fetch(`${API}/apit/export/manifest`)).json();
const apitParticipant = `e2e-${Date.now()}`;
await page.getByPlaceholder("e.g. pilot-001").fill(apitParticipant);
await page.getByLabel("Expected improvement before assignment").selectOption("6");
const consents = page.locator('input[type="checkbox"]');
for (let index = 0; index < 3; index += 1) await consents.nth(index).check();
await page.getByRole("button", { name: /Enroll and reveal condition/ }).click();
await page.getByText("Assigned condition").waitFor();
await page.getByText(/expectancy 6\/7/).waitFor();
assert.match(await page.locator("body").innerText(), /not offered/i);
assert.match(await page.locator("body").innerText(), /interactive_perception/);
const lockPlan = page.getByRole("button", { name: "Lock analysis plan" });
if (await lockPlan.count()) {
  await lockPlan.click();
  await page.getByText("Locked before data").waitFor();
} else {
  await page.getByText("Locked before data").waitFor();
}
assert.match(await page.locator("body").innerText(), /12 complete per arm/);
assert.match(await page.locator("body").innerText(), /3, 6, 9 complete per arm/);
await page.getByLabel("Stage").selectOption("retention");
await page.getByRole("button", { name: /^Start trial$/ }).click();
await page.getByText(/complete independent reconstruction/).waitFor();
errors.length = 0;
await page.getByLabel("Stage").selectOption("baseline");
await page.getByRole("button", { name: /^Start trial$/ }).click();
await page.getByRole("button", { name: /Hide scene and reconstruct/ }).click();
await page.getByLabel("Reconstructed objects").fill("lantern: brass");
await page.getByRole("button", { name: /^Submit trial$/ }).click();
await page.getByText(/Trial score:/).waitFor();
await page.getByLabel("Stage").selectOption("transfer");
await page.getByLabel("Platform session (optional)").fill(created.session.session_id);
await page.getByRole("button", { name: /^Start trial$/ }).click();
await page.getByText(`Linked session ${created.session.session_id}`).waitFor();

for (let index = 0; index < 3; index += 1) {
  const sequence = await page.getByTestId("apit-sequence").innerText();
  await page.getByRole("button", { name: /Hide sequence and reconstruct/ }).click();
  await page.getByLabel("Symbol sequence").fill(sequence);
  await page.getByRole("button", { name: /^Submit trial$/ }).click();
  await page.getByText(/Trial score:/).waitFor();
  if (index < 2) {
    await page.getByRole("button", { name: /Next trial/ }).click();
    await page.getByTestId("apit-sequence").waitFor();
  } else {
    await page.getByRole("button", { name: /Record stage result/ }).click();
    await page.getByText(/recorded at/).waitFor();
  }
}

const [trialCsvDownload] = await Promise.all([
  page.waitForEvent("download"),
  page.getByRole("button", { name: "Download trial-level CSV" }).click(),
]);
assert.equal(trialCsvDownload.suggestedFilename(), "imagina-apit-trials.csv");
const trialCsv = await readFile(await trialCsvDownload.path(), "utf8");
const trialCsvLines = trialCsv.trim().split(/\r?\n/);
assert.match(trialCsvLines[0], /^experiment_id,participant_id,/);
assert.ok(trialCsvLines[0].split(",").includes("response_json"));
assert.ok(!trialCsvLines[0].split(",").includes("answer"));
const participantRows = trialCsvLines
  .slice(1)
  .filter((line) => line.split(",")[1] === apitParticipant);
assert.equal(participantRows.length, 4);

await page.getByRole("button", { name: "Check analysis readiness" }).click();
await page.getByText(/enrolled \d+/).waitFor();
assert.match(await page.locator("body").innerText(), /Pre-analysis plan locked/);
assert.match(await page.locator("body").innerText(), /0 of 12 complete per primary arm/);
const [manifestDownload] = await Promise.all([
  page.waitForEvent("download"),
  page.getByRole("button", { name: "Download integrity manifest" }).click(),
]);
assert.equal(manifestDownload.suggestedFilename(), "imagina-apit-manifest.json");
const manifestPath = await manifestDownload.path();
const manifest = JSON.parse(await readFile(manifestPath, "utf8"));
assert.equal(manifest.schema_version, "imagina-apit-manifest-v1");
assert.match(manifest.export_digest, /^[a-f0-9]{64}$/);
assert.match(manifest.protocol_digest, /^[a-f0-9]{64}$/);
assert.equal(manifest.counts.trials, manifestBefore.counts.trials + 4);
assert.equal(manifest.counts.linked_sessions, manifestBefore.counts.linked_sessions + 1);
const createSigningKey = page.getByRole("button", { name: "Create local signing key" });
if (await createSigningKey.count()) {
  await createSigningKey.click();
  await page.getByText(/Created local signing key/).waitFor();
} else {
  await page.getByRole("button", { name: "Download signed manifest" }).waitFor();
}
const [signedDownload] = await Promise.all([
  page.waitForEvent("download"),
  page.getByRole("button", { name: "Download signed manifest" }).click(),
]);
assert.equal(signedDownload.suggestedFilename(), "imagina-apit-manifest-signed.json");
const signedPath = await signedDownload.path();
const signedManifest = JSON.parse(await readFile(signedPath, "utf8"));
assert.equal(signedManifest.signature.algorithm, "Ed25519");
assert.match(signedManifest.signature.signature, /^[A-Za-z0-9+/=]+$/);
await page.getByText(/Signed with key/).waitFor({ timeout: 8000 });
assert.match(await page.locator("body").innerText(), /Signed with key/);
assert.match(await page.locator("body").innerText(), /baseline \d+ · transfer \d+/);
await page.getByRole("button", { name: "Run simulated recovery" }).click();
await page.getByText("Simulated pipeline recovery").waitFor();
assert.match(await page.locator("body").innerText(), /Synthetic only/);
assert.match(await page.locator("body").innerText(), /Pipeline sanity check only/);
assert.match(await page.locator("body").innerText(), /Intervals containing zero/);
assert.doesNotMatch(await page.locator("body").innerText(), /NaN/);
const balance = page.getByRole("table", {
  name: /Descriptive baseline and expectancy balance/,
});
await balance.waitFor();
assert.match(await balance.innerText(), /Adaptive external presentation/);
assert.match(await balance.innerText(), /Expectancy 1–7/);
assert.match(await page.locator("body").innerText(), /expectancy \d+ recorded · \d+ missing/);

await page.getByLabel("Repeat pseudonym to withdraw").fill(apitParticipant);
await page.getByRole("button", { name: "Withdraw and delete APIT records" }).click();
await page.getByText(/^Withdrawn\./).waitFor();

await page.getByLabel("N-of-1 sessions per arm").fill("3");
await page.getByLabel("N-of-1 retention days").fill("7");
await page.getByRole("button", { name: "Register design" }).click();
await page.getByText(/^Registered n1_/).waitFor();
await page.getByText(/3 per arm · 6 sessions/).waitFor();
assert.match(await page.locator("body").innerText(), /design record · descriptive only/i);
await page.getByRole("button", { name: "Withdraw design" }).first().click();
await page.getByText("No designs registered for this local pseudonym.").waitFor();

await page.goto(`${BASE}/platform/preparation`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: /Prepare attention/ }).waitFor();
assert.match(await page.locator("body").innerText(), /Gated until review/);
assert.match(await page.locator("body").innerText(), /non-clinical/i);
await page.getByRole("button", { name: "Compose protocol" }).click();
await page.getByLabel("Title", { exact: true }).fill("E2E authored settle");
await page
  .getByLabel("Purpose", { exact: true })
  .fill("A short non-clinical attention orientation for local verification.");
await page.getByLabel("Step 1 title").fill("Settle");
await page
  .locator("#author-form textarea")
  .last()
  .fill("Sit comfortably and notice three points of contact with the chair before continuing.");
await page
  .getByLabel(
    "I understand this is non-clinical preparation, not hypnosis or treatment, and I will not use it to make clinical claims.",
  )
  .check();
await page.getByRole("button", { name: "Store authored protocol" }).click();
await page.getByRole("status").waitFor();
await page.getByText("E2E authored settle").first().waitFor();
assert.match(await page.locator("body").innerText(), /E2E authored settle/);
assert.match(await page.locator("body").innerText(), /authored/);
const prepUser = `e2e-prep-${Date.now()}`;
await page.getByPlaceholder("e.g. local-001").fill(prepUser);
await page.getByLabel("Comfort before starting (0–10)").fill("7");
const prepConsents = page.locator('input[type="checkbox"]');
for (let index = 0; index < 3; index += 1) await prepConsents.nth(index).check();
await page.getByRole("button", { name: /Begin guided session/ }).click();
await page.getByRole("heading", { name: /Guided preparation:/ }).waitFor();
await page.getByText(/Step 1 ·/).waitFor();
await page.getByRole("button", { name: "Mark step complete" }).click();
await page.getByText(/Step 1 ·/).waitFor({ state: "detached" });
await page.goto(`${BASE}/platform/preparation`, { waitUntil: "networkidle" });
await page.getByPlaceholder("e.g. local-001").fill(prepUser);
await page.getByRole("button", { name: "Load history" }).click();
await page.getByRole("heading", { name: "Session history" }).waitFor();
await page.getByText(/1\/1 steps completed/).waitFor();
assert.match(await page.locator("body").innerText(), /Comfort: 7/);
assert.match(await page.locator("body").innerText(), /E2E authored settle/);
assert.match(await page.locator("body").innerText(), /not validated outcomes/i);

await page.goto(`${BASE}/platform/simulator`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: /Rehearse the conversation/ }).waitFor();
const author = `e2e-author-${Date.now()}`;
await page.getByPlaceholder("e.g. local-001").fill(author);
await page.getByRole("textbox", { name: "Title", exact: true }).fill("E2E difficult conversation");
await page.getByRole("textbox", { name: "Summary", exact: true }).fill("Two-stage authored rehearsal.");
await page.getByLabel("Scene partner name (optional)").fill("Dana");
await page.getByLabel("Stage 1 title").fill("Set the frame");
await page.getByLabel("Stage 1 objective").fill("State the shared goal.");
await page.getByLabel("Stage 1 prompt").fill("Open with the shared goal.");
await page.getByRole("button", { name: "Add stage" }).click();
await page.getByLabel("Stage 2 title").fill("Name the observation");
await page.getByLabel("Stage 2 objective").fill("Describe one behaviour.");
await page.getByLabel("Stage 2 prompt").fill("Be specific and brief.");
await page.getByLabel("Stage 2 decision prompt").fill("Dana asks whether the date is firm.");
await page.getByLabel("Stage 2 option 1").fill("yes");
await page.getByLabel("Stage 2 option 2").fill("no");
await page.getByLabel("Stage 2 reply after option 1").fill("Then send the revised plan today.");
await page.getByLabel("Stage 2 reply after option 2").fill("What would make it firm?");
await page.getByRole("button", { name: /Save scenario locally/ }).click();
await page.getByText(/Scenario saved locally/).waitFor();
const authored = await fetch(
  `${API}/scenarios?user_id=${encodeURIComponent(author)}`,
).then((response) => response.json());
const authoredScenario = authored.custom.find(
  (scenario) => scenario.title === "E2E difficult conversation",
);
assert.ok(authoredScenario, "authored scenario is persisted");
assert.ok(
  authoredScenario.characters.some(
    (character) => character.name === "Dana" && character.role === "scene_partner",
  ),
  "authored scene partner is persisted",
);
assert.equal(
  authoredScenario.stages[1].decision_points[0].reactions.yes.line,
  "Then send the revised plan today.",
);
const simConsents = page.locator('input[type="checkbox"]');
for (let index = 0; index < 3; index += 1) await simConsents.nth(index).check();
await page.getByRole("button", { name: "Start simulation" }).click();
await page.getByRole("heading", { name: /Rehearse: E2E difficult conversation/ }).waitFor();
assert.match(await page.locator("body").innerText(), /E2E difficult conversation/);

await page.goto(`${BASE}/platform/simulator`, { waitUntil: "networkidle" });
await page.getByPlaceholder("e.g. local-001").fill(author);
await page.getByRole("button", { name: "Load my saved scenarios" }).click();
await page.getByRole("button", { name: "Delete E2E difficult conversation" }).waitFor();
page.once("dialog", (dialog) => void dialog.accept());
await page.getByRole("button", { name: "Delete E2E difficult conversation" }).click();
await page.getByText(/Authored scenario deleted/).waitFor();
assert.equal(await page.getByRole("button", { name: "Delete E2E difficult conversation" }).count(), 0);

await page.goto(`${BASE}/platform/settings`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: /Data & privacy/ }).waitFor();
await page.getByText("Local records").waitFor();
assert.match(await page.locator("body").innerText(), /NETWORK SYNC[\s\S]*off/);

const bundlePromise = page.waitForEvent("download");
await page.getByRole("button", { name: /Export all local data/ }).click();
const bundle = await bundlePromise;
assert.match(bundle.suggestedFilename(), /^imagina-local-export-.*\.json$/);
await page.getByText(/SHA-256 [0-9a-f]{64}/).waitFor();
await page.getByRole("button", { name: "Check local integrity" }).click();
await page.getByText("No structural issues detected.").waitFor();
assert.match(await page.locator("body").innerText(), /never repairs or deletes/i);

await page.getByLabel("Pseudonym for trial export").fill("e2e-ui-user");
const csvPromise = page.waitForEvent("download");
await page.getByRole("button", { name: "Download trials CSV" }).click();
const csvDownload = await csvPromise;
assert.match(csvDownload.suggestedFilename(), /^imagina-trials-.*\.csv$/);
const csvText = await readFile(await csvDownload.path(), "utf8");
const csvRows = csvText.trim().split(/\r?\n/);
assert.match(csvRows[0], /^user_id,session_id,workflow_id,goal,/);
assert.ok(csvRows.length > 1, "trial CSV has no data rows");
assert.ok(csvRows.slice(1).every((row) => row.startsWith("e2e-ui-user,")));
await page.getByText(/trial rows? exported\./).waitFor();

const exportPassphrase = "e2e portable export passphrase";
await page.getByLabel(/^Passphrase \(12\+ characters\)/).fill(exportPassphrase);
await page.getByLabel("Confirm passphrase").fill(exportPassphrase);
const encryptedPromise = page.waitForEvent("download");
await page.getByRole("button", { name: "Download encrypted export" }).click();
const encryptedDownload = await encryptedPromise;
assert.match(encryptedDownload.suggestedFilename(), /\.imagina-enc\.json$/);
const encryptedPath = await encryptedDownload.path();
const encryptedEnvelope = JSON.parse(await readFile(encryptedPath, "utf8"));
assert.equal(encryptedEnvelope.schema_version, "imagina-encrypted-export-v1");
assert.equal(encryptedEnvelope.algorithm, "AES-256-GCM");
assert.equal(encryptedEnvelope.kdf, "PBKDF2-HMAC-SHA256");
assert.equal(encryptedEnvelope.iterations, 600000);
assert.ok(!JSON.stringify(encryptedEnvelope).includes("e2e-ui-user"));
await mkdir("../.pytest_tmp2", { recursive: true });
await encryptedDownload.saveAs("../.pytest_tmp2/e2e-encrypted-export.json");
await page.getByText(/Encrypted export downloaded/).waitFor();
assert.equal(await page.getByLabel(/^Passphrase \(12\+ characters\)/).inputValue(), "");
await page.getByText("Local records").waitFor();

const reduceMotion = page.getByLabel("Reduce interface motion");
const largeText = page.getByLabel("Larger interface text");
await reduceMotion.check();
await largeText.check();
await page.waitForFunction(
  () => document.documentElement.dataset.motion === "reduced",
);
await page.waitForFunction(() => document.documentElement.dataset.text === "large");
const enlarged = await page.evaluate(
  () => getComputedStyle(document.documentElement).fontSize,
);
assert.equal(enlarged, "18px");
assert.ok(
  (await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )) <= 1,
  "settings page overflows horizontally at large text",
);
await page.goto(`${BASE}/platform`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: /Train your mind/ }).waitFor();
assert.ok(
  (await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )) <= 1,
  "home page overflows horizontally at large text",
);
await page.goto(`${BASE}/platform/settings`, { waitUntil: "networkidle" });
await page.waitForFunction(() => document.documentElement.dataset.text === "large");
assert.equal(await page.getByLabel("Larger interface text").isChecked(), true);
await page.getByLabel("Reduce interface motion").uncheck();
await page.getByLabel("Larger interface text").uncheck();
await page.waitForFunction(() => document.documentElement.dataset.motion === "auto");
await page.waitForFunction(() => document.documentElement.dataset.text === "normal");

await page.getByLabel("Pseudonym to erase").fill(author);
await page.getByLabel("Pseudonym erase confirmation phrase").fill("ERASE USER");
await page.getByRole("button", { name: "Erase this pseudonym" }).click();
await page.getByText(new RegExp(`Erased ${author}`)).waitFor();

await page.goto(`${BASE}/platform/session/${created.session.session_id}`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: "UI end-to-end rehearsal check" }).waitFor();

const hideScene = page.getByRole("button", { name: /Hide scene and reconstruct/ });
if (await hideScene.count()) await hideScene.click();
await page.locator("#reconstruction").fill("lantern: brass\nwindow: tall");
await clickButton(page, /Submit trial/);
await page.getByText(/Score \d+%/).waitFor();
await page.getByRole("button", { name: /^Continue/ }).first().click();
await page.waitForTimeout(1200);
await page.getByRole("button", { name: /Mark step complete/ }).first().waitFor();
const narrationVoice = page.getByLabel("Narration voice");
if ((await narrationVoice.count()) > 0) {
  await narrationVoice.selectOption("");
  await page.getByLabel("Narration speed").focus();
  await page.getByLabel("Narration speed").press("ArrowRight");
} else {
  await page.getByText(/Audio narration is unavailable in this browser/).waitFor();
}
await page.getByRole("button", { name: "Start pacer" }).first().click();
await page.getByText("Breathe in").first().waitFor();
await page.waitForTimeout(1100);
await page.getByRole("button", { name: "Pause pacer" }).first().click();
await page.getByRole("button", { name: "Reset pacer" }).first().click();
await page.getByText("Pacer stopped").first().waitFor();

for (let index = 0; index < 6; index += 1) {
  const step = page.getByRole("button", { name: /Mark step complete/ });
  if ((await step.count()) === 0 || !(await step.first().isVisible())) break;
  const saved = page.waitForResponse(
    (response) =>
      response.url().includes("/preparation/steps") &&
      response.request().method() === "POST" &&
      response.ok(),
    { timeout: 15000 },
  );
  await step.first().click();
  await saved;
  await page.waitForTimeout(400);
}
await page.reload({ waitUntil: "networkidle" });
await page.getByRole("button", { name: /Continue to experience/i }).first().waitFor();
await clickButton(page, /Continue to experience/i);
await page.getByRole("button", { name: /Complete stage/ }).first().waitFor();
await page.getByText("Cast · scripted reactions").waitFor();
assert.match(await page.locator("body").innerText(), /introduces you and keeps time/);
assert.match(await page.locator("body").innerText(), /Test one concrete example/);
await page.getByRole("button", { name: "Start timer" }).first().click();
await page.waitForTimeout(1200);
await page.getByText(/0:0[1-9] elapsed/).first().waitFor();

for (let index = 0; index < 8; index += 1) {
  const complete = page.getByRole("button", { name: /Complete stage/ });
  if ((await complete.count()) === 0) break;
  const options = page.locator("fieldset button");
  if ((await options.count()) > 0) await options.first().click();
  await complete.first().click();
  await page.waitForTimeout(450);
}
await page.waitForTimeout(600);
await page.getByText("Dialogue history").waitFor();
assert.match(await page.locator("body").innerText(), /Good\. Pause, breathe/);
assert.match(await page.locator("body").innerText(), /That helps\. Can you connect it/);
assert.match(await page.locator("body").innerText(), /Other path not taken/);
await clickButton(page, /Continue to practice/i);
await page.getByRole("button", { name: /Submit trial/ }).first().waitFor();

for (let index = 0; index < 2; index += 1) {
  await answerCurrentTrial(page);
  await clickButton(page, /Submit trial/);
  await page.getByText(/Score \d+%/).waitFor();
  await page.waitForTimeout(500);
}
await page.getByRole("button", { name: /^Continue/ }).first().click();

await page.locator("#reflection-note").waitFor();
await page.locator("#reflection-note").fill("E2E reflection note");
await clickButton(page, /Save reflection and continue/);
await page.waitForTimeout(1200);

const followup = page.getByRole("button", { name: /Complete follow-up/ });
await followup.first().waitFor({ timeout: 8000 }).catch(() => undefined);
if ((await followup.count()) > 0) {
  await page.getByRole("button", { name: "Load retention scene" }).click();
  await page.getByRole("button", { name: "Hide scene and reconstruct" }).waitFor();
  await page.locator("#retention-reconstruction").waitFor({ state: "detached" });
  await page.getByRole("button", { name: "Hide scene and reconstruct" }).click();
  await page.locator("#retention-reconstruction").waitFor();
  await page.locator("#retention-reconstruction").fill("lantern: brass\nwindow: tall");
  await page.getByRole("button", { name: "Submit retention reconstruction" }).click();
  await page.getByText(/Objective reconstruction score: \d+%/).waitFor();
  const parallel = page.getByRole("button", { name: /Add an optional parallel form/ });
  if ((await parallel.count()) > 0) {
    await parallel.click();
    await page.getByRole("button", { name: "Hide second scene and reconstruct" }).waitFor();
    await page.locator("#retention-two-reconstruction").waitFor({ state: "detached" });
    await page.getByRole("button", { name: "Hide second scene and reconstruct" }).click();
    await page.locator("#retention-two-reconstruction").waitFor();
    await page.locator("#retention-two-reconstruction").fill("lantern: brass\nwindow: tall");
    await page.getByRole("button", { name: "Submit parallel reconstruction" }).click();
    await page.getByText(/Parallel form score: \d+%/).waitFor();
    await page.getByText(/absolute difference/).waitFor();
  }
  await followup.first().click();
  await page.waitForTimeout(800);
}
await page.getByText(/session complete/i).waitFor({ timeout: 20000 });

const body = await page.locator("body").innerText();
assert.match(body, /Personal progress/);
assert.match(body, /L1_BEHAVIORAL_ASSISTED/);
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
if (errors.length) {
  await mkdir("../.pytest_tmp2", { recursive: true });
  await writeFile(
    "../.pytest_tmp2/e2e-console-errors.json",
    JSON.stringify(
      {
        page: page.url(),
        lastRscRequest,
        errors,
        failedRscRequests: Object.fromEntries(failedRscRequests),
        prefetchNoise: prefetchNoise.length,
        fatalErrors: fatalErrors.length,
      },
      null,
      2,
    ),
  );
}
if (prefetchNoise.length) {
  console.error(
    `KNOWN WEBKIT PREFETCH NOISE: ${prefetchNoise.length} canceled RSC prefetch(es), ${failedRscRequests.size} failed _rsc request(s)`,
  );
}
if (fatalErrors.length) console.error("CONSOLE ERRORS: " + fatalErrors.join(" | "));
assert.equal(fatalErrors.length, 0, `console errors: ${fatalErrors.join(" | ")}`);

await page.screenshot({
  path: fileURLToPath(new URL("../../docs/platform/assets/platform-complete.png", import.meta.url)),
  fullPage: true,
});

await page.getByRole("button", { name: /^Audit trail$/ }).click();
await page.getByRole("heading", { name: /Every recorded event/ }).waitFor();
assert.match(await page.locator("body").innerText(), /sequence intact/);

await page.goto(`${BASE}/platform/lab`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: /Train one dimension/ }).waitFor();
await page.getByRole("button", { name: /Mental rotation/ }).click();
await page.getByPlaceholder("e.g. local-001").fill(`e2e-lab-${Date.now()}`);
const labConsents = page.locator('input[type="checkbox"]');
for (let index = 0; index < 3; index += 1) await labConsents.nth(index).check();
await page.getByRole("button", { name: "Begin baseline" }).click();
await page.getByRole("heading", { name: /Build steadier control/ }).waitFor();
await page.waitForTimeout(800);

await page.goto(`${BASE}/platform/worlds`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: /Persistent worlds/ }).waitFor();
assert.match(await page.locator("body").innerText(), /procedural/i);
await page.getByLabel("Template").selectOption("gallery");
await page.getByRole("button", { name: "Generate from seed" }).click();
await page.getByText("Gallery").first().waitFor();
await page.getByRole("button", { name: "Walk preview" }).click();
await page.locator("canvas").first().waitFor();
assert.match(await page.locator("body").innerText(), /W\/A\/S\/D/);
await page.keyboard.press("w");
await page.waitForTimeout(400);
const pose = page.getByText(/^Position /);
const beforePose = await pose.innerText();
await page.getByRole("button", { name: "Move forward" }).hover();
await page.mouse.down();
await page.waitForTimeout(600);
await page.mouse.up();
const afterPose = await pose.innerText();
assert.notEqual(afterPose, beforePose);
await page.getByRole("button", { name: "Look right" }).hover();
await page.mouse.down();
await page.waitForTimeout(200);
await page.mouse.up();
await page.evaluate(() => {
  window.dispatchEvent(new CustomEvent("imagina:teleport", { detail: { x: 8, z: 8 } }));
});
await page.waitForTimeout(350);
await page.evaluate(() => {
  window.dispatchEvent(
    new CustomEvent("imagina:near", {
      detail: { key: "e2e-podium", label: "lectern", kind: "podium", x: 0, z: 0 },
    }),
  );
});
await page.getByText(/Nearby:/).waitFor();
await page.getByRole("button", { name: "Examine" }).click();
await page.getByText(/sightline to the back row/).waitFor();
await page.evaluate(() => {
  window.dispatchEvent(
    new CustomEvent("imagina:near", {
      detail: {
        key: "e2e-authored-cue",
        label: "authored bench",
        kind: "bench",
        prompt: "E2E authored cue: check the back row.",
        x: 0,
        z: 0,
      },
    }),
  );
});
await page.getByText(/Nearby:/).waitFor();
await page.getByRole("button", { name: "Examine" }).click();
await page.getByText("E2E authored cue: check the back row.").waitFor();
await page.getByRole("button", { name: "Sound on" }).click();
await page.getByText(/positioned emitter|could not start in this browser|does not expose Web Audio/).waitFor();
await page.getByRole("button", { name: "Sound off" }).click();
await page.waitForTimeout(400);
await page.getByRole("button", { name: "Save location" }).click();
await page.getByRole("button", { name: "Go to Location 1" }).waitFor();
await page.keyboard.press("w");
await page.waitForTimeout(500);
await page.getByRole("button", { name: "Go to Location 1" }).click();
await page.getByRole("button", { name: "Delete Location 1" }).click();
await page.getByRole("button", { name: "Delete Location 1" }).waitFor({ state: "detached" });
await page.getByRole("button", { name: "Plan view" }).click();
await page.getByPlaceholder("local pseudonym").fill("e2e-ui-user");
await page.getByRole("button", { name: "Load", exact: true }).click();
await page.getByRole("link", { name: "Open session" }).first().waitFor();

await page.getByLabel("Save this preview").fill("E2E saved gallery");
await page.getByLabel("Authored prop label").fill("E2E authored bench");
await page.getByLabel("Authored prop X").fill("1.4");
await page.getByLabel("Authored prop Z").fill("-1.2");
await page.getByLabel("Authored prop rotation").fill("30");
await page.getByLabel("Authored prop scale").fill("1.25");
await page.getByLabel("Authored prop prompt").fill("E2E cue: rest both hands.");
await page.getByRole("button", { name: "Add prop" }).click();
await page.getByText(/E2E authored bench · bench/).waitFor();
await page.getByRole("button", { name: "Save", exact: true }).click();
await page.getByRole("heading", { name: "E2E saved gallery" }).waitFor();
const savedWorldsResponse = await fetch(`${API}/worlds/saved?user_id=e2e-ui-user`);
assert.equal(savedWorldsResponse.status, 200);
const savedWorldsBody = await savedWorldsResponse.json();
const authoredWorld = savedWorldsBody.worlds.find((item) => item.name === "E2E saved gallery");
const authoredObjects = authoredWorld.world.objects.filter((object) => object.authored);
assert.equal(authoredObjects.length, 1);
assert.equal(authoredObjects[0].label, "E2E authored bench");
assert.deepEqual(authoredObjects[0].position, [1.4, 0, -1.2]);
assert.equal(authoredObjects[0].rotation_deg, 30);
assert.equal(authoredObjects[0].scale, 1.25);
assert.equal(authoredObjects[0].interaction, "E2E cue: rest both hands.");
await page.getByRole("button", { name: "Rename" }).click();
await page.getByLabel("New world name").fill("E2E renamed gallery");
await page.getByRole("button", { name: "Save name" }).click();
await page.getByRole("heading", { name: "E2E renamed gallery" }).waitFor();
await page.getByRole("button", { name: "Edit atmosphere" }).click();
await page.getByLabel("Edit time").selectOption("night");
await page.getByLabel("Edit weather").selectOption("fog");
await page.getByRole("button", { name: "Save atmosphere" }).click();
await page.getByText(/night · fog/).waitFor();
await page.getByRole("button", { name: "Edit props" }).click();
await page.getByLabel("Edit prop 1 label").fill("E2E edited bench");
await page.getByLabel("Edit prop 1 X").fill("0.6");
await page.getByLabel("Edit prop 1 rotation").fill("90");
await page.getByLabel("Edit prop 1 scale").fill("1.5");
await page.getByLabel("Edit prop 1 prompt").fill("E2E edited cue: check the back row.");
await page.getByLabel("World library").getByRole("button", { name: "Add prop" }).click();
await page.getByLabel("Edit prop 2 kind").selectOption("planter");
await page.getByLabel("Edit prop 2 label").fill("E2E planter");
await page.getByLabel("Edit prop 2 Z").fill("2.2");
await page.getByRole("button", { name: "Save props" }).click();
await page.getByLabel("Edit prop 1 label").waitFor({ state: "detached" });
const propsResponse = await fetch(`${API}/worlds/saved?user_id=e2e-ui-user`);
assert.equal(propsResponse.status, 200);
const propsBody = await propsResponse.json();
const propsWorld = propsBody.worlds.find((item) => item.name === "E2E renamed gallery");
const propsObjects = propsWorld.world.objects.filter((object) => object.authored);
assert.deepEqual(
  propsObjects.map((object) => object.label),
  ["E2E edited bench", "E2E planter"],
);
assert.deepEqual(propsObjects[0].position, [0.6, 0, -1.2]);
assert.equal(propsObjects[0].rotation_deg, 90);
assert.equal(propsObjects[0].scale, 1.5);
assert.equal(propsObjects[0].interaction, "E2E edited cue: check the back row.");
assert.deepEqual(propsObjects[1].position, [0, 0, 2.2]);
assert.equal(propsWorld.world.time_of_day, "night");
assert.equal(propsWorld.world.weather, "fog");
await page.getByLabel("World library").getByRole("button", { name: "History" }).first().click();
await page.getByText(/r4 · edited/).waitFor();
await page.getByRole("button", { name: "Restore r1" }).click();
await page.getByText(/Restored revision 1 as a new revision/).waitFor();
await page.getByText(/r5 · restored:1/).waitFor();
const restoredResponse = await fetch(`${API}/worlds/saved?user_id=e2e-ui-user`);
const restoredBody = await restoredResponse.json();
const restoredWorld = restoredBody.worlds.find((item) => item.name === "E2E renamed gallery");
assert.equal(
  restoredWorld.world.objects.filter((object) => object.authored).map((object) => object.label)[0],
  "E2E authored bench",
);
await page.getByRole("button", { name: "Restore r4" }).click();
await page.getByText(/Restored revision 4 as a new revision/).waitFor();
await page.getByText(/r6 · restored:4/).waitFor();
await page.getByRole("button", { name: "Compare r5→r6" }).click();
await page.getByText(/Changes recorded|No structural differences/).waitFor({ timeout: 8000 });
const revisionResponse = await fetch(
  `${API}/worlds/saved/${propsWorld.world_id}/revisions?user_id=e2e-ui-user`,
);
assert.equal(revisionResponse.status, 200);
const revisionBody = await revisionResponse.json();
assert.equal(revisionBody.revisions.length, 6);
assert.equal(revisionBody.revisions[0].source, "restored:4");
await page.getByRole("link", { name: "Rehearse" }).click();
await page.getByText("Rehearsing in").waitFor();
assert.match(await page.locator("body").innerText(), /E2E renamed gallery/);
await page.goto(`${BASE}/platform/worlds`, { waitUntil: "networkidle" });
await page.getByPlaceholder("local pseudonym").fill("e2e-ui-user");
await page.getByRole("button", { name: "Load", exact: true }).click();
await page.getByRole("button", { name: "Variant" }).click();
await page.getByLabel("Variant name").fill("E2E morning variant");
await page.getByLabel("Variant time").selectOption("day");
await page.getByRole("button", { name: "Save variant" }).click();
await page.getByRole("heading", { name: "E2E morning variant" }).waitFor();
assert.match(await page.locator("body").innerText(), /Variant of another saved world/);
await page.getByRole("heading", { name: "E2E renamed gallery" }).waitFor();
await page.getByLabel("Search saved worlds").fill("morning");
await page.getByText("1 of 2").waitFor();
await page.locator("article").filter({ hasText: "E2E morning variant" }).waitFor();
await page.locator("article").filter({ hasText: "E2E renamed gallery" }).waitFor({ state: "detached" });
await page.getByLabel("Search saved worlds").fill("no such world");
await page.getByText("No saved worlds match this search.").waitFor();
await page.getByLabel("Search saved worlds").fill("");
await page.getByLabel("Sort saved worlds").selectOption("name");
await page.getByText("2 of 2").waitFor();

const galleryArticle = page
  .locator("article")
  .filter({ hasText: "E2E renamed gallery" });
const worldDownloadPromise = page.waitForEvent("download");
await galleryArticle.getByRole("button", { name: "Export" }).click();
const worldDownload = await worldDownloadPromise;
assert.match(worldDownload.suggestedFilename(), /^imagina-world-e2e-renamed-gallery.*\.json$/);
const worldPath = await worldDownload.path();
const worldBundle = JSON.parse(await readFile(worldPath, "utf8"));
assert.equal(worldBundle.schema_version, "imagina-world-bundle-v1");
assert.equal(worldBundle.world.seed, 20261125);
assert.equal(worldBundle.world.weather, "fog");
assert.equal(worldBundle.world.authored_props[0].rotation_deg, 90);
assert.equal(worldBundle.world.authored_props[0].scale, 1.5);
assert.equal(
  worldBundle.world.authored_props[0].interaction,
  "E2E edited cue: check the back row.",
);
assert.equal("user_id" in worldBundle.world, false);
assert.equal("world_id" in worldBundle.world, false);
worldBundle.world.name = "E2E imported gallery";
const importPath = `${worldPath}.import.json`;
await writeFile(importPath, JSON.stringify(worldBundle));
await page.getByLabel("Import world file").setInputFiles(importPath);
await page.getByRole("heading", { name: "E2E imported gallery" }).waitFor();
await page.getByText("Imported E2E imported gallery as a new local world.").waitFor();
const importedResponse = await fetch(`${API}/worlds/saved?user_id=e2e-ui-user`);
assert.equal(importedResponse.status, 200);
const importedBody = await importedResponse.json();
const importedWorld = importedBody.worlds.find((item) => item.name === "E2E imported gallery");
const importedObjects = importedWorld.world.objects.filter((object) => object.authored);
assert.equal(importedObjects[0].rotation_deg, 90);
assert.equal(importedObjects[0].scale, 1.5);
assert.equal(importedObjects[0].interaction, "E2E edited cue: check the back row.");
await page.getByText("3 of 3").waitFor();

await page
  .locator("article")
  .filter({ hasText: "E2E morning variant" })
  .getByRole("button", { name: "Delete" })
  .click();
await page.getByRole("heading", { name: "E2E morning variant" }).waitFor({ state: "detached" });
await page
  .locator("article")
  .filter({ hasText: "E2E imported gallery" })
  .getByRole("button", { name: "Delete" })
  .click();
await page.getByRole("heading", { name: "E2E imported gallery" }).waitFor({ state: "detached" });
await page.getByRole("heading", { name: "E2E renamed gallery" }).waitFor();
await page.getByRole("button", { name: "Delete" }).click();
await page.getByText("No saved worlds for this pseudonym.").waitFor();

await page.goto(`${BASE}/platform/progress`, { waitUntil: "networkidle" });
await page.getByLabel("Local pseudonym").fill("e2e-ui-user");
await page.getByRole("button", { name: "Load progress" }).click();
await page.getByRole("heading", { name: "Dimension estimates" }).waitFor();
assert.doesNotMatch(await page.locator("body").innerText(), /exact 95% interval/i);
await page.getByRole("heading", { name: "Practice rhythm" }).waitFor();
await page.getByText(/spacing-v1 · heuristic/).waitFor();
await page.getByText("Suggested next").waitFor();
await page.getByRole("link", { name: "Open Imagination Lab" }).waitFor();
assert.match(await page.locator("body").innerText(), /Rest days are allowed|legitimate choice/);
assert.match(await page.locator("body").innerText(), /Not an optimized, validated/);
assert.match(await page.locator("body").innerText(), /UI end-to-end rehearsal check/);
assert.match(await page.locator("body").innerText(), /95% interval/i);
await page.getByRole("heading", { name: "Completed retention checks" }).waitFor();
assert.match(await page.locator("body").innerText(), /Vividness/i);
assert.match(await page.locator("body").innerText(), /Reconstruction/i);

await page.getByRole("link", { name: "Timeline" }).first().click();
await page.getByRole("heading", { name: "Event replay" }).waitFor();
await page.getByText("Step 1 of", { exact: false }).waitFor();
assert.match(await page.locator("body").innerText(), /Session created/);
await page.getByRole("button", { name: "Next", exact: true }).click();
await page.getByText("Step 2 of", { exact: false }).waitFor();

await page.goto(`${BASE}/platform/session/${created.session.session_id}`, { waitUntil: "networkidle" });
await page.getByRole("button", { name: /^Audit trail$/ }).click();
await page.getByRole("heading", { name: /Every recorded event/ }).waitFor();

const auditResponse = await fetch(`${API}/sessions/${created.session.session_id}/audit`);
assert.equal(auditResponse.status, 200);
const audit = await auditResponse.json();
const timedStages = audit.events.filter((event) => event.type === "experience.stage_completed");
assert.ok(timedStages.length > 0);
assert.ok(timedStages[0].payload.elapsed_seconds >= 1);

await page.goto(`${BASE}/platform/sensors`, { waitUntil: "networkidle" });
const sensorSession = await fetch(`${API}/sessions`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    user_id: "e2e-ui-user",
    workflow_id: "imagination_training",
    goal: "Sensor replay attachment check",
    consent: {
      local_processing: true,
      non_clinical_acknowledgement: true,
      stop_control_acknowledgement: true,
      optional_sensors: true,
    },
    seed: 20261125,
  }),
}).then((response) => {
  assert.equal(response.status, 200, `create sensor session returned ${response.status}`);
  return response.json();
});
await page.getByLabel("Session ID").fill(sensorSession.session.session_id);
await page.getByRole("button", { name: "Load synthetic example" }).click();
await page.getByRole("button", { name: "Import replay windows" }).click();
await page
  .getByText("3 windows recorded")
  .waitFor({ timeout: 5000 })
  .catch(async () => {
    throw new Error(`sensor import failed: ${(await page.locator("body").innerText()).slice(0, 800)}`);
  });
assert.match(await page.locator("body").innerText(), /eye_tracking · oculomotor · simulated/);
await page.getByText(/usable 100%/).waitFor();
assert.match(await page.locator("body").innerText(), /Descriptive only/);
await page.getByRole("button", { name: "Load stored observations" }).click();
await page.getByRole("heading", { name: /Stored observations/ }).waitFor();

await page.goto(`${BASE}/platform/session/${created.session.session_id}`, { waitUntil: "networkidle" });
const downloadPromise = page.waitForEvent("download");
await page.getByRole("button", { name: /Export session JSON/ }).click();
const download = await downloadPromise;
assert.match(download.suggestedFilename(), /^imagina-session-.*\.json$/);

const [phaseDownload] = await Promise.all([
  page.waitForEvent("download"),
  page.getByRole("button", { name: "Export phase summary CSV" }).click(),
]);
assert.equal(
  phaseDownload.suggestedFilename(),
  `imagina-session-${created.session.session_id}-phases.csv`,
);
const phaseCsv = await readFile(await phaseDownload.path(), "utf8");
assert.ok(phaseCsv.startsWith("phase,answered_trials"));
assert.match(phaseCsv, /baseline/);
assert.match(phaseCsv, /Descriptive only/);
await page.getByText(/Phase summary downloaded/).waitFor();

const [signedSessionDownload] = await Promise.all([
  page.waitForEvent("download"),
  page.getByRole("button", { name: "Export signed bundle" }).click(),
]);
assert.equal(
  signedSessionDownload.suggestedFilename(),
  `imagina-session-${created.session.session_id}-signed.json`,
);
const signedSession = JSON.parse(await readFile(await signedSessionDownload.path(), "utf8"));
assert.equal(signedSession.schema_version, "imagina-platform-export-v2");
assert.equal(signedSession.signature.algorithm, "Ed25519");
assert.match(signedSession.signature.key_id, /^[a-f0-9]{16}$/);
await page.getByText("Signed bundle downloaded.").waitFor();
const signedNote = await page.getByRole("status").last().innerText();
assert.match(signedNote, /Key fingerprint/);
assert.match(signedNote, new RegExp(signedSession.signature.key_id));
assert.match(signedNote, /verify_signed_export\.py/);

const snapshotResponse = await fetch(`${API}/sessions/${created.session.session_id}`);
assert.equal(snapshotResponse.status, 200);
const completedSnapshot = await snapshotResponse.json();
const trainingDimensions = [
  ...new Set(
    completedSnapshot.trials
      .filter((trial) => trial.phase === "training" && trial.status === "answered")
      .map((trial) => trial.dimension),
  ),
];
assert.ok(trainingDimensions.length > 0, "flagship session has a training dimension");
await page.evaluate(() =>
  window.localStorage.setItem("imagina.platform.user", "e2e-ui-user"),
);
await page.goto(`${BASE}/platform/research`, { waitUntil: "networkidle" });
await page.getByLabel("N-of-1 primary dimension").selectOption(trainingDimensions[0]);
await page.getByLabel("N-of-1 sessions per arm").fill("3");
await page.getByLabel("N-of-1 retention days").fill("7");
await page.getByRole("button", { name: "Register design" }).click();
await page.getByText(/^Registered n1_/).waitFor();
await page.getByRole("button", { name: "Sessions & analysis" }).first().click();
const eligibleSelect = page.getByLabel(/Eligible session for/).first();
await eligibleSelect.waitFor();
await eligibleSelect.selectOption(created.session.session_id);
await page.getByRole("button", { name: "Attach to next slot" }).first().click();
await page.getByText(/Attached 1 of 6 planned sessions/).waitFor();
await page.getByText(/0 of at least 3 complete pairs attached/).waitFor();
assert.match(await page.locator("body").innerText(), /Descriptive single-person summary only/);
await page.getByRole("button", { name: "Detach latest" }).click();
await page.getByText(/Attached 0 of 6 planned sessions/).waitFor();

await page.goto(`${BASE}/platform/session/${created.session.session_id}`, {
  waitUntil: "networkidle",
});
page.once("dialog", (dialog) => dialog.accept());
await page.getByRole("button", { name: /Delete session/ }).click();
await page.waitForURL(`${BASE}/platform`, { timeout: 15000 });

console.log(
  JSON.stringify({
    status: "passed",
    session_id: created.session.session_id,
    final_phase: "complete",
    console_errors: fatalErrors.length,
    known_prefetch_cancellations: prefetchNoise.length,
  }),
);
await browser.close();
