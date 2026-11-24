# CRT target-scale compute runbook

**Status:** blocked; not executed. This runbook is for a future GPU pod or institutional cluster.
It does not authorize human data collection and does not upgrade any claim.

Use this with [CRT_STAGE0J_PROTOCOL.md](../research/CRT_STAGE0J_PROTOCOL.md), the
[Stage 0J module](../../analysis/crt/target_scale.py), and the
[blocked placeholder artifact](../../results/crt/CRT_STAGE0J_TARGET_SCALE.json).

## 1. What must run

| Arm | Models | Replicates | Purpose |
|---|---|---:|---|
| NUTS SBC | `M0`, `M2`, `M4`, `M6`, `M7` | 50 per model | posterior calibration |
| Recovery | `M0`, `M2`, `M4`, `M6`, `M7` | 20 per model | model discrimination |

Target design: 432 analysed participants, 240 trials, two occasions. One chain, 1,000 warmup,
1,000 draws per SBC fit. Recovery is BIC-based unless the module is extended; do not describe it as
NUTS marginal-likelihood recovery.

The total is 250 NUTS fits plus 100 recovery fits. A single fit can be large; **benchmark one model
before scaling**. Do not start 250 fits on an unmeasured configuration.

## 2. Hardware and environment

- Preferred: one 80 GB H100 (or A100 80 GB) with CUDA 12.
- A 40 GB card may work only if the benchmark shows no OOM; do not assume it.
- CPU-only is not a target-scale path for this design.
- Python 3.12; install backend with `.[dev,science,neural]`.
- Install a CUDA-matched JAX build (for example `pip install "jax[cuda12]"`), then verify
  `python -c "import jax; print(jax.devices())"`.
- Confirm `numpyro_available()` is true; otherwise the run returns `CRT_STAGE0J_BLOCKED`.

No participant data, secrets, or database are needed. Use an ephemeral pod and upload only the
repository, logs, and the synthetic artifact.

## 3. Preflight

```bash
# from the repository root
python -c "import jax, numpyro; print(jax.devices()); print(numpyro.__version__)"
python -c "from analysis.crt.numpyro_model import numpyro_available; print(numpyro_available())"
python -m analysis.crt.target_scale --smoke --check
```

`--smoke` is a wiring check. It cannot be used as calibration evidence.

## 4. One-model benchmark

Run a reduced SBC for one model and record wall time, peak memory, divergences, and Rhat/ESS if
available. Keep the command and JSON output in the pod log.

```bash
python - <<'PY'
import json, time
from analysis.crt.numpyro_model import NutsSbcConfig, run_nuts_sbc

cfg = NutsSbcConfig(n_participants=32, n_trials=40, n_sbc=2, warmup=100, draws=100)
t0 = time.time()
out = run_nuts_sbc("M6", cfg)
out["wall_seconds"] = round(time.time() - t0, 3)
print(json.dumps(out, indent=2, default=str))
PY
```

Do not extrapolate linearly without checking memory. If one fit exceeds the pod budget or
divergences are non-zero, stop and report; do not silently reduce the target design.

## 5. Target run

```bash
python -m analysis.crt.target_scale \
  --target --confirm-compute \
  --write --out results/crt/CRT_STAGE0J_TARGET_SCALE.json \
  2>&1 | tee stage0j-target.log
```

`--target` is intentionally guarded by `--confirm-compute`. Do not add the flag to CI.

## 6. Stop rules

- OOM or host memory pressure: stop; record the configuration.
- Divergences in the benchmark: stop; reparameterize or increase warmup, then re-benchmark.
- Any threshold change after seeing results: forbidden. A failure is reported, not tuned away.
- More than the approved compute budget: stop with a partial log; do not shrink the design silently.
- NumPyro/JAX unavailable: leave the artifact `BLOCKED`.

## 7. After the run

1. Inspect the artifact decision: `PASS`, `REVIEW`, or `BLOCKED`.
2. Commit the artifact and log SHA; do not hand-edit metrics.
3. Regenerate the ledger and `PROGRAM_STATUS.md`.
4. If `REVIEW`, record the failing model/parameter and the next design change; do not recruit.
5. If `PASS`, proceed to calibration N=80, ethics, and registration; a PASS is simulation evidence,
   not human evidence.
6. Update `KNOWN_ISSUES.md` and `SESSION_LOG.md`.

## 8. Cost log template

| Item | Value |
|---|---|
| GPU type / count | |
| Wall time per SBC fit | |
| Peak GPU memory | |
| Total wall time | |
| Divergences | |
| Estimated cost | |
| Artifact SHA-256 | |

A cost estimate without a measured benchmark is not a budget.
