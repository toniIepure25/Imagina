import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { chromium, firefox, webkit } from "@playwright/test";

const axePath = createRequire(import.meta.url).resolve("axe-core/axe.min.js");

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

const studio = await fetch(`${API.replace("/api/platform", "")}/animus/studio/sessions`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    title: "Accessibility studio",
    intention: "A quiet room with one tall window and a wooden chair",
    seed: 20260909,
  }),
}).then((response) => response.json());

const browserName = process.env.IMAGINA_BROWSER ?? "chromium";
const reportOnly = process.env.IMAGINA_A11Y_REPORT_ONLY === "1";
const strictGradients = process.env.IMAGINA_A11Y_NONSTRICT_GRADIENTS !== "1";
const browserType = { chromium, firefox, webkit }[browserName];
if (!browserType) throw new Error(`unknown browser: ${browserName}`);
const browser = await browserType.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
const errors = [];
const knownPrefetchCancellations = [];
const knownNavigationSocketClosures = [];

const isNavigationSocketClosure = (text) => {
  const normalized = text.replace(/\s+/g, " ");
  const websocket = /ws:\/\/|wss:\/\//.test(normalized);
  return (
    websocket &&
    (normalized.includes("was interrupted while the page was loading") ||
      normalized.includes("can’t establish a connection to the server") ||
      normalized.includes("closed before the connection is established"))
  );
};
const isPrefetchCancellation = (text) => {
  const normalized = text.replace(/\s+/g, " ");
  return (
    normalized.includes("Fetch API cannot load http:") &&
    normalized.includes("_rsc=") &&
    normalized.includes("due to access control checks.")
  );
};
page.on("console", (message) => {
  if (message.type() !== "error") return;
  const text = message.text();
  if (isPrefetchCancellation(text)) {
    knownPrefetchCancellations.push(text);
    return;
  }
  if (isNavigationSocketClosure(text)) {
    knownNavigationSocketClosures.push(text);
    return;
  }
  errors.push(text);
});
page.on("pageerror", (error) => {
  const text = String(error);
  if (isPrefetchCancellation(text)) {
    knownPrefetchCancellations.push(text);
    return;
  }
  if (isNavigationSocketClosure(text)) {
    knownNavigationSocketClosures.push(text);
    return;
  }
  errors.push(text);
});

const audits = [];

async function audit(label, rootSelector = null) {
  await page
    .waitForFunction(() => document.querySelectorAll("main").length === 1, null, { timeout: 15_000 })
    .catch(() => {});
  await page.waitForTimeout(400);
  const result = await page.evaluate(({ rootSelector }) => {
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

    if (!document.documentElement.lang.trim()) issues.push("html element has no lang");

    let previousLevel = 0;
    for (const heading of document.querySelectorAll("h1, h2, h3, h4, h5, h6")) {
      const level = Number(heading.tagName.slice(1));
      if (previousLevel > 0 && level > previousLevel + 1) {
        issues.push(`heading level jumps from h${previousLevel} to h${level}: ${heading.textContent.trim().slice(0, 60)}`);
      }
      previousLevel = level;
    }

    for (const field of document.querySelectorAll("input, select, textarea")) {
      if (field.matches('[type="hidden"]')) continue;
      const hasLabel =
        field.labels?.length > 0 ||
        field.hasAttribute("aria-label") ||
        field.hasAttribute("aria-labelledby") ||
        field.hasAttribute("title");
      if (!hasLabel) {
        const descriptor = [
          field.tagName.toLowerCase(),
          field.id ? `#${field.id}` : "",
          field.getAttribute("name") ? `[name=${field.getAttribute("name")}]` : "",
          field.getAttribute("placeholder") ? `[placeholder="${field.getAttribute("placeholder").slice(0, 40)}"]` : "",
        ].join("");
        issues.push(`field lacks a programmatic label: ${descriptor} ${field.getAttribute("aria-label") ?? ""}`);
      }
    }

    for (const element of document.querySelectorAll("[aria-labelledby], [aria-describedby], [aria-controls]")) {
      for (const attribute of ["aria-labelledby", "aria-describedby", "aria-controls"]) {
        for (const id of (element.getAttribute(attribute) ?? "").split(/\s+/).filter(Boolean)) {
          if (!document.getElementById(id)) {
            issues.push(`${attribute} references missing id ${id}`);
          }
        }
      }
    }

    for (const element of document.querySelectorAll('[role="button"], [role="link"], [role="tab"]')) {
      if (element.tabIndex >= 0) continue;
      if (element.getAttribute("role") === "tab") {
        const tablist = element.closest('[role="tablist"]');
        const hasFocusableTab = tablist
          ? Array.from(tablist.querySelectorAll('[role="tab"]')).some((tab) => tab.tabIndex >= 0)
          : false;
        if (hasFocusableTab) continue;
      }
      issues.push(`custom ${element.getAttribute("role")} is not focusable: ${element.textContent.trim().slice(0, 60)}`);
    }

    const parseColor = (value) => {
      const rgb = value.match(/rgba?\(([^)]+)\)/);
      if (rgb) {
        const parts = rgb[1].split(/[,/]/).map((part) => Number(part.trim()));
        return { r: parts[0], g: parts[1], b: parts[2], a: parts.length > 3 ? parts[3] : 1 };
      }
      const srgb = value.match(/^color\(srgb\s+([^)]+)\)$/i);
      if (srgb) {
        const [channels, alpha = "1"] = srgb[1].split("/");
        const parts = channels.trim().split(/\s+/).map(Number);
        return {
          r: parts[0] * 255,
          g: parts[1] * 255,
          b: parts[2] * 255,
          a: Number(alpha.trim()),
        };
      }
      const oklab = value.match(/^oklab\(([^)]+)\)$/i);
      const oklch = value.match(/^oklch\(([^)]+)\)$/i);
      if (!oklab && !oklch) return null;
      const [channels, alpha = "1"] = (oklab ?? oklch)[1].split("/");
      const parts = channels.trim().split(/\s+/).map((part) => (part === "none" ? 0 : Number(part)));
      let [l, a, b] = parts;
      if (oklch) {
        const hue = (parts[2] * Math.PI) / 180;
        a = parts[1] * Math.cos(hue);
        b = parts[1] * Math.sin(hue);
      }
      const lRoot = l + 0.3963377774 * a + 0.2158037573 * b;
      const mRoot = l - 0.1055613458 * a - 0.0638541728 * b;
      const sRoot = l - 0.0894841775 * a - 1.291485548 * b;
      const lCube = lRoot ** 3;
      const mCube = mRoot ** 3;
      const sCube = sRoot ** 3;
      const linear = [
        4.0767416621 * lCube - 3.3077115913 * mCube + 0.2309699292 * sCube,
        -1.2684380046 * lCube + 2.6097574011 * mCube - 0.3413193965 * sCube,
        -0.0041960863 * lCube - 0.7034186147 * mCube + 1.707614701 * sCube,
      ];
      const encode = (channel) => {
        const clamped = Math.min(1, Math.max(0, channel));
        return 255 * (clamped <= 0.0031308 ? 12.92 * clamped : 1.055 * clamped ** (1 / 2.4) - 0.055);
      };
      return { r: encode(linear[0]), g: encode(linear[1]), b: encode(linear[2]), a: Number(alpha.trim()) };
    };
    const composite = (front, back) => {
      const alpha = front.a + back.a * (1 - front.a);
      return {
        r: (front.r * front.a + back.r * back.a * (1 - front.a)) / alpha,
        g: (front.g * front.a + back.g * back.a * (1 - front.a)) / alpha,
        b: (front.b * front.a + back.b * back.a * (1 - front.a)) / alpha,
        a: alpha,
      };
    };
    const luminance = (color) => {
      const channels = [color.r, color.g, color.b].map((value) => {
        const channel = value / 255;
        return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2];
    };
    const contrast = (first, second) => {
      const a = luminance(first);
      const b = luminance(second);
      return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    };
    const background = (element) => {
      const layers = [];
      for (let node = element; node; node = node.parentElement) {
        const style = getComputedStyle(node);
        if (style.backgroundImage !== "none") return null;
        const color = parseColor(style.backgroundColor);
        if (color && color.a > 0) layers.push(color);
        if (color && color.a >= 1) break;
      }
      return layers.reduceRight((back, front) => composite(front, back), {
        r: 255,
        g: 255,
        b: 255,
        a: 1,
      });
    };
    const contrastIssues = [];
    const contrastWarnings = [];
    let contrastChecked = 0;
    let contrastUnverified = 0;
    const root = rootSelector ? document.querySelector(rootSelector) : document.body;
    for (const element of root.querySelectorAll("*")) {
      if (element.closest('[aria-hidden="true"]')) continue;
      if (element.closest("script, style, noscript")) continue;
      if (element.closest("details:not([open])")) continue;
      if (element.matches(":disabled")) continue;
      const ownTextNodes = Array.from(element.childNodes).filter(
        (node) => node.nodeType === 3 && node.textContent.trim().length > 1,
      );
      if (!ownTextNodes.length) continue;
      const style = getComputedStyle(element);
      if (style.visibility === "hidden" || style.display === "none" || Number(style.opacity) < 0.99) {
        continue;
      }
      if (style.backgroundClip === "text" || style.webkitBackgroundClip === "text") continue;
      const rect = element.getBoundingClientRect();
      if (rect.width < 2 || rect.height < 2) continue;
      const isSvgText =
        element.namespaceURI === "http://www.w3.org/2000/svg" && element.tagName.toLowerCase() === "text";
      const foreground = parseColor(isSvgText ? style.fill : style.color);
      if (!foreground || foreground.a <= 0.01) continue;
      let backdrop = background(element);
      const size = parseFloat(style.fontSize);
      const weight = Number(style.fontWeight) || 400;
      const large = size >= 24 || (size >= 18.66 && weight >= 700);
      const required = large ? 3 : 4.5;
      let lowerBound = false;
      if (!backdrop) {
        backdrop = { r: 0, g: 0, b: 0, a: 1 };
        lowerBound = true;
        contrastUnverified += 1;
      }
      contrastChecked += 1;
      const effective = foreground.a < 1 ? composite(foreground, backdrop) : foreground;
      const measured = contrast(effective, backdrop);
      if (measured < required - 0.01) {
        const issue = {
          text: element.textContent.trim().slice(0, 70),
          ratio: Number(measured.toFixed(2)),
          required,
          ...(lowerBound ? { lowerBound: true } : {}),
        };
        (lowerBound ? contrastWarnings : contrastIssues).push(issue);
      }
    }

    const placeholderIssues = [];
    let placeholderChecked = 0;
    for (const element of document.querySelectorAll("input[placeholder], textarea[placeholder]")) {
      if (element.closest('[aria-hidden="true"]')) continue;
      if (element.closest("details:not([open])")) continue;
      if (element.matches(":disabled")) continue;
      const style = getComputedStyle(element);
      if (style.visibility === "hidden" || style.display === "none") continue;
      const rect = element.getBoundingClientRect();
      if (rect.width < 2 || rect.height < 2) continue;
      const placeholder = getComputedStyle(element, "::placeholder");
      const foreground = parseColor(placeholder.color);
      const backdrop = background(element);
      if (!foreground || !backdrop) continue;
      placeholderChecked += 1;
      const effective = foreground.a < 1 ? composite(foreground, backdrop) : foreground;
      const measured = contrast(effective, backdrop);
      if (measured < 4.5 - 0.01) {
        placeholderIssues.push({
          placeholder: element.getAttribute("placeholder")?.slice(0, 70),
          ratio: Number(measured.toFixed(2)),
          required: 4.5,
        });
      }
    }

    return {
      issues,
      contrastIssues,
      contrastChecked,
      contrastUnverified,
      contrastWarnings,
      placeholderIssues,
      placeholderChecked,
      headings: document.querySelectorAll("h1").length,
      main: document.querySelectorAll("main").length,
    };
  }, { rootSelector });
  await page.addScriptTag({ path: axePath });
  const axeViolations = await page.evaluate(async () => {
    const results = await window.axe.run(document, {
      runOnly: { type: "tag", values: ["wcag2a", "wcag2aa"] },
      rules: { "color-contrast": { enabled: false } },
    });
    return results.violations.map((violation) => ({
      id: violation.id,
      impact: violation.impact,
      help: violation.help,
      nodes: violation.nodes.length,
      targets: violation.nodes.slice(0, 3).map((node) => node.target.join(" ")),
    }));
  });
  result.axeViolations = axeViolations;
  assert.equal(result.main, 1, `${label}: expected one main landmark`);
  assert.equal(result.headings, 1, `${label}: expected one h1`);
  if (reportOnly) {
    if (
      result.issues.length ||
      result.contrastIssues.length ||
      result.contrastWarnings.length ||
      result.placeholderIssues.length
    ) {
      console.log(
        `A11Y_ISSUE ${JSON.stringify({
          label,
          issues: result.issues,
          contrast: result.contrastIssues,
          contrastWarnings: result.contrastWarnings,
          placeholders: result.placeholderIssues,
        })}`,
      );
    }
  } else {
    assert.deepEqual(result.issues, [], `${label}: accessibility issues`);
    assert.deepEqual(result.contrastIssues, [], `${label}: contrast issues`);
    if (strictGradients) {
      assert.deepEqual(result.contrastWarnings, [], `${label}: gradient lower-bound contrast issues`);
    }
    assert.deepEqual(result.placeholderIssues, [], `${label}: placeholder contrast issues`);
    assert.deepEqual(axeViolations, [], `${label}: axe WCAG A/AA violations`);
  }
  audits.push({ label, ...result });
}

await page.goto(`${BASE}/platform`, { waitUntil: "networkidle" });
await audit("home");

for (const [label, route] of [
  ["animus", "/animus"],
  ["animus-about", "/animus/about"],
  ["animus-imagine", "/animus/imagine"],
]) {
  await page.goto(`${BASE}${route}`, { waitUntil: "networkidle" });
  await audit(label);
}

await page.goto(`${BASE}/animus/studio/${studio.session_id}`, { waitUntil: "networkidle" });
await audit("studio");
await page.getByTestId("first-look-reveal").click();
await page.waitForTimeout(500);
await audit("studio-workbench");
await page.getByTestId("inspector-tab-history").click();
await page.waitForTimeout(300);
await audit("studio-history");
await page.getByTestId("inspector-tab-scene").click();
await page.waitForTimeout(300);
await page.getByTestId("workbench-tab-structure").click();
await page.waitForTimeout(400);
await audit("studio-structure");
await page.getByTestId("workbench-tab-trace").click();
await page.waitForTimeout(900);
await audit("studio-trace");
await page.getByRole("button", { name: "Save world", exact: true }).first().click();
await page.getByRole("dialog").waitFor();
await page.waitForTimeout(300);
await audit("studio-save-dialog", "[data-testid=save-world-dialog]");
await page.keyboard.press("Escape");
await page.getByRole("dialog").waitFor({ state: "detached" });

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

await page.keyboard.press("Home");
await page.keyboard.press("Tab");
const focusedText = await page.evaluate(() => document.activeElement?.textContent?.trim() ?? "");
assert.match(focusedText, /Skip to (main )?content/, "first tab stop should be the skip link");
const skipLinkTabStop = true;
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
    contrast_checked: audits.reduce((total, item) => total + item.contrastChecked, 0),
    contrast_lower_bound: audits.reduce((total, item) => total + item.contrastUnverified, 0),
    contrast_warnings: audits.reduce((total, item) => total + item.contrastWarnings.length, 0),
    placeholder_checked: audits.reduce((total, item) => total + item.placeholderChecked, 0),
    axe_violations: audits.reduce((total, item) => total + item.axeViolations.length, 0),
    axe_serious_violations: audits.reduce(
      (total, item) =>
        total + item.axeViolations.filter((violation) => ["serious", "critical"].includes(violation.impact)).length,
      0,
    ),
    skip_link: true,
    skip_link_tab_stop: skipLinkTabStop,
    reduced_motion: motion,
    console_errors: errors.length,
    known_prefetch_cancellations: knownPrefetchCancellations.length,
    known_navigation_socket_closures: knownNavigationSocketClosures.length,
  }),
);
await browser.close();
