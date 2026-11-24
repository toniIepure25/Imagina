# CRT model semantics

**Status:** canonical naming for the confirmatory CRT models. This is a specification, not evidence.

Use this page when writing the manuscript, UI copy, or grant text. The executable source is
[`analysis/crt/full_model.py`](../../analysis/crt/full_model.py). The historical Stage 0D predicate
table is not the current model space; see
[`CRT_MODEL_PREDICTIONS.md`](CRT_MODEL_PREDICTIONS.md).

## 1. Canonical labels

| Model | Canonical label | Active terms | What changes in the source report |
|---|---|---|---|
| `M0` | Signal strength only | `d`, `b` | Baseline discriminability and new-response bias |
| `M2` | Active prospective single prediction | `d`, `b`, `δ_b` | Prediction-condition term |
| `M4` | Dual counterfactual plus consistency bias | `d`, `b`, `δ_b`, `δ_dual` | Prediction plus dual-condition terms |
| `M6` | Signal strength / vividness | `d`, `b`, `γ_v` | Vividness-weighted latent-source evidence |
| `M7` | Higher-order precision / confidence proxy | `d`, `b`, `γ_c` | Prediction-confidence-weighted latent-source evidence |

`δ_b` and `δ_dual` are **free coefficients**, not directional findings. Their sign and magnitude are
estimated. `M2`/`M4` test whether the prediction and dual conditions change source attribution; they do
not assume that the change is an improvement.

## 2. What the terms mean

- `d` (`alpha_d`): source discriminability.
- `b` (`alpha_b`): bias toward the `new` response (candidate 0).
- `δ_b` (`delta_b`): prediction-condition effect on the `new` response.
- `δ_dual` (`delta_dual`): dual-condition effect on the `new` response.
- `γ_v` (`gamma_v`): vividness × latent-source effect.
- `γ_c` (`gamma_c`): prediction-confidence × latent-source effect.
- Participant-level deviations and `sigma_*` are nuisance heterogeneity, not model-selection targets.

The executable likelihood is the authority. If prose and code disagree, the code and
[`CRT_COUNTERFACTUAL_SPEC.md`](CRT_COUNTERFACTUAL_SPEC.md) win.

## 3. Naming rules

| Prefer | Avoid |
|---|---|
| `M2` active prospective single prediction | `M2` prediction consistency |
| `M4` dual counterfactual plus consistency bias | `M4` prediction consistency + dual cost |
| `M6` signal strength / vividness | `M6` active prediction |
| `M7` higher-order precision / confidence proxy | `M7` precision mechanism |
| prediction-condition term | prediction accuracy term |
| out-of-sample source attribution | decoding |

`M6` is a vividness manipulation check. `M7` is a proxy, not a full precision model. Neither is a
neural decoder.

## 4. Identification boundaries

- The readout screen is not target-scale NUTS SBC.
- `M0` was misclassified as `M6` in at least one Stage 0I readout; do not treat `M6` as safely
  distinguishable until Stage 0J passes.
- `M0`, `M2`, and `M4` share `d` and `b`; only the condition terms distinguish them.
- `M6` and `M7` add one covariate each; they are not full hierarchical precision accounts.
- A `PASS` at Stage 0J is necessary but not sufficient for a human claim.

## 5. Related artifacts

- [Stage 0J protocol](CRT_STAGE0J_PROTOCOL.md)
- [Stage 0J artifact](../../results/crt/CRT_STAGE0J_TARGET_SCALE.json)
- [CRT claim traceability](CRT_CLAIM_TRACEABILITY.md)
- [Analysis plan](../program/CRT_ANALYSIS_PLAN.md)
