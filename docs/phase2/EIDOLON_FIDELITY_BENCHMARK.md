# EIDOLON — Imagination Fidelity Benchmark (Synthetic Specification Agreement)

**Benchmark ID:** `eidolon-reference-fidelity-v1`
**Module:** `backend/app/evaluation/eidolon_fidelity.py`
**Command:** `python -m app.evaluation.eidolon_fidelity --template presentation_hall --seed 7`
**Nature:** deterministic specification comparison. **Not** a measure of a person's internal
imagination, presence, or imagery vividness.

---

## 1. What is compared

A reference specification is a list of objects with `object_id`, `kind`, `label`, `position`,
`scale`, and `rotation_deg`. A scene specification is the same shape. The scorer matches objects
one-to-one (exact id, else kind+label nearest), then reports:

| Metric | Definition |
| --- | --- |
| Object precision / recall / F1 | One-to-one matches over actual / reference / harmonic mean |
| Attribute accuracy | Mean over matched pairs of label, kind, position (≤0.25 m), scale (≤0.05), rotation (≤5°) checks |
| Spatial accuracy | Fraction of matched object pairs whose left/right, above/below, front/behind relation is unchanged (0.35 m dead zone) |
| Constraint violations | Out-of-bounds (±8 m), overlapping objects (<0.15 m), duplicate ids |
| Unwanted objects | Actual objects with no reference match |
| Composite fidelity | `0.4 × object F1 + 0.3 × attribute + 0.3 × spatial` |

The weighting is a reporting convention, not a validated psychometric model. A single relabelled
object changes only one of five attribute checks, so the composite is intentionally less sensitive
to a label error than to a missing object.

---

## 2. Controlled cases and observed results

Run against `presentation_hall`, seed 7, three authored reference props. The scene actually
constructed by `with_authored_props` also scores **1.000** against the reference, so the benchmark
detects corruption rather than merely scoring the reference against itself.

| Case | Object F1 | Attribute | Spatial | Composite | Interpretation |
| --- | --- | --- | --- | --- | --- |
| Identity | 1.000 | 1.000 | 1.000 | **1.000** | Scorer accepts exact intent |
| Missing one object | 0.800 | 1.000 | 1.000 | **0.920** | Recall loss dominates |
| Moved one object 0.8 m | 1.000 | 0.933 | 0.667 | **0.880** | Position and relation loss |
| Relabelled one object | 1.000 | 0.933 | 1.000 | **0.980** | Small by design; label is one attribute |
| Added distractor | 0.857 | 1.000 | 1.000 | **0.943** | Precision loss and unwanted object |

These are synthetic sensitivity checks, not human data. They establish that the metric responds in
the expected direction to five controlled corruptions; they do not establish that the weights match
user judgments.

---

## 3. What the benchmark does not cover

- No human-authored intent, no user confirmation flow, no correction count, no time-on-task.
- No photorealistic rendering, presence, or perceptual fidelity.
- No generative model comparison, because EIDOLON is procedural and scripted.
- No camera, collision, or navigation behavior; those need a separate interaction benchmark.
- No claim that reference-scene agreement equals internal imagery fidelity.

The benchmark is therefore a **regression and specification-agreement tool**, suitable for detecting
silent scene corruption and for comparing authoring workflows under identical references.

---

## 4. Verification

```powershell
cd backend
python -m pytest app/tests/test_eidolon_fidelity.py -q
python -m app.evaluation.eidolon_fidelity --template presentation_hall --seed 7
```

Seven tests pass: identity, missing object, moved object, mislabel, distractor, out-of-bounds and
overlap violations, and benchmark direction.
