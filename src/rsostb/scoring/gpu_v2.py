# ruff: noqa: E701, E702, I001
"""Advanced General Public Use Score V2; separate from physical graphics benchmarks.

S = S_max * clip(G**alpha * H_Q**beta * H_C**delta * (1-P)**eta, 0, 1)
"""
from __future__ import annotations
import math
from typing import Any

VERSION = "gpu-v2"
PROFILE_GENERAL_PUBLIC_USE, PROFILE_PHYSICAL_GPU = "general_public_use", "physical_gpu"


class GPUScoreError(ValueError):
    pass


def _number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise GPUScoreError(f"{name} must be finite numeric")
    return float(value)


def _unit(value: Any, name: str) -> float:
    x = _number(value, name)
    if not 0 <= x <= 1:
        raise GPUScoreError(f"{name} must be in [0, 1]")
    return x


def normalize_metric(value: float, baseline: float, *, direction: str = "higher", tau: float = 1.0) -> float:
    x, b, sensitivity = _number(value, "metric value"), _number(baseline, "metric baseline"), _number(tau, "metric tau")
    if x <= 0 or b <= 0 or sensitivity <= 0:
        raise GPUScoreError("ratio metrics/baselines and tau must be positive")
    if direction not in ("higher", "lower"):
        raise GPUScoreError("direction must be higher or lower")
    z = (1 if direction == "higher" else -1) * (math.log(x) - math.log(b))
    return 0.5 * (1 + math.tanh(z / sensitivity))


def score_gpu_v2(metrics: dict[str, dict[str, Any]], *, profile: str = PROFILE_GENERAL_PUBLIC_USE,
                 quality: float, quality_floor: float = 0.05, metric_exponent: float = 1.0,
                 quality_exponent: float = 1.0, quality_shape_exponent: float = 1.0,
                 coverage_exponent: float = 1.0, confidence_exponent: float = 1.0,
                 uncertainty: float | None = None, uncertainty_lambda: float = 1.0,
                 reliability_penalty: float = 0.0, reliability_exponent: float = 1.0,
                 max_score: float = 100.0, epsilon: float = 1e-12) -> dict[str, Any]:
    """Score measurable public-use performance; unavailable metrics reduce coverage."""
    if profile not in (PROFILE_GENERAL_PUBLIC_USE, PROFILE_PHYSICAL_GPU):
        raise GPUScoreError(f"unknown profile {profile!r}")
    q = _unit(quality, "quality")
    floor = _number(quality_floor, "quality_floor")
    alpha = _number(metric_exponent, "metric_exponent")
    beta = _number(quality_exponent, "quality_exponent")
    gamma = _number(quality_shape_exponent, "quality_shape_exponent")
    rho = _number(coverage_exponent, "coverage_exponent")
    delta = _number(confidence_exponent, "confidence_exponent")
    lam = _number(uncertainty_lambda, "uncertainty_lambda")
    eta = _number(reliability_exponent, "reliability_exponent")
    penalty = _unit(reliability_penalty, "reliability_penalty")
    cap, eps = _number(max_score, "max_score"), _number(epsilon, "epsilon")
    if not 0 < floor <= 1 or min(alpha, beta, gamma, rho, delta, lam, eta) < 0 or cap <= 0 or eps <= 0:
        raise GPUScoreError("invalid bounds or exponents")
    if uncertainty is not None:
        uncertainty = _unit(uncertainty, "uncertainty")

    total_weight = valid_weight = weighted_logs = 0.0
    detail = {}
    for name, spec in metrics.items():
        if not isinstance(spec, dict):
            raise GPUScoreError(f"metric {name} must be an object")
        weight = _number(spec.get("weight", 1), f"{name}.weight")
        if weight < 0:
            raise GPUScoreError(f"{name}.weight cannot be negative")
        total_weight += weight
        if weight == 0 or spec.get("value") is None:
            detail[name] = {"status": "unavailable", "weight": weight, "utility": None,
                            "value": spec.get("value"), "baseline": spec.get("baseline")}
            continue
        utility = normalize_metric(spec["value"], spec.get("baseline"),
                                   direction=spec.get("direction", "higher"), tau=spec.get("tau", 1))
        valid_weight += weight
        weighted_logs += weight * math.log(max(eps, utility))
        detail[name] = {"status": "valid", "weight": weight, "utility": utility,
                        "value": float(spec["value"]), "baseline": float(spec["baseline"]),
                        "direction": spec.get("direction", "higher"), "tau": float(spec.get("tau", 1))}
    if total_weight <= 0 or valid_weight <= 0:
        return {"version": VERSION, "profile": profile, "status": "unavailable", "score": None,
                "reason": "no valid positive-weight metrics", "coverage": 0.0, "metrics": detail}

    coverage = valid_weight / total_weight
    geometric = math.exp(weighted_logs / valid_weight)
    quality_gate = (floor + (1 - floor) * q) ** gamma
    quality_factor = quality_gate ** beta
    confidence_gate = coverage ** rho * (math.exp(-lam * uncertainty) if uncertainty is not None else 1.0)
    confidence_factor = confidence_gate ** delta
    metric_gate = geometric ** alpha
    reliability_gate = (1 - penalty) ** eta
    score = cap * metric_gate * quality_factor * confidence_factor * reliability_gate
    return {"version": VERSION, "profile": profile, "status": "valid",
            "score": min(cap, max(0, score)), "max_score": cap,
            "geometric_utility": geometric, "metric_exponent": alpha, "metric_gate": metric_gate,
            "quality": q, "quality_gate": quality_gate, "quality_shape_exponent": gamma,
            "quality_exponent": beta, "quality_factor": quality_factor,
            "coverage": coverage, "confidence_gate": confidence_gate, "coverage_exponent": rho,
            "confidence_exponent": delta, "confidence_factor": confidence_factor,
            "uncertainty": uncertainty, "uncertainty_lambda": lam,
            "reliability_penalty": penalty, "reliability_gate": reliability_gate,
            "reliability_exponent": eta, "valid_weight": valid_weight, "total_weight": total_weight,
            "metrics": detail}


def score_gpu_v2_from_config(metrics: dict[str, dict[str, Any]], *, quality: float,
                             config: dict[str, Any]) -> dict[str, Any]:
    """Apply the versioned GPU V2 profile settings from gpu-v2.yaml."""
    profile = config.get("profiles", {}).get("general_public_use", {})
    return score_gpu_v2(
        metrics, quality=quality,
        quality_floor=float(profile.get("quality_floor", 0.05)),
        metric_exponent=float(profile.get("metric_exponent", 1.0)),
        quality_exponent=float(profile.get("quality_exponent", 1.0)),
        quality_shape_exponent=float(profile.get("quality_shape_exponent", 1.0)),
        coverage_exponent=float(profile.get("coverage_exponent", 1.0)),
        confidence_exponent=float(profile.get("confidence_exponent", 1.0)),
        uncertainty_lambda=float(profile.get("uncertainty_lambda", 1.0)),
        reliability_exponent=float(profile.get("reliability_exponent", 1.0)),
        max_score=float(profile.get("max_score", 100.0)),
        epsilon=float(config.get("epsilon", 1e-12)),
    )
