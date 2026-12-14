from __future__ import annotations

import math

import numpy as np
from scipy.stats import f as f_distribution
from scipy.stats import ncf, norm, ttest_ind
from scipy.stats import t as t_distribution

EFFECT_DEFINITION = (
    "one cell mean is shifted by effect_size_d total-score standard deviations "
    "(total variance fixed at 1; within-cell variance 1-rho); the remaining cells are unchanged"
)


def required_sample_size(
    effect_size_d: float = 0.50,
    alpha: float = 0.05,
    power: float = 0.80,
    n_conditions: int = 3,
    n_timepoints: int = 3,
    rho: float = 0.50,
    dropout_rate: float = 0.15,
) -> dict:
    """Analytic sample size for a condition x time interaction in a within-subject design.

    The alternative shifts one cell mean by ``effect_size_d`` total-score standard
    deviations. The test is the interaction F test with
    ``df1 = (n_conditions - 1) * (n_timepoints - 1)`` and
    ``df2 = (n - 1) * df1``. Noncentrality is derived from the exact interaction
    sum of squares for that alternative and the within-cell variance ``1 - rho``.

    This is an analytic approximation for the stated generative model, not a
    substitute for simulation under a different covariance structure. Use
    :func:`simulate_power` to check the operating characteristic of a specific
    design before preregistration.
    """
    _validate_design(effect_size_d, alpha, power, n_conditions, n_timepoints, rho, dropout_rate)
    df1 = (n_conditions - 1) * (n_timepoints - 1)
    effect_ss_per_subject = effect_size_d**2 * df1 / (n_conditions * n_timepoints)
    noncentrality_per_n = effect_ss_per_subject / (1.0 - rho)
    n_raw = None
    achieved = 0.0
    for n in range(2, 10_001):
        df2 = (n - 1) * df1
        noncentrality = n * noncentrality_per_n
        achieved = float(
            1.0
            - ncf.cdf(
                f_distribution.ppf(1.0 - alpha, df1, df2),
                df1,
                df2,
                noncentrality,
            )
        )
        if achieved >= power:
            n_raw = n
            break
    if n_raw is None:
        raise ValueError("required sample size exceeds 10,000 for this design")

    n_with_dropout = math.ceil(n_raw / (1.0 - dropout_rate))
    return {
        "effect_size_d": effect_size_d,
        "alpha": alpha,
        "power": power,
        "achieved_power_raw": achieved,
        "n_conditions": n_conditions,
        "n_timepoints": n_timepoints,
        "assumed_correlation_rho": rho,
        "dropout_rate": dropout_rate,
        "df_interaction": df1,
        "effect_ss_per_subject": effect_ss_per_subject,
        "noncentrality_per_n": noncentrality_per_n,
        "n_per_sequence_raw": n_raw,
        "n_per_sequence_with_dropout": n_with_dropout,
        "total_participants": n_with_dropout,
        "total_sessions": n_with_dropout * n_conditions * n_timepoints,
        "method": "noncentral_f_single_cell_interaction",
        "effect_definition": EFFECT_DEFINITION,
        "assumption": (
            "additive subject intercept with variance rho; within-cell variance 1-rho; "
            "sphericity holds; no missing cells before dropout"
        ),
        "note": (
            "Analytic power for the stated alternative and covariance model. Check with "
            "simulate_power before using a new design in a preregistration."
        ),
    }


def simulate_power(
    n: int,
    effect_size_d: float = 0.50,
    alpha: float = 0.05,
    rho: float = 0.50,
    n_conditions: int = 3,
    n_timepoints: int = 3,
    reps: int = 2_000,
    seed: int = 20261203,
) -> dict:
    """Monte Carlo power for the same one-cell interaction alternative.

    The generated data are ``subject_intercept + within_cell_noise + cell_effect``.
    The interaction F test uses the condition, time, subject x condition,
    subject x time, and triple-interaction sums of squares, so the error stratum
    is the subject x condition x time interaction.
    """
    _validate_design(effect_size_d, alpha, 0.5, n_conditions, n_timepoints, rho, 0.0)
    if n < 2:
        raise ValueError("n must be at least 2")
    if not 100 <= reps <= 20_000:
        raise ValueError("reps must be between 100 and 20000")

    rng = np.random.default_rng(seed)
    subject = rng.normal(0.0, math.sqrt(rho), size=(reps, n, 1, 1))
    noise = rng.normal(0.0, math.sqrt(1.0 - rho), size=(reps, n, n_conditions, n_timepoints))
    scores = subject + noise
    scores[:, :, 0, 0] += effect_size_d

    cell = scores.mean(axis=1)
    grand = cell.mean(axis=(1, 2), keepdims=True)
    condition_mean = cell.mean(axis=2, keepdims=True)
    time_mean = cell.mean(axis=1, keepdims=True)
    subject_mean = scores.mean(axis=(2, 3), keepdims=True)
    interaction = cell - condition_mean - time_mean + grand
    ss_interaction = n * (interaction**2).sum(axis=(1, 2))
    ss_within = ((scores - subject_mean) ** 2).sum(axis=(1, 2, 3))
    ss_condition = n * n_timepoints * ((condition_mean - grand) ** 2).sum(axis=(1, 2))
    ss_time = n * n_conditions * ((time_mean - grand) ** 2).sum(axis=(1, 2))
    subject_condition = (
        scores.mean(axis=3, keepdims=True)
        - subject_mean
        - condition_mean[:, None, :, :]
        + grand[:, None, :, :]
    )
    ss_subject_condition = n_timepoints * (subject_condition**2).sum(axis=(1, 2, 3))
    subject_time = (
        scores.mean(axis=2, keepdims=True)
        - subject_mean
        - time_mean[:, None, :, :]
        + grand[:, None, :, :]
    )
    ss_subject_time = n_conditions * (subject_time**2).sum(axis=(1, 2, 3))
    ss_error = np.maximum(
        ss_within - ss_condition - ss_time - ss_interaction - ss_subject_condition - ss_subject_time,
        0.0,
    )
    df1 = (n_conditions - 1) * (n_timepoints - 1)
    df2 = (n - 1) * df1
    f_statistic = (ss_interaction / df1) / (ss_error / df2)
    rejected = f_statistic > f_distribution.ppf(1.0 - alpha, df1, df2)
    observed = float(rejected.mean())
    standard_error = math.sqrt(observed * (1.0 - observed) / reps)
    return {
        "n": n,
        "effect_size_d": effect_size_d,
        "alpha": alpha,
        "assumed_correlation_rho": rho,
        "n_conditions": n_conditions,
        "n_timepoints": n_timepoints,
        "reps": reps,
        "seed": seed,
        "power": observed,
        "monte_carlo_se": standard_error,
        "ci95_low": max(0.0, observed - 1.96 * standard_error),
        "ci95_high": min(1.0, observed + 1.96 * standard_error),
        "df_interaction": df1,
        "df_error": df2,
        "effect_definition": EFFECT_DEFINITION,
        "method": "monte_carlo_interaction_ftest",
    }


def required_sample_size_two_arm(
    effect_size_d: float = 0.35,
    alpha: float = 0.05,
    power: float = 0.80,
    baseline_outcome_r: float = 0.50,
    dropout_rate: float = 0.15,
) -> dict:
    """Sample size for a two-arm parallel trial with baseline adjustment.

    ``effect_size_d`` is the difference in total-score standard deviations. The
    baseline-outcome correlation reduces the residual variance by ``1 - r**2``.
    Allocation is 1:1 and the test is two-sided.
    """
    if effect_size_d <= 0:
        raise ValueError("effect_size_d must be positive")
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be in (0, 1)")
    if not 0.0 < power < 1.0:
        raise ValueError("power must be in (0, 1)")
    if not 0.0 <= baseline_outcome_r < 1.0:
        raise ValueError("baseline_outcome_r must be in [0, 1)")
    if not 0.0 <= dropout_rate < 1.0:
        raise ValueError("dropout_rate must be in [0, 1)")

    z_alpha = norm.ppf(1.0 - alpha / 2.0)
    z_beta = norm.ppf(power)
    variance_factor = 1.0 - baseline_outcome_r**2
    n_raw = math.ceil(2.0 * (z_alpha + z_beta) ** 2 * variance_factor / effect_size_d**2)
    n_with_dropout = math.ceil(n_raw / (1.0 - dropout_rate))
    return {
        "effect_size_d": effect_size_d,
        "alpha": alpha,
        "power": power,
        "baseline_outcome_r": baseline_outcome_r,
        "dropout_rate": dropout_rate,
        "variance_factor": variance_factor,
        "n_per_arm_raw": n_raw,
        "n_per_arm_with_dropout": n_with_dropout,
        "total_participants": n_with_dropout * 2,
        "allocation": "1:1",
        "method": "ancova_two_arm_normal_approximation",
        "effect_definition": "difference between arm means in total-score standard deviations",
        "note": (
            "Two-sided normal approximation for a two-arm ANCOVA with one baseline covariate. "
            "Not a replacement for simulation under missingness or clustering."
        ),
    }


def simulate_power_two_arm(
    n_per_arm: int,
    effect_size_d: float = 0.35,
    alpha: float = 0.05,
    baseline_outcome_r: float = 0.50,
    reps: int = 2_000,
    seed: int = 20261203,
    missing_rate: float = 0.0,
) -> dict:
    """Monte Carlo power for the two-arm ANCOVA alternative.

    ``missing_rate`` drops post-baseline outcomes completely at random and analyses
    complete cases only; it is not an imputation model.
    """
    if n_per_arm < 2:
        raise ValueError("n_per_arm must be at least 2")
    if effect_size_d <= 0:
        raise ValueError("effect_size_d must be positive")
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be in (0, 1)")
    if not 0.0 <= baseline_outcome_r < 1.0:
        raise ValueError("baseline_outcome_r must be in [0, 1)")
    if not 100 <= reps <= 20_000:
        raise ValueError("reps must be between 100 and 20000")
    if not 0.0 <= missing_rate < 1.0:
        raise ValueError("missing_rate must be in [0, 1)")

    rng = np.random.default_rng(seed)
    total = n_per_arm * 2
    baseline = rng.normal(0.0, 1.0, size=(reps, total))
    outcome = (
        baseline_outcome_r * baseline
        + np.sqrt(1.0 - baseline_outcome_r**2) * rng.normal(0.0, 1.0, size=(reps, total))
    )
    outcome[:, n_per_arm:] += effect_size_d
    baseline_centered = baseline - baseline.mean(axis=1, keepdims=True)
    outcome_centered = outcome - outcome.mean(axis=1, keepdims=True)
    beta = (baseline_centered * outcome_centered).sum(axis=1, keepdims=True) / (
        baseline_centered**2
    ).sum(axis=1, keepdims=True)
    residual = outcome_centered - beta * baseline_centered
    if missing_rate == 0.0:
        _, p_value = ttest_ind(
            residual[:, :n_per_arm],
            residual[:, n_per_arm:],
            axis=1,
            equal_var=True,
        )
    else:
        observed_mask = rng.random((reps, total)) >= missing_rate
        masked = np.where(observed_mask, residual, np.nan)
        first = masked[:, :n_per_arm]
        second = masked[:, n_per_arm:]
        n_first = np.sum(~np.isnan(first), axis=1).astype(float)
        n_second = np.sum(~np.isnan(second), axis=1).astype(float)
        sum_first = np.nansum(first, axis=1)
        sum_second = np.nansum(second, axis=1)
        mean_first = np.divide(sum_first, n_first, out=np.zeros_like(sum_first), where=n_first > 0)
        mean_second = np.divide(sum_second, n_second, out=np.zeros_like(sum_second), where=n_second > 0)
        ss_first = np.nansum((first - mean_first[:, None]) ** 2, axis=1)
        ss_second = np.nansum((second - mean_second[:, None]) ** 2, axis=1)
        df_error = np.maximum(n_first + n_second - 2.0, 1.0)
        pooled = (ss_first + ss_second) / df_error
        standard_error = np.sqrt(pooled * (1.0 / n_first + 1.0 / n_second))
        difference = mean_second - mean_first
        statistic = np.divide(
            difference,
            standard_error,
            out=np.zeros_like(difference),
            where=standard_error > 0,
        )
        p_value = 2.0 * t_distribution.sf(np.abs(statistic), df_error)
        p_value = np.where((n_first >= 2.0) & (n_second >= 2.0) & (standard_error > 0), p_value, 1.0)
    rejected = p_value < alpha
    observed = float(rejected.mean())
    standard_error = math.sqrt(observed * (1.0 - observed) / reps)
    return {
        "n_per_arm": n_per_arm,
        "effect_size_d": effect_size_d,
        "alpha": alpha,
        "baseline_outcome_r": baseline_outcome_r,
        "reps": reps,
        "seed": seed,
        "power": observed,
        "monte_carlo_se": standard_error,
        "ci95_low": max(0.0, observed - 1.96 * standard_error),
        "ci95_high": min(1.0, observed + 1.96 * standard_error),
        "method": "monte_carlo_two_arm_ancova",
        "analysis": "complete_case_mcar" if missing_rate > 0 else "complete_case",
        "missing_rate": missing_rate,
        "effect_definition": "difference between arm means in total-score standard deviations",
    }


def _validate_design(
    effect_size_d: float,
    alpha: float,
    power: float,
    n_conditions: int,
    n_timepoints: int,
    rho: float,
    dropout_rate: float,
) -> None:
    if effect_size_d <= 0:
        raise ValueError("effect_size_d must be positive")
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be in (0, 1)")
    if not 0.0 < power < 1.0:
        raise ValueError("power must be in (0, 1)")
    if n_conditions < 2 or n_timepoints < 2:
        raise ValueError("n_conditions and n_timepoints must be at least 2")
    if not 0.0 <= rho < 1.0:
        raise ValueError("rho must be in [0, 1)")
    if not 0.0 <= dropout_rate < 1.0:
        raise ValueError("dropout_rate must be in [0, 1)")


def sensitivity_table(
    n_values: list[int] | None = None,
    effect_sizes: list[float] | None = None,
) -> list[dict]:
    if n_values is None:
        n_values = [12, 18, 24, 30, 36]
    if effect_sizes is None:
        effect_sizes = [0.30, 0.40, 0.50, 0.60, 0.80]

    results = []
    for n in n_values:
        for d in effect_sizes:
            info = required_sample_size(effect_size_d=d)
            results.append({
                "n_target": n,
                "effect_size_d": d,
                "n_required": info["n_per_sequence_with_dropout"],
                "sufficient": n >= info["n_per_sequence_with_dropout"],
            })
    return results
