# IMAGINA Platform Demo

**What this demo is:** a local-first walkthrough of the first unified session.
**What it is not:** evidence of efficacy, a clinical tool, or a rendered-imagery claim.

## Prerequisites

- Python 3.11+ with the backend dependencies already used by this repository.
- Node.js 20.9+ and `frontend/node_modules` installed.
- No account, API key, GPU, headset, or EEG device is required.

## Launch

Terminal 1 — backend:

```powershell
cd backend
python -m uvicorn app.main:app --reload --port 8000
```

Terminal 2 — frontend:

```powershell
cd frontend
npm run dev
```

Open <http://localhost:3000/platform>.

For a disposable demo database (recommended when you do not want to touch `data/imagina.db`):

```powershell
$env:IMAGINA_DB_PATH = "D:\ComputaCenter\Imagina\.pytest_tmp2\platform_demo.db"
cd backend
python -m uvicorn app.main:app --port 8000
```

The path must be writable. Migrations run automatically on startup and create the `platform_*`
tables.

## Seven-minute walkthrough

1. **Home / consent.** Read the boundary note. Choose the flagship workflow. Enter a real
   preparation goal ("five-minute project update for a small audience"). Tick the three required
   consent items. Start.
2. **Baseline.** Reconstruct the short scene, one `object: attribute` per line. Set confidence.
   Submit. Note that the score is a task score and confidence is scored separately.
3. **Preparation.** Read each non-clinical rehearsal step. Use **Mark step complete**. Point out
   **Stop preparation** — stopping is a valid outcome. Note that no hypnotic depth is measured.
4. **Experience.** The presentation hall is a seeded procedural specification. Complete the five
   scripted stages, choosing a response where asked. The disclosure says this is a simulation, not
   a prediction of the real event.
5. **Practice.** Two adaptive trials. The policy chooses the exercise and difficulty from the goal
   dimensions. Submit each; the next trial appears without a page reload.
6. **Reflection.** Four separate sliders: vividness, control, comfort, agency. There is no total.
7. **Follow-up.** A delayed retention check is scheduled. The session stays active until it is
   completed, then becomes completed with a timestamp. Leave it and find it on `/platform/progress`.
8. **Progress.** Show the per-dimension intervals, sample counts, Brier score, and the explicit
   `composite: none`. Open the boundary note.
9. **Data control.** At completion, download the session JSON and point out that answer keys are
   omitted. Delete the session to show cascading local deletion.
10. **Research.** Open `/platform/research`. Show the three implemented balanced conditions, held-out transfer
    stage, consent-gated pseudonym enrollment, and the three-trial server-scored runner. Submit a
    transfer trial; the answer key is never shown and the score is server-computed. Say plainly that
    no participants have been enrolled and no effect has been estimated.

## What to say — and not say

Say:

- "This is a behavioural and self-report instrument for rehearsal."
- "The world is a reproducible specification; it is not a picture of what you imagined."
- "Progress is dimension-level and uncertain."
- "Hypnosis and clinical protocols are disabled."

Do not say:

- "It reads your mind / decodes your dreams."
- "It measures your imagination."
- "It treats anxiety or phobias."
- "It proves the training works."
- "It generates exactly what you see in your head."

## Verified commands

```powershell
# Backend platform tests (31)
cd backend
python -m pytest app/tests/test_platform.py app/tests/test_platform_apit.py -q

# Frontend typecheck / lint / build
cd frontend
npm run typecheck
npm run lint
npm run build

# Real-browser completion of every phase (requires servers running)
node scripts/e2e-platform.mjs

# Screenshots
node scripts/capture-platform.mjs

# Analyse an exported trial CSV (descriptive only)
cd ..
python scripts/analyze_trials.py path/to/imagina-trials-YYYY-MM-DD.csv --format markdown

# Verify a signed manifest and pin the key fingerprint seen in the UI
python scripts/verify_signed_export.py imagina-apit-manifest-signed.json --expected-fingerprint 0123456789abcdef
```

The browser scripts use the installed Playwright Chromium. They create a disposable session via
`POST /api/platform/sessions`, drive the real UI, assert zero console errors, and write screenshots
to `docs/platform/assets/`.

## Screenshots

- [Product home](assets/platform-home.png)
- [Session runner](assets/platform-session.png)
- [Completed session](assets/platform-complete.png)

Screenshots are from the local production build at 1440px width. They are illustrative of layout,
not of scientific validity.
