# IMAGINA Phase II — Scientific Validation Report

**Status:** S0. No human participants, no clinical claim, no efficacy claim.
**Claim ceiling:** `L1_BEHAVIORAL_ASSISTED`.

## 1. Constructs and what is actually measured

| Construct | Operationalization | Status |
| --- | --- | --- |
| Mental imagery vividness | Self-report slider after a trial | Subjective; not validated |
| Imagery controllability | Self-report slider | Subjective; not validated |
| Imagery stability | Self-report plus trial-to-trial consistency | Proxy; no reliability estimate |
| Spatial transformation | Rotation/navigation task accuracy | Task-specific; confounded by interface skill |
| Visual working memory | Scene recall, sequence order | Task-specific; no span estimate |
| Metacognitive confidence | Confidence slider vs score | Descriptive Brier score and five-bin ECE now computed; not a validated metacognitive measure |
| Representational fidelity | EIDOLON reference-scene agreement | Spec agreement, not internal imagery |
| Task performance | Server-scored accuracy/F1 | Observed behavior only |

No composite “imagination ability” score is reported.

## 2. Measurement repairs

- Scene tasks no longer accept a constant object-attribute list as a perfect answer; positions and
  scoring are disclosed.
- Sequence extras no longer raise the score; denominator is the larger of expected and given length.
- Navigation no longer annotates blocked moves or defaults the endpoint to the start. The endpoint
  is now sampled uniformly and a legal path is constructed to it: a 300-seed sweep of the prior
  fixed-length walk put 34% of answers in one cell against a declared 1/25 chance floor. A 3,000-seed
  sweep now covers all 25 cells with a maximum of 4.8%, and a regression test caps the modal endpoint
  below 8% over fixed seeds.
- Assembly no longer rewards submitting the initial label.
- Rotation rejects mirror and identity rotations.
- Fold uses the actual footprint and rejects empty-edge folds.
- APIT adaptive difficulty is confined to practice; outcome stages use a fixed 0.5.
- The progress view now labels its Clopper-Pearson accuracy interval as descriptive and states the
  independent-trials assumption; the API returns the interpretation with the interval method.
- Source attribution now hides the study list before revealing the probe. The prior UI displayed the
  list and probe together, so seen/new could be answered by scanning rather than memory.
- The follow-up retention scene is now hidden before the reconstruction field exists. The prior UI
  displayed the target scene directly above the textarea, turning a delayed-recall check into a copy
  task; the primary and optional parallel forms both require an explicit hide action.
- Progress binary intervals are Clopper–Pearson exact rather than normal approximations; the Beta
  posterior now uses the task `correct` flag, not fractional scores.
- A seeded random-response audit confirms the scoring chance floor: rotation/source 0.5,
  fold/assembly 0.25, navigation 1/25. This is a computational scoring check, not human guessing.
- Replaced the planning heuristic with an analytic noncentral-F calculation for an explicit
  one-cell interaction alternative and added a Monte Carlo checker. The old default implied 28
  participants for d=0.50; the corrected default is 65 (55 completers). At n=55 the simulation
  observed 0.807 power, consistent with the analytic 0.801. This is a design-specific planning
  calculation, not APIT power for its two-arm study.
- Added a separate two-arm ANCOVA planning tool: 97 per arm raw, 115 with dropout, 230 total for
  d=0.35, r=0.50, 80% power. APIT's current 8 per arm is not powered for that effect; its synthetic
  detection result uses a much larger effect relative to transfer noise.
- Added MCAR missingness to the two-arm simulator with complete-case analysis: 115 per arm at 15%
  missing gives 0.794 power (95% interval 0.778–0.810), versus 0.858 complete; 97 per arm gives
  0.734. A separate APIT attrition simulator now compares MCAR and baseline-dependent MAR;
  imputation remains untested.
- Progress trend follows chronological answer order.

## 3. EIDOLON fidelity benchmark

Synthetic reference scene, seed 7:

| Case | Score |
| --- | --- |
| Identity | 1.000 |
| Missing object | 0.920 |
| Moved object | 0.880 |
| Relabelled object | 0.980 |
| Added distractor | 0.943 |

Interpretation: the scorer is sensitive to missing and moved objects and less sensitive to a single
relabel because object F1 is unchanged and only one attribute is wrong. It is a specification-agreement
metric, not a measure of a person's imagination.

## 4. Progress estimator repairs

- The Beta posterior uses the task's binary `correct` flag. Fractional scene and sequence scores are
  reported only as `mean_score`, never summed as successes.
- The 95% interval is Clopper–Pearson exact. A 2,000-replicate simulation at n=5, p=0.4 covered the
  true rate 99.2% of the time, so it is conservative rather than anticonservative.
- The progress Brier score uses every trial with both confidence and binary correctness; one missing
  confidence no longer discards the whole dimension.

Residual limitations:

- The binary threshold is task-specific (scene 0.6, sequence 0.8), so binary accuracy is
  threshold-dependent and is not a continuous-score likelihood.
- `posterior_mean` is a Jeffreys posterior mean while the interval is frequentist Clopper–Pearson;
  the pair is labelled descriptive, not a single calibrated posterior.
- Brier and ECE are scoring rules. Brier now uses the task's binary `correct` flag, not the partial
  score, so graded-task calibration is threshold-dependent. Missing confidence is not assumed to be
  missing at random, and no human calibration evidence exists.

## 5. APIT simulation

### Attrition sensitivity

A second synthetic check applies transfer-score attrition to the two-arm APIT analysis. The
data-generating process is the same as the recovery simulation; the realized effect is measured
before dropout, so bias is not confounded by the `[0,1]` clipping of the nominal effect.

Command: `python -c "from app.core.platform.apit import simulate_missingness; ..."` with
`effect=0.35`, `n_per_arm=15`, `replicates=100`, `dropout=0.25`, seed `20261130`.

| Mechanism | Completed transfer | Realized effect | Mean estimate | Bias | True-effect coverage |
| --- | ---: | ---: | ---: | ---: | ---: |
| MCAR | 0.748 | 0.295 | 0.294 | -0.001 | 0.93 |
| MAR (baseline-dependent) | 0.729 | 0.295 | 0.278 | -0.017 | 0.89 |
| MAR, baseline-adjusted | — | 0.295 | 0.288 | -0.007 | 0.88 |

Under MCAR the complete-case contrast is essentially unbiased in this seed. Under the simplified
MAR mechanism it attenuates the estimate; the baseline-adjusted contrast reduces that realized-effect
bias in this run. Coverage is against the nominal effect 0.35, not the realized finite-sample effect
0.295, so it is lower than a realized-effect coverage count. These are computational demonstrations,
not power calculations, and the MAR model depends only on observed baseline. No imputation method is
implemented.

## 5a. APIT recovery simulation

100 replicates, n=8/arm, seed 7:

| Scenario | Raw coverage | Adjusted coverage | Effect recovery |
| --- | --- | --- | --- |
| Null | 0.91 | 0.93 | — |
| Effect 0.35 | — | — | 0.87 raw / 0.95 adjusted |

The null interval excluded zero in about 9% of raw runs (7% adjusted), so the interval is somewhat
anticonservative and must not be called a calibrated 95% interval.

## 5b. Reviewer erase invalidates authorization evidence

A signed preparation authorization records the review IDs that supported it. If a reviewer later
erases their pseudonym, the review row is deleted but the operator's decision remains. The service
now compares the decision's review IDs with the reviews that still exist; a missing ID yields
`authorization_state: evidence_missing`, `missing_review_count` in the authorization response, and
`enabled: false` in the public protocol list. This fails closed: a protocol cannot start on a
decision whose recorded review evidence has been erased. The decision row is not silently rewritten
and its signature is not presented as covering the missing review.

## 6. Negative and unavailable results

- No test–retest reliability, internal consistency, or convergent validity estimate.
- No human APIT enrollment, retention, or transfer data.
- No evidence that adaptive scaffolding beats an active control.
- No evidence that EIDOLON improves imagination or that HYPNOS improves performance.
- No neural decoding or live adaptation.

## 7. What would change the status

A registered, ethics-approved study with a prespecified primary endpoint, adequate power, blinded
scoring where possible, and an independent analysis. Until then S0 is the correct status.
