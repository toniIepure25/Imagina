import pytest

from app.research.analysis_pipeline import (
    aggregate_by_condition,
    compute_cohens_d,
    compute_condition_means_by_session,
    lmm_specification,
    validate_iqi_pid_relationship,
)
from app.research.power_analysis import (
    required_sample_size,
    required_sample_size_two_arm,
    sensitivity_table,
    simulate_power,
    simulate_power_two_arm,
)
from app.research.synthetic_data import (
    export_to_csv_rows,
    generate_synthetic_dataset,
)


class TestPowerAnalysis:
    def test_medium_effect_reasonable_n(self):
        result = required_sample_size(effect_size_d=0.50, power=0.80)
        assert result["n_per_sequence_with_dropout"] > 0
        assert result["n_per_sequence_with_dropout"] <= 100

    def test_larger_effect_needs_fewer(self):
        r_small = required_sample_size(effect_size_d=0.30)
        r_large = required_sample_size(effect_size_d=0.80)
        assert r_large["n_per_sequence_with_dropout"] < r_small["n_per_sequence_with_dropout"]

    def test_higher_power_needs_more(self):
        r_80 = required_sample_size(power=0.80)
        r_95 = required_sample_size(power=0.95)
        assert r_95["n_per_sequence_with_dropout"] >= r_80["n_per_sequence_with_dropout"]

    def test_dropout_increases_n(self):
        r_no_drop = required_sample_size(dropout_rate=0.0)
        r_drop = required_sample_size(dropout_rate=0.20)
        assert r_drop["n_per_sequence_with_dropout"] >= r_no_drop["n_per_sequence_with_dropout"]

    def test_output_fields(self):
        result = required_sample_size()
        assert "total_participants" in result
        assert "total_sessions" in result
        assert "method" in result
        assert "note" in result

    def test_sensitivity_table(self):
        table = sensitivity_table(n_values=[12, 24], effect_sizes=[0.40, 0.60])
        assert len(table) == 4
        for row in table:
            assert "n_target" in row
            assert "sufficient" in row
            assert isinstance(row["sufficient"], bool)

    def test_default_medium_effect_matches_validated_calculation(self):
        result = required_sample_size(effect_size_d=0.50, power=0.80)
        assert result["n_per_sequence_raw"] == 55
        assert result["n_per_sequence_with_dropout"] == 65
        assert result["total_sessions"] == 585
        assert result["effect_definition"].startswith("one cell mean")

    def test_analytic_power_matches_monte_carlo(self):
        result = required_sample_size(effect_size_d=0.50, power=0.80)
        simulated = simulate_power(
            n=result["n_per_sequence_raw"],
            effect_size_d=0.50,
            reps=3_000,
            seed=11,
        )
        assert abs(simulated["power"] - result["achieved_power_raw"]) < 0.05

    def test_null_simulation_is_calibrated(self):
        simulated = simulate_power(n=60, effect_size_d=1e-9, reps=3_000, seed=12)
        assert 0.025 < simulated["power"] < 0.075

    def test_simulation_is_deterministic(self):
        first = simulate_power(n=40, reps=500, seed=99)
        second = simulate_power(n=40, reps=500, seed=99)
        assert first["power"] == second["power"]

    def test_simulation_rejects_invalid_inputs(self):
        try:
            simulate_power(n=20, reps=50)
        except ValueError as exc:
            assert "reps" in str(exc)
        else:
            raise AssertionError("expected ValueError for reps below 100")


@pytest.mark.parametrize("rho", [0.0, 0.3, 0.7])
def test_analytic_power_matches_simulation_across_rho(rho):
    result = required_sample_size(effect_size_d=0.50, power=0.80, rho=rho)
    simulated = simulate_power(
        n=result["n_per_sequence_raw"],
        effect_size_d=0.50,
        rho=rho,
        reps=2_500,
        seed=17,
    )
    assert abs(simulated["power"] - result["achieved_power_raw"]) < 0.06


class TestSyntheticData:
    def test_generates_correct_structure(self):
        ds = generate_synthetic_dataset(n_participants=6, seed=42)
        assert "metadata" in ds
        assert "participants" in ds
        assert "trials" in ds
        assert len(ds["participants"]) == 6

    def test_trial_count(self):
        ds = generate_synthetic_dataset(
            n_participants=4,
            n_sessions_per_condition=2,
            trials_per_session=3,
        )
        expected = 4 * 3 * 2 * 3
        assert len(ds["trials"]) == expected

    def test_deterministic(self):
        ds1 = generate_synthetic_dataset(n_participants=4, seed=123)
        ds2 = generate_synthetic_dataset(n_participants=4, seed=123)
        assert ds1["trials"] == ds2["trials"]
        assert ds1["participants"] == ds2["participants"]

    def test_different_seeds_differ(self):
        ds1 = generate_synthetic_dataset(n_participants=4, seed=1)
        ds2 = generate_synthetic_dataset(n_participants=4, seed=2)
        assert ds1["trials"] != ds2["trials"]

    def test_vividness_in_range(self):
        ds = generate_synthetic_dataset(n_participants=10, seed=42)
        for t in ds["trials"]:
            assert 1 <= t["vividness"] <= 7
            assert 1 <= t["confidence"] <= 7
            assert 0.0 <= t["iqi"] <= 1.0
            assert 0.0 <= t["pid"] <= 1.0

    def test_adaptive_shows_improvement(self):
        ds = generate_synthetic_dataset(n_participants=30, seed=42)
        adaptive = [t for t in ds["trials"] if t["condition"] == "adaptive"]
        early = [t["vividness"] for t in adaptive if t["session_index"] == 0]
        late = [t["vividness"] for t in adaptive if t["session_index"] == 2]
        assert sum(late) / len(late) > sum(early) / len(early)

    def test_vviq_scores_in_range(self):
        ds = generate_synthetic_dataset(n_participants=10, seed=42)
        for p in ds["participants"]:
            assert 16 <= p["pre_vviq2"] <= 80
            assert 16 <= p["post_vviq2"] <= 80

    def test_export_csv_rows(self):
        ds = generate_synthetic_dataset(n_participants=4, seed=42)
        participants, trials = export_to_csv_rows(ds)
        assert len(participants) == 4
        assert len(trials) > 0


class TestAnalysisPipeline:
    def _make_dataset(self):
        return generate_synthetic_dataset(n_participants=12, seed=42)

    def test_aggregate_by_condition(self):
        ds = self._make_dataset()
        agg = aggregate_by_condition(ds["trials"])
        assert "adaptive" in agg
        assert "fixed" in agg
        assert "yoked" in agg
        for cond in agg.values():
            assert cond["n_trials"] > 0
            assert cond["n_participants"] > 0
            assert "vividness" in cond
            assert "iqi" in cond

    def test_condition_means_by_session(self):
        ds = self._make_dataset()
        means = compute_condition_means_by_session(ds["trials"])
        assert len(means) > 0
        for row in means:
            assert "participant_id" in row
            assert "condition" in row
            assert "session_index" in row
            assert "mean_vividness" in row

    def test_cohens_d_nonzero(self):
        g1 = [4.0, 5.0, 4.5, 5.5, 4.0]
        g2 = [3.0, 3.5, 3.0, 4.0, 3.5]
        d = compute_cohens_d(g1, g2)
        assert d > 0

    def test_cohens_d_zero_for_identical(self):
        g = [4.0, 4.0, 4.0, 4.0]
        d = compute_cohens_d(g, g)
        assert d == 0.0

    def test_iqi_pid_inverse_relationship(self):
        ds = self._make_dataset()
        result = validate_iqi_pid_relationship(ds["trials"])
        assert "pearson_r" in result
        assert result["expected_negative"] is True
        assert result["n_trials"] > 0

    def test_lmm_specification(self):
        spec = lmm_specification()
        assert spec["model_family"] == "Linear Mixed-Effects Model (LMM)"
        assert len(spec["dependent_variables"]) >= 3
        assert len(spec["fixed_effects"]) >= 3
        assert len(spec["random_effects"]) >= 1
        assert len(spec["contrasts"]) >= 3


def test_two_arm_ancova_power_matches_simulation():
    result = required_sample_size_two_arm(
        effect_size_d=0.35,
        power=0.80,
        baseline_outcome_r=0.50,
        dropout_rate=0.15,
    )
    assert result["n_per_arm_raw"] == 97
    assert result["n_per_arm_with_dropout"] == 115
    assert result["total_participants"] == 230
    simulated = simulate_power_two_arm(
        n_per_arm=result["n_per_arm_raw"],
        effect_size_d=0.35,
        reps=2_500,
        seed=19,
    )
    assert abs(simulated["power"] - result["power"]) < 0.05


def test_two_arm_missingness_reduces_power_and_dropout_inflation_compensates():
    complete = simulate_power_two_arm(n_per_arm=115, effect_size_d=0.35, reps=2_500, seed=19)
    missing = simulate_power_two_arm(
        n_per_arm=115,
        effect_size_d=0.35,
        reps=2_500,
        seed=19,
        missing_rate=0.15,
    )
    assert missing["analysis"] == "complete_case_mcar"
    assert missing["power"] < complete["power"]
    assert 0.76 < missing["power"] < 0.83
    assert abs(missing["power"] - 0.80) < 0.05


def test_two_arm_null_is_calibrated():
    simulated = simulate_power_two_arm(n_per_arm=97, effect_size_d=1e-9, reps=2_500, seed=23)
    assert 0.025 < simulated["power"] < 0.075


def test_two_arm_missingness_null_is_calibrated():
    simulated = simulate_power_two_arm(
        n_per_arm=97,
        effect_size_d=1e-9,
        reps=2_500,
        seed=23,
        missing_rate=0.15,
    )
    assert 0.025 < simulated["power"] < 0.075


def test_two_arm_rejects_invalid_inputs():
    try:
        required_sample_size_two_arm(baseline_outcome_r=1.0)
    except ValueError as exc:
        assert "baseline_outcome_r" in str(exc)
    else:
        raise AssertionError("expected ValueError for a perfect baseline correlation")
    try:
        simulate_power_two_arm(n_per_arm=97, missing_rate=1.0)
    except ValueError as exc:
        assert "missing_rate" in str(exc)
    else:
        raise AssertionError("expected ValueError for a fully missing outcome")
