# CRT claim traceability

**Status:** source-to-claim map for the manuscript and funding prose. No claim here is a human result.

The rule is simple: every sentence that sounds empirical must point to an artifact, a peer-reviewed
source, or an explicit "not yet tested" label. If it points to nothing, delete it.

## 1. Claims and evidence

| ID | Claim | Type | Evidence | Status | Allowed wording |
|---|---|---|---|---|---|
| C1 | Subjective signal strength carries information about reality versus imagination | peer-reviewed background | Dijkstra & Fleming 2023; Fleming 2026 review | external | "prior work reports" |
| C2 | Confidence ratings do not fully distinguish imagination from reality | peer-reviewed background | Dijkstra, Mazor & Fleming 2024 | external | "confidence alone is insufficient" |
| C3 | A precision account predicts confidence–accuracy coupling and imagery inflation | theory | `DijkstraFleming2025` preprint; `CRT_THEORY_AUDIT.md` | preprint, not tested here | "a competing account predicts" |
| C4 | CRT operationalizes prospective prediction, diagnostic tests, and dual counterfactuals | method | `CRT_COUNTERFACTUAL_SPEC.md`; `CRT_ANALYSIS_PLAN.md` | specified | "we operationalize" |
| C5 | `M0`/`M2`/`M4`/`M6`/`M7` are the confirmatory model set | method | `analysis/crt/full_model.py`; `CRT_MODEL_SEMANTICS.md` | code | "the confirmatory models are" |
| C6 | Target design is N=432 analysed, T=240, 50 SBC per model | design | `analysis/crt/target_scale.py`; `CRT_STAGE0J_PROTOCOL.md` | planned | "the target design is" |
| C7 | Stage 0J target-scale readiness has not passed | status | `results/crt/CRT_STAGE0J_TARGET_SCALE.json` | `BLOCKED` | "has not been established" |
| C8 | Stage 0I readout is `REVIEW`; `M0` was misclassified as `M6` | simulation | `results/crt/CRT_STAGE0I_TARGET_DESIGN_READOUT.json` | `LIMITED` | "a screening run found" |
| C9 | No human CRT data have been collected | status | no data; `CRT_DATA_STRATEGY.md` | true | "no human data" |
| C10 | IMAGINA is a behavioural-assisted research instrument, not a decoder | governance | `docs/scientific_claims.md`; `PROGRAM_STATUS.md` | claim ceiling | "research instrument" |

## 2. Claims that are not allowed

- "CRT validates the precision account."
- "The model recovers source monitoring in humans."
- "IMAGINA measures imagination."
- "Stage 0J passed" or "the design is calibrated" while the artifact is `BLOCKED`.
- "The pilot shows..." when no pilot exists.
- "Clinically validated", "diagnoses", "decodes", or "reads" anything.

## 3. Manuscript sentence pattern

Use one of these forms:

1. **Background:** "Prior work reports X [citation]."
2. **Design:** "The study will estimate X using Y."
3. **Simulation:** "In a design screen, X was `REVIEW`; this is not human evidence."
4. **Limitation:** "We cannot yet distinguish X from Y."

Do not use "we show" for a simulation, a plan, or a source audit.

## 4. Review procedure

1. Extract every empirical-sounding sentence from `paper/manuscript.md`.
2. Match it to a row above.
3. If no row exists, add one with an artifact path or delete the sentence.
4. Run `python scripts/audit_public_claims.py`.
5. Ask an independent reviewer to repeat step 1 without seeing this table.
