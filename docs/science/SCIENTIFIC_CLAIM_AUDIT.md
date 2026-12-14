# IMAGINA Phase II — Scientific Claim Audit

**Claim ceiling:** `L1_BEHAVIORAL_ASSISTED`.
**Scientific readiness:** S0. **Commercial readiness:** C0.

This audit checks what the working tree can and cannot support after the Round 2 repairs. It is a
document audit plus code/test inspection, not a new human study.

---

## 1. Claim ledger

| Claim ID | Claim as written | Evidence in this repository | Independent sources | Certainty | Allowed? | Falsification test |
| --- | --- | --- | --- | --- | --- | --- |
| C-01 | IMAGINA is a local research prototype for behavioural-assisted mental-imagery inquiry | Runnable backend, frontend, event ledger, seven behavioural task families, APIT/HYPERION/EIDOLON/HYPNOS modules | None external; engineering artefacts only | High that the software exists; low for scientific utility | Yes, with "prototype" and "behavioural-assisted" | A clean install cannot run the documented commands, or the task families do not produce deterministic scored trials |
| C-02 | The platform estimates proxy behavioural performance related to imagery tasks | Deterministic task scoring and per-dimension summaries | No validation study | Low | Yes, as "proxy" and "task performance", not as imagery ability | Scores fail known-groups or test-retest reliability in a registered study |
| C-03 | The adaptive policy adjusts practice difficulty from prior scores | `adaptive.py` staircase, bounded by difficulty cap; tests | None | High for code behaviour | Yes, as a policy description | The policy does not change difficulty or is not reproducible from the seed/history |
| C-04 | APIT is experimental infrastructure for a future transfer study | Sealed blocks, five stages, preregistration scaffold, export | No participants, no effect estimate | High for infrastructure; none for efficacy | Yes, explicitly "not a study result" | Randomization imbalance, arm contamination, or unblinded outcome handling in a real run |
| C-05 | The platform does not decode thoughts, dreams, or neural content | No decoder; offline replay only; labels separate simulated/research data | Not applicable | High for the current code | Yes, as a negative claim | A live neural decoding path appears in the runtime |
| C-06 | Guided preparation is non-clinical and not a treatment | Text protocols, stop control, comfort gate, expert-authorization gate, disclaimers | No clinical trial or expert panel | High for the implemented boundary; no clinical evidence | Yes, with non-clinical wording | The product markets or delivers treatment, or a protocol launches without required review |
| C-07 | Session records are locally stored and can be erased | SQLite ledger; erase endpoints now remove sessions, worlds, revisions, scenarios, protocols, reviews, N-of-1 attachments, APIT enrolments | No independent privacy audit | Medium-high for the tested paths; plaintext at rest | Yes, with the plaintext and local-access caveats | A documented erase leaves participant content in a table or export |
| C-08 | EIDOLON produces scripted, user-authored simulations, not predictions | Seeded world generation; scripted scenario schema; disclosure strings | No fidelity benchmark | Medium for code behaviour; unknown fidelity | Yes, as "simulation" | A user cannot distinguish generated from authored content, or the system claims predictive fidelity |
| C-09 | HYPERION tasks measure distinct cognitive constructs | Seven task families with construct registry and validity matrix | No factor analysis, reliability, or criterion study | Low | Only as "behavioural task performance", not as validated constructs | High cross-task correlations, poor test-retest, or no sensitivity to the intended manipulation |
| C-10 | The platform is ready for a human pilot | Engineering tests pass; no human reliability, safety, or usability evidence | None | Low | **No** | An IRB/ethics review, usability study, and reliability study have not been completed |

---

## 2. Claims explicitly not allowed

The following remain prohibited and are not supported by any Round 2 change:

- reads or decodes thoughts, dreams, or imagined content;
- diagnoses, treats, cures, or prevents any condition;
- clinically validated neurofeedback or therapy;
- objective measurement of consciousness or imagination ability;
- guaranteed training, transfer, lucid dreaming, or performance improvement;
- validated commercial product or proven customer value.

---

## 3. Evidence quality by domain

| Domain | Evidence available | Main threat to validity | Status |
| --- | --- | --- | --- |
| Task generation | Deterministic seeds, unit tests, shortcut-resistance tests | Items are researcher-authored; no human calibration | Engineering-valid, not psychometrically valid |
| Scoring | Exact/partial scoring rules with tests | Thresholds (0.6 scene, 0.8 sequence) are arbitrary | Descriptive only |
| Adaptive policy | Code and unit tests | No causal test that the policy improves learning | Policy description only |
| APIT | Randomization and analysis scaffold | No participants; copy-task and difficulty contamination were just repaired | Not an experiment yet |
| Phase contrast | Descriptive paired summaries | Fixed order, different difficulty, small n | Not an effect estimate |
| Neural replay | Quality-labelled offline windows | No live device; synthetic data dominate | Infrastructure only |
| EIDOLON | Scripted scenes and worlds | No fidelity or presence benchmark | Demo infrastructure |
| HYPNOS | Non-clinical text protocols | No expert review; no clinical evidence | Blocked for efficacy claims |

---

## 4. Round 2 claim changes

Round 2 **lowered** several implicit claims by exposing defects:

1. APIT transfer could be solved by copying a visible sequence; this is now hidden in both research
   surfaces, but no human evidence exists that the revised task measures transfer.
2. The adaptive arm previously changed the difficulty of its own outcome; outcomes now use a common
   fixed difficulty, but the design remains unvalidated.
3. Scene reconstruction previously rewarded a constant object-attribute list; the scoring change
   removes that shortcut but does not validate the construct.
4. Progress trend was sign-inverted; it is corrected, but a trend over six trials is not a
   learning estimate.
5. The interval is now Clopper–Pearson exact for binary correctness, and the task `correct` flag
   replaced fractional scores as the success count; `mean_score` is descriptive and neither
   quantity is a calibrated posterior for F1 or k-of-L.
6. Progress Brier now uses every trial with both confidence and binary correctness instead of
   discarding the whole dimension when one confidence is absent or pairing graded tasks with a
   partial score; it remains a descriptive scoring rule.

No claim was raised. The only defensible headline remains: **a local, behavioural-assisted research
prototype with explicit limits, not a validated imagination measure.**

---

## 5. Required evidence before any claim increase

| Gate | Minimum evidence | Current status |
| --- | --- | --- |
| Construct validity | Preregistered factor structure, convergent/discriminant evidence, reliability | Absent |
| Reliability | Test-retest and internal consistency in the intended population | Absent |
| Sensitivity | Powered within-person manipulation check | Absent |
| APIT validity | Completed dual-screened protocol, allocation audit, missing-data plan, null simulations | Synthetic null and positive-effect pipeline simulations exist; no completed human protocol or allocation audit |
| Safety | Adverse-event monitoring, stop-path usability, comfort threshold validation | Code gates only; no human data |
| Expert review | Independent HYPNOS review by qualified reviewers | Absent |
| Usability/accessibility | Independent audit with assistive-technology users | Absent |
| Commercial | Paying customer, LOI, or priced pilot | Absent |

Until these exist, the ceiling remains `L1_BEHAVIORAL_ASSISTED`, S0, C0.
