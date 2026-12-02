"""Bounded descriptive checks for imported sensor-replay windows.

These checks summarise what is present in an already-recorded feature bundle. They do not
detect physiological artifacts, correct signals, or establish measurement validity.
"""
from __future__ import annotations

import math
import statistics
from typing import Any


def _median(values: list[float]) -> float:
    return statistics.median(values) if values else 0.0


def assess_replay_windows(
    windows: list[dict[str, Any]], minimum_quality: float = 0.5
) -> dict[str, Any]:
    """Describe feature spread, flat channels, and low-quality windows."""
    if not windows:
        raise ValueError("at least one window is required")
    feature_names = sorted({name for window in windows for name in window["features"]})
    features: dict[str, dict[str, Any]] = {}
    outlier_windows: set[int] = set()
    flags: list[str] = []
    for name in feature_names:
        values = [
            float(window["features"][name])
            for window in windows
            if name in window["features"]
        ]
        if not all(math.isfinite(value) for value in values):
            raise ValueError(f"feature {name} contains a non-finite value")
        median_value = _median(values)
        deviations = [abs(value - median_value) for value in values]
        mad = _median(deviations)
        spread = statistics.pstdev(values) if len(values) > 1 else 0.0
        outliers = 0
        if mad > 0:
            for index, window in enumerate(windows):
                value = window["features"].get(name)
                if value is not None and abs(float(value) - median_value) > 3.5 * mad:
                    outlier_windows.add(index)
                    outliers += 1
        if spread == 0.0:
            flags.append(f"flat_feature:{name}")
        if outliers:
            flags.append(f"robust_outliers:{name}")
        features[name] = {
            "windows": len(values),
            "mean": round(statistics.fmean(values), 4),
            "sd": round(spread, 4),
            "min": round(min(values), 4),
            "max": round(max(values), 4),
            "robust_outliers": outliers,
            "flat": spread == 0.0,
        }
    qualities = [float(window.get("quality", 1.0)) for window in windows]
    usable = [quality for quality in qualities if quality >= minimum_quality]
    usable_fraction = len(usable) / len(qualities)
    if usable_fraction < 0.8:
        flags.append("low_usable_fraction")
    if min(qualities) == 0.0:
        flags.append("zero_quality_window")
    durations = [
        float(window["end_s"]) - float(window["start_s"]) for window in windows
    ]
    return {
        "schema_version": "imagina-replay-quality-v1",
        "windows": len(windows),
        "features": features,
        "mean_quality": round(statistics.fmean(qualities), 4),
        "min_quality": round(min(qualities), 4),
        "usable_fraction": round(usable_fraction, 4),
        "outlier_windows": len(outlier_windows),
        "mean_window_seconds": round(statistics.fmean(durations), 4),
        "flags": flags,
        "note": (
            "Descriptive only. Flat or outlying values may be valid physiology. No artifact "
            "correction, feature validation, or device attestation is performed."
        ),
    }
