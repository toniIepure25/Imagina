# APIT — Statistical Pipeline Simulation (Null and Positive Signal)

**Module:** `backend/app/core/platform/apit.py::simulate_recovery`
**Schema:** `imagina-apit-recovery-v2`
**Nature:** synthetic computational demonstration. No participants, no human data, no efficacy claim.

---

## 1. What the simulation does

Each replicate creates eight synthetic participants per primary arm (adaptive scaffold, active
control). Baseline is `N(0.55, 0.15)`, clipped to `[0, 1]`; transfer is
`baseline + arm_effect + N(0, 0.18)`, clipped. Both baseline and transfer assessments are passed
through the real `analysis_summary` pipeline.

Two contrasts are reported:

1. **Raw transfer difference** — the current exploratory primary contrast.
2. **Baseline-adjusted difference** — the secondary ANCOVA-style contrast with a studentized
   bootstrap interval.

`ci_covers_zero_rate` is the fraction of intervals that contain zero. Under a true null with a
correct 95% interval this should be about 0.95; Degenerate point intervals (no within-arm variability) are reported as
`degenerate_intervals` and excluded from coverage, detection and width; `ci_estimable` is the
reduced denominator. `ci_excludes_zero_rate` is the complement of coverage. Under a
positive effect, `ci_excludes_zero_rate` is a synthetic detection rate, **not** a power estimate for
a real study.

Because each replicate contributes one Bernoulli outcome, the endpoint also reports 95% Wilson score
intervals for both rates (`ci_covers_zero_ci95`, `ci_excludes_zero_ci95`) and for the adjusted
contrast. With 10 replicates and an observed detection rate of 0.20, for example, the interval is
`[0.057, 0.510]`: the point estimate is too imprecise to interpret without that width.

---

## 2. Observed results

**Command**

```powershell
cd backend
python -c "from app.core.platform.apit import simulate_recovery; import json; print(json.dumps({'null':simulate_recovery(effect=0.0,n_per_arm=8,replicates=200,seed=7),'effect_035':simulate_recovery(effect=0.35,n_per_arm=8,replicates=200,seed=7)}, indent=2))"
```

**Data-generating process:** baseline `N(0.55, 0.15)`, transfer = baseline + arm effect + `N(0, 0.18)`,
clipped to `[0, 1]`; eight participants per arm; 200 replicates; seed 7.

Standard errors below `1e-9` are treated as numeric zero; scores are coarse rationals and
floating-point dust must not be studentized. Each interval reports the method actually used:
studentized bootstrap-t, percentile bootstrap fallback, or degenerate (no bootstrap).

When both primary arms have zero within-arm variance, the effect estimate now includes an
`interval_note` saying the point interval does not quantify uncertainty. The paired
baseline-transfer change carries the same note when every paired change is identical, and the
baseline-adjusted contrast carries it when the fitted residual variance is zero.

Both contrasts now use a studentized bootstrap-t interval. The standard error is computed with
`math.fsum`, which preserves the sample SE while avoiding `statistics.stdev`'s exact-ratio overhead.
The 200-replicate rates and widths above are unchanged at four decimals; the 50-replicate recovery
endpoint dropped from about 61s to about 9s in this environment.

| Quantity | Null, percentile (prior) | Null, studentized (current) | Effect 0.35, percentile (prior) | Effect 0.35, studentized (current) |
| --- | ---: | ---: | ---: | ---: |
| Raw mean estimate / bias | 0.0113 / +0.0113 | 0.0113 / +0.0113 | 0.3074 / -0.0426 | 0.3074 / -0.0426 |
| Raw CI excludes zero | 0.090 | **0.055** | 0.880 | **0.760** |
| Raw mean CI width | 0.4008 | 0.4862 | 0.3491 | 0.4332 |
| Adjusted CI excludes zero | 0.075 | **0.030** | 0.945 | **0.845** |
| Adjusted mean CI width | 0.3362 | 0.4118 | 0.2989 | 0.3711 |

**Interpretation:** studentizing moves the unadjusted null rejection rate from 9.0% to 5.5% and the
adjusted rate from 7.5% to 3.0%. The adjusted interval is now conservative rather than anticonservative;
the unadjusted interval pays for calibration with a wider interval and lower detection (88% to 76%).
The adjusted contrast detects the simulated effect in 84.5% of replicates. These are pipeline sanity
checks, not a power analysis, calibration result, or human validation.

## 3. Interpretation

- Baseline adjustment reduced bias and interval width relative to the raw contrast in the prior
  percentile analysis.
- Both contrasts now use a studentized bootstrap. Null exclusion is 5.5% for the raw contrast and
  3.0% for the adjusted contrast at 200 replicates, versus the prior 9.0% and 7.5%.
- The correction is not free: the raw interval is wider and detects the simulated 0.35 effect in 76%
  of replicates, down from the anticonservative 88%. The adjusted contrast detects it in 84.5%.
- The simulation still resamples arms independently and ignores the baseline-transfer correlation.
  It is a correction for small-sample interval coverage, not a calibration result.
- The exercise does not establish power for any real sample size, does not model dropout,
  noncompliance, measurement error, or the actual task distribution, and cannot support an efficacy
  claim.

**Consequence for the product:** the baseline-adjusted contrast is a better exploratory summary than
the raw difference, but neither is a confirmatory test. A human study needs a prespecified primary
model, simulation-based sample-size justification under realistic assumptions, and independent
statistical review.

---

## 4. Verification

```powershell
cd backend
python -m pytest app/tests/test_platform_apit.py -q
```

The APIT suite passes with assertions for null coverage ≥ 0.8, positive detection ≥ 0.6, and the
presence of adjusted estimates. Those thresholds are smoke checks, not acceptance criteria for a
real study.

## 3. Sample-size planning tool (separate from this simulation)

`backend/app/research/power_analysis.py` now computes sample size for a condition x time
within-subject interaction using a noncentral-F model. The alternative is explicit: one cell mean is
shifted by `effect_size_d` total-score standard deviations (total variance fixed at 1), with an
additive subject intercept of variance `rho` and within-cell variance `1 - rho`.

For `d=0.50`, `alpha=0.05`, `power=0.80`, `rho=0.50`, three conditions x three timepoints, and 15%
dropout, the tool returns **65 participants (55 completers; 585 planned sessions)**. The Monte Carlo
checker at n=55 returned 0.807 (95% Monte Carlo interval approximately 0.793–0.821), matching the
analytic 0.801. A null simulation at n=60 returned 0.049.

Power curve for the same alternative (5,000 Monte Carlo replicates, seed 7):

| Participants | Simulated power | 95% Monte Carlo interval |
| ---: | ---: | ---: |
| 23 | 0.389 | 0.376–0.403 |
| 35 | 0.592 | 0.578–0.605 |
| 55 | 0.800 | 0.789–0.811 |
| 65 | 0.867 | 0.858–0.876 |

The analytic calculation matches the simulation at n=55 (0.801 vs 0.800). Analytic-simulation agreement was
also checked for rho = 0.0, 0.3, and 0.7; the values agree within 0.06.

### Two-arm ANCOVA planning

`required_sample_size_two_arm()` covers the design APIT actually uses: two independent arms, a
baseline covariate, and a two-sided test. At `d=0.35` total-score SD, `r=0.50`, `alpha=0.05`,
`power=0.80`, and 15% dropout it returns **97 per arm raw, 115 with dropout, 230 total**. A
2,500-replicate Monte Carlo run returned 0.802 (95% interval 0.787–0.818), and the null returned 0.057.

The simulator now also drops post-baseline outcomes completely at random and analyses complete cases.
At 15% missing, 115 per arm returned **0.794** (95% interval 0.778–0.810) versus 0.858 (0.844–0.871)
with complete data; 97 per arm returned 0.734 (0.716–0.751). This supports the dropout inflation used
in planning, but it models MCAR attrition only. Informative missingness, arm-dependent dropout, and
multiple imputation are not covered, so the 230-participant target is a planning estimate, not a
guarantee.

This does not make the current APIT study powered. Its `simulate_recovery` demonstration shifts
transfer by 0.35 raw score points against a 0.18 transfer-noise SD, an effect roughly 1.5 total SDs,
so its high detection at 8 per arm is a property of that synthetic effect, not evidence that 8 per
arm would detect a conventional `d=0.35` effect. APIT remains an engineering scaffold, not a powered
trial.

The interaction calculation above is not a power calculation for this two-arm design, and both are
conditional on their stated covariance models.
