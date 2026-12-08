# ruff: noqa: E701, E702, I001
"""CGAPUS composite of Scoring V3, advanced General Public Use GPU V2 and legacy V2."""
from __future__ import annotations
import math
from typing import Any
VERSION = "cgapus-v1"
SCORE_MIN, SCORE_MAX = -500.0, 150000.0
DEFAULT_WEIGHTS = {"v3": 1.0, "gpu_v2": 1.0, "legacy_v2": 1.0}
class CGAPUSError(ValueError): pass
def _finite(x: Any, name: str) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(float(x)): raise CGAPUSError(f"{name} must be finite numeric")
    return float(x)
def _normalize(x: float, lo: float, hi: float, name: str) -> float:
    if hi <= lo or not lo <= x <= hi: raise CGAPUSError(f"{name} must be within [{lo}, {hi}]")
    return (x - lo) / (hi - lo)
def calculate_cgapus(*, v3_score: float | None, gpu_v2_score: float | None, legacy_v2_score: float | None,
                     v3_status: str = "valid", gpu_v2_status: str = "valid", legacy_v2_status: str = "valid",
                     weights: dict[str, float] | None = None, calibration_version: str = "provisional-equal-v1",
                     v3_bounds: tuple[float, float] = (-500, 150000), gpu_bounds: tuple[float, float] = (0, 100),
                     legacy_bounds: tuple[float, float] = (-500, 150000)) -> dict[str, Any]:
    values = {"v3": (v3_score, v3_status, v3_bounds), "gpu_v2": (gpu_v2_score, gpu_v2_status, gpu_bounds),
              "legacy_v2": (legacy_v2_score, legacy_v2_status, legacy_bounds)}
    missing = [name for name, (value, status, _) in values.items() if value is None or status != "valid"]
    if missing:
        return {"version": VERSION, "status": "incomplete", "score": None, "normalized": None,
                "missing_components": missing, "calibration_version": calibration_version,
                "reason": "official CGAPUS requires three valid compatible components"}
    w = dict(DEFAULT_WEIGHTS if weights is None else weights)
    if set(w) != set(DEFAULT_WEIGHTS): raise CGAPUSError("weights must define exactly v3, gpu_v2, legacy_v2")
    for key, value in w.items():
        w[key] = _finite(value, f"weight {key}")
        if w[key] < 0: raise CGAPUSError(f"weight {key} cannot be negative")
    total = sum(w.values())
    if total <= 0: raise CGAPUSError("at least one composite weight must be positive")
    normalized = {name: _normalize(_finite(value, name), float(bounds[0]), float(bounds[1]), name)
                  for name, (value, _, bounds) in values.items()}
    if any(w[name] > 0 and normalized[name] == 0 for name in w): composite = 0.0
    else: composite = math.exp(sum((w[name] / total) * math.log(normalized[name]) for name in w if w[name] > 0))
    score = min(SCORE_MAX, max(SCORE_MIN, SCORE_MIN + (SCORE_MAX - SCORE_MIN) * composite))
    return {"version": VERSION, "status": "valid", "score": score, "normalized": composite,
            "normalized_components": normalized, "weights": {name: w[name] / total for name in w},
            "calibration_version": calibration_version, "bounds": {"min": SCORE_MIN, "max": SCORE_MAX},
            "zero_policy": "any positively weighted zero component yields normalized CGAPUS zero",
            "components": {"v3": {"raw": float(v3_score), "version": "v3"},
                           "gpu_v2": {"raw": float(gpu_v2_score), "version": "gpu-v2"},
                           "legacy_v2": {"raw": float(legacy_v2_score), "version": "v2"}}}
