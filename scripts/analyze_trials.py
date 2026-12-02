"""Summarize an exported IMAGINA behavioural trial CSV.

Usage:
    python scripts/analyze_trials.py trials.csv
    python scripts/analyze_trials.py trials.csv --format markdown --out summary.md

The report is descriptive: per-dimension means with percentile bootstrap
intervals, data-quality counts, and warnings. It makes no hypothesis test,
causal claim, or claim of generalized imagination improvement.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.platform.trial_analysis import (  # noqa: E402
    load_trials_csv,
    render_markdown,
    summarize_trials,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_path", type=Path)
    parser.add_argument("--bootstrap", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=20261127)
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    try:
        rows = load_trials_csv(args.csv_path)
        report = summarize_trials(rows, bootstrap_samples=args.bootstrap, seed=args.seed)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    report["generated_at"] = datetime.now(timezone.utc).isoformat()
    report["source"] = args.csv_path.name
    if args.format == "markdown":
        text = render_markdown(report)
    else:
        text = json.dumps(report, indent=2, sort_keys=True) + "\n"

    if args.out:
        args.out.write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
