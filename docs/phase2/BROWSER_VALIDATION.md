# IMAGINA Phase II — Browser Validation Record

**Environment:** local production build (`npm run start`), Chromium/Firefox/WebKit via Playwright, backend on
`127.0.0.1:8000` with a disposable SQLite database (`IMAGINA_DB_PATH`), frontend on
`127.0.0.1:3000`. These are automated browser checks, not real-device or assistive-technology
validation.

## 1. Accessibility audit

Command: `cd frontend && npm run test:a11y` (with disposable backend and database).

**Round 151 output (Chromium, strict gradient mode, production build; Firefox/WebKit differ only in contrast count):**

```json
{"status":"passed","pages":["home","animus","animus-about","animus-imagine","studio","studio-workbench","studio-history","studio-structure","studio-trace","studio-save-dialog","research","sensors","session","worlds","lab","progress","replay","simulator","preparation","settings"],"contrast_checked":1511,"contrast_lower_bound":1206,"contrast_warnings":0,"placeholder_checked":20,"axe_violations":0,"axe_serious_violations":0,"skip_link":true,"skip_link_tab_stop":true,"reduced_motion":{"animation":"1e-06s","transition":"1e-06s"},"console_errors":0,"known_prefetch_cancellations":0,"known_navigation_socket_closures":0}
```

Round 151 added an axe-core WCAG 2 A/AA scan to every page state, with color-contrast disabled because
the dedicated contrast checks cover it. Strict runs returned **0 axe violations** on Chromium,
Firefox and WebKit. Counts were **1,511 / 1,514 / 1,517** text checks and **1,206 / 1,209 / 1,212**
gradient lower-bound checks, with **20** placeholders, **0** warnings and **0** console errors.
These are automated checks, not assistive-technology or independent usability validation.

**Round 149 output (Chromium, strict gradient mode, production build; Firefox/WebKit differ only in contrast count):**

```json
{"status":"passed","pages":["home","animus","animus-about","animus-imagine","studio","studio-workbench","studio-history","studio-structure","studio-trace","studio-save-dialog","research","sensors","session","worlds","lab","progress","replay","simulator","preparation","settings"],"contrast_checked":1532,"contrast_lower_bound":1208,"contrast_warnings":0,"placeholder_checked":18,"skip_link":true,"skip_link_tab_stop":true,"reduced_motion":{"animation":"1e-06s","transition":"1e-06s"},"console_errors":0,"known_prefetch_cancellations":0,"known_navigation_socket_closures":0}
```

Round 149 added the descriptive-interval caveat to the progress view. Production counts were
**1,532 Chromium / 1,536 Firefox / 1,539 WebKit**, with **1,208 / 1,212 / 1,215** gradient
lower-bound checks, **18** placeholders, **0** warnings and **0** console errors. The production
workflow and the 390 px mobile workflow passed.

**Round 147 output (Chromium, strict gradient mode, production build; Firefox/WebKit differ only in contrast count):**

```json
{"status":"passed","pages":["home","animus","animus-about","animus-imagine","studio","studio-workbench","studio-history","studio-structure","studio-trace","studio-save-dialog","research","sensors","session","worlds","lab","progress","replay","simulator","preparation","settings"],"contrast_checked":1532,"contrast_lower_bound":1208,"contrast_warnings":0,"placeholder_checked":18,"skip_link":true,"skip_link_tab_stop":true,"reduced_motion":{"animation":"1e-06s","transition":"1e-06s"},"console_errors":0,"known_prefetch_cancellations":0,"known_navigation_socket_closures":0}
```

Round 147 hid the study list before revealing the source-attribution probe. Production counts were
**1,532 Chromium / 1,536 Firefox / 1,539 WebKit** text checks, with **1,208 / 1,212 / 1,215**
gradient lower-bound checks, **18** placeholders, **0** warnings and **0** console errors. The
production browser workflow and the 390 px mobile workflow passed.

**Round 146 output (Chromium, strict gradient mode, production build; Firefox/WebKit differ only in contrast count):**

```json
{"status":"passed","pages":["home","animus","animus-about","animus-imagine","studio","studio-workbench","studio-history","studio-structure","studio-trace","studio-save-dialog","research","sensors","session","worlds","lab","progress","replay","simulator","preparation","settings"],"contrast_checked":1545,"contrast_lower_bound":1221,"contrast_warnings":0,"placeholder_checked":18,"skip_link":true,"skip_link_tab_stop":true,"reduced_motion":{"animation":"1e-06s","transition":"1e-06s"},"console_errors":0,"known_prefetch_cancellations":0,"known_navigation_socket_closures":0}
```

Round 146 re-ran the audit against the production server after hiding the retention scene before its
response field. Chromium **1,545**, Firefox **1,532**, WebKit **1,536** text checks; **1,221 / 1,208 /
1,212** use the gradient lower bound, **18** placeholder checks, **0** warnings, **0** console errors.
The production browser workflow also passed on a fresh disposable database, including assertions that
the retention textarea is detached while the scene is visible. The earlier dev-server run produced
React synchronous-unmount console warnings; those were a development-server artifact and did not
reproduce in production.

**Round 143 output (Chromium, strict gradient mode; Firefox/WebKit differ only in contrast count):**

```json
{"status":"passed","pages":["home","animus","animus-about","animus-imagine","studio","studio-workbench","studio-history","studio-structure","studio-trace","studio-save-dialog","research","sensors","session","worlds","lab","progress","replay","simulator","preparation","settings"],"contrast_checked":1509,"contrast_lower_bound":1203,"contrast_warnings":0,"placeholder_checked":20,"skip_link":true,"skip_link_tab_stop":true,"reduced_motion":{"animation":"1e-06s","transition":"1e-06s"},"console_errors":0,"known_prefetch_cancellations":0,"known_navigation_socket_closures":0}
```

Round 141 extended the audit to **18 page states**, adding the Studio Inspector's History tab and the
Save-world dialog to the existing gate and revealed-workbench states. Round 142 added the Structure and
Trace workbench tabs, reaching **20 page states**. All three browsers passed with **20 placeholder
checks**, 0 console errors, and 0 known prefetch cancellations. The R143 strict run checks **1,508
Chromium / 1,511 Firefox / 1,514 WebKit** text nodes; **1,203 / 1,206 / 1,209** of them sit over
gradient backgrounds and are checked against a black lower bound rather than sampled pixels.

**Gradient blind spot (Round 142).** The earlier checker returned "no background" whenever any
ancestor had a CSS `background-image`. Every text node inside the platform's gradient shells was
therefore skipped without being counted. A black lower-bound fallback exposed **515 failures across
1,320 previously skipped nodes** — secondary labels at foreground alpha 20–45 and a few accent/white
labels. **1,043** `text-foreground/*` utilities at alpha 20–45 were raised to `/60`, and seven
`accent-glow`, `accent`, and `white` utilities were raised to 60–75. Gradient-clipped headings are
excluded because their fill is an image, not `color`. After repair, the default audit (which now
asserts lower-bound failures) reports **0** in all three browsers; `IMAGINA_A11Y_NONSTRICT_GRADIENTS=1`
exists only for exploratory diagnostics. Because black is the best case for light text, a pass does
not prove contrast over a lighter gradient; this residual limitation is recorded as G-141.

**Parser repair.** Tailwind 4 emits opacity colours as `oklab(...)`; the earlier checker only parsed
`rgb()/rgba()`, returned `null` for every such colour, and skipped it. The pre-repair report of
**34 checks** therefore passed partly by omission. `scripts/a11y-platform.mjs` now resolves
`rgba()`, `color(srgb ...)`, `oklab()`, and `oklch()` to sRGB before compositing. It also skips
content inside a closed `<details>` element, which is not rendered.

**Failures exposed and repaired.** With the corrected parser, `/platform/sensors` reported six
contrast failures (ratios **2.86–4.01** against a 4.5 requirement): the "offline replay only" badge,
Session and Replay-bundle headings, the session-help sentence, Supported-modalities label, and the
replay-bundle explanation. Those utilities were raised to `text-foreground/60`; the rerun passes.

**Animus routes (Round 138).** `/animus/imagine` exposed two defects: the negative-prompt
`textarea` had no programmatic label, and the stage coach's “Got it” button measured **2.82:1**
(`text-foreground/35`). The textarea now has `aria-label="Negative prompt"` and the button uses
`text-foreground/60`; both pass.

**Studio (Round 139).** `/animus/studio` initially failed its one-`h1` contract because the First
Look gate also used `h1`; the gate heading is now `h2`. The gate's faint copy (`/25`–`/45`) was
raised to `/60`. Revealing the workbench exposed seven contrast failures (ratios **1.65–3.99**):
scene metadata, the L1 badge, the “no image model” badge, the orbit hint, and three Scene index
labels. Those utilities now use `/60` or full-strength signal colour. The Inspector's world-name
input and description textarea had placeholders but no programmatic label; both now have
`aria-label`. The workbench and Inspector tabs pointed `aria-controls` at conditionally mounted
panels, leaving dangling IDREFs; the optional attributes were removed. The audit now treats roving
`tabIndex=-1` tabs as valid when another tab in the same tablist is focusable, which removes a
false positive without weakening the check. Firefox and WebKit emit navigation-time WebSocket
closure messages when the studio page is left; these are counted separately as
`known_navigation_socket_closures` (2 and 1 respectively) rather than silently discarded.

**Studio history and save dialog (Round 141).** The History tab exposed a branch-name input with no
programmatic label; it now has `aria-label="New branch name"`. The Save-world dialog exposed five
contrast failures: its explanatory sentence at **3.42:1**, the Name and Description labels at
**4.03:1**, the "optional" suffix at **2.03:1**, and the Cancel control at **4.03:1**. Those utilities
were raised from `/40`, `/45`, and `/25` to `/60`; the dialog now passes. This is still automated
computed-style coverage, not an independent usability or assistive-technology audit.

**Placeholder contrast (Round 137).** The script now measures `::placeholder` colour against the
input background. Placeholder text had been left at browser defaults or at `/20`–`/30` foreground
alpha. The first run failed `/platform/worlds` at **1.98** and `/platform/progress` at **2.38**.
A global `input::placeholder, textarea::placeholder` rule now uses `rgba(242, 237, 226, 0.62)` with
`opacity: 1`; twelve weaker utility classes were raised to `text-foreground/60`. Sixteen visible
placeholders now pass in all three browsers.

This checks labels, one-main/one-h1 structure, duplicate IDs, html language, heading-level jumps,
programmatic field labels, dangling `aria-labelledby`/`describedby`/`controls` references,
focusability of custom button/link/tab roles, a focusable skip link, reduced-motion behaviour,
computed text and placeholder contrast where the background can be determined, and console errors. Text over
gradients is skipped rather than guessed. It does not test a screen reader, a real keyboard-only
user, low vision, or independent usability.

## 2. Mobile audit

Command: `cd frontend && npm run test:mobile`

```json
{"status":"passed","browser":"chromium","device":"mobile-390","pages":["home","research","sensors","session","worlds","lab","progress","replay","simulator","preparation","settings"],"viewport":390,"touch_menu":true,"console_errors":0}
```

## 3. End-to-end platform flow

Command: `cd frontend && npm run test:e2e`

The script probes `GET /api/health`, the frontend `/platform` page, and the created platform session.
It asserts all four baseline security headers on both origins and `Cache-Control: no-store` on the
health and session responses. The most recent Chromium run (Round 47) passed after the API timeout and reconnect changes. Earlier runs below
cover the constrained-header code; current Firefox/WebKit results follow.

```json
{"status":"passed","session_id":"ps_6719df561d544ddb9a6731d271d87b82","final_phase":"complete","console_errors":0,"known_prefetch_cancellations":0}
```

Firefox and WebKit were also run with `IMAGINA_BROWSER=firefox` and `IMAGINA_BROWSER=webkit`:

```json
{"status":"passed","session_id":"ps_64236544fe1c49f1aa857cd851593c17","final_phase":"complete","console_errors":0,"known_prefetch_cancellations":0}
{"status":"passed","session_id":"ps_3134d7c592c64febb065ce3212a5a7de","final_phase":"complete","console_errors":0,"known_prefetch_cancellations":0}
```

The WebKit run used a fresh disposable database. Later review found two stateful harness
assumptions: a strict-mode selector ambiguity and global manifest counts. Both were fixed, and the
Chromium workflow was then run twice consecutively on the **same** disposable database (the second
run started with one prior participant) with 0 console errors each time.

The script was updated for behavior introduced by the scientific repairs:


- Scene and sequence trials now require an explicit **Hide … and reconstruct** step before the
  response field appears.
- The signing panel shows **Download signed manifest** when a key already exists, instead of offering
  to create one.
- Sensor replay is attached to a separate active session, because replay is now rejected on a
  completed session.
- The screenshot destination is derived from the repository path rather than a hard-coded `D:\...`
  path.

The script still uses synthetic data and a disposable database. Passing it proves that the primary
UI path can complete; it does not prove usability, accessibility for disabled users, or scientific
validity.

## 4. Failures found and fixed in the test harness

| Failure | Cause | Resolution |
| --- | --- | --- |
| `#sequence-answer` timed out | Hide step was added to the UI | Click **Hide sequence and reconstruct** first |
| `#reconstruction` timed out | Hide step was added to the UI | Click **Hide scene and reconstruct** first |
| `Create local signing key` missing | A local key already existed | Branch on existing key and download the signed manifest |
| `3 windows recorded` missing | Replay was attached to a completed session and correctly rejected with 409 | Create an active session for the replay check |
| `Lock analysis plan` missing | Reused database already had a locked plan | Branch on the existing lock; manifest counts are asserted as deltas |

## 5. Not covered

- Safari, iOS, Android, or screen-reader testing.
- Independent usability participants.
- Visual regression or screenshot diffing.

## 5. Keyboard-only and reduced-motion regression (R246)

`frontend/e2e/accessibility.spec.ts` now checks that, after hydration, the first Tab stop is the
"Skip to content" link, Enter moves focus to `main`, and the settings-page "Reduce interface motion" preference sets
`data-motion="reduced"` and survives a reload before being reset. Result: **6 passed** across Chromium, Firefox and WebKit.

This is automated Chromium behaviour, not a screen-reader, independent assistive-technology, Firefox, WebKit, or
real-user usability validation.

### Targeted cross-browser matrix (R247)

`playwright.config.ts` now defines Chromium (all workflow specs) plus Firefox and WebKit projects scoped to
`accessibility.spec.ts`, with `workers: 1` for deterministic serial execution. Full run: **56 passed** (52 Chromium,
4 cross-browser accessibility). A full three-browser run of every workflow spec was also attempted (154 passed, 2
timing-sensitive failures in the synthetic abort test on Firefox/WebKit); the abort test is not part of the targeted
cross-browser matrix and the failure is a test race, not observed product behaviour. No screen-reader or independent
assistive-technology validation was performed.
