"""Versioned Scoring V3 implementation, independent of frozen v1/v2."""
from __future__ import annotations
import math
from typing import Any
VERSION = "v3"
GRADE_SCALE = (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.2, 1.5, 1.7, 1.8, 2.0)
SCORE_MIN, SCORE_MAX, DEFAULT_K = -500.0, 150000.0, 25.0
class V3Error(ValueError): pass
def _finite(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise V3Error(f"{name} must be finite numeric")
    return float(value)
def _unit(value: Any, name: str) -> float:
    x = _finite(value, name)
    if not 0 <= x <= 1: raise V3Error(f"{name} must be in [0, 1]")
    return x
def smooth_clamp(value: float, k: float = DEFAULT_K) -> float:
    x, softness = _finite(value, "raw score"), _finite(k, "smooth clamp k")
    if softness <= 0: raise V3Error("smooth clamp k must be > 0")
    result = (149500.0 + math.hypot(x + 500.0, softness) - math.hypot(x - 150000.0, softness)) / 2.0
    return min(SCORE_MAX, max(SCORE_MIN, result))
def quantization_retention(quantized: Any, reference: Any, epsilon: float = 1e-9) -> float | None:
    try: q, ref, eps = _finite(quantized, "quantized score"), _finite(reference, "reference score"), _finite(epsilon, "epsilon")
    except V3Error: return None
    if ref <= eps or q < 0 or eps <= 0: return None
    return min(1.0, max(0.0, q / (ref + eps)))
def score_v3(task_results: list[dict[str, Any]], *, quality: dict[str, Any] | None = None,
             quantized_score: Any = None, reference_score: Any = None, research_points: Any = 0.0,
             hardware_points: Any = 0.0, penalty_points: Any = 0.0,
             quality_weights: dict[str, float] | None = None, quantization_weight: float = 0.0,
             k: float = DEFAULT_K, provenance: dict[str, Any] | None = None) -> dict[str, Any]:
    """Score task records with nine auditable stages. Grades must use GRADE_SCALE."""
    audit: list[dict[str, Any]] = []
    if not isinstance(task_results, list) or not task_results: raise V3Error("at least one task result is required")
    ids, checked = set(), []
    for index, item in enumerate(task_results):
        if not isinstance(item, dict): raise V3Error(f"task result {index} must be an object")
        tid, category = item.get("task_id"), item.get("category")
        if not isinstance(tid, str) or not tid or tid in ids: raise V3Error(f"task result {index} has missing or duplicate task_id")
        if not isinstance(category, str) or not category: raise V3Error(f"task {tid}: category is required")
        ids.add(tid); checked.append(item)
    audit.append({"stage": 1, "name": "provenance_validation", "status": "valid", "task_count": len(checked), "provenance": dict(provenance or {})})
    graded = []
    for item in checked:
        grade = _finite(item.get("grade"), f"task {item['task_id']} grade")
        if grade not in GRADE_SCALE: raise V3Error(f"task {item['task_id']}: grade {grade} is not in permitted grade scale")
        graded.append((item, grade / 2.0))
    audit.append({"stage": 2, "name": "task_grading", "status": "valid", "permitted_grades": list(GRADE_SCALE)})
    by_category: dict[str, list[tuple[dict[str, Any], float, float]]] = {}
    for item, q in graded:
        tid = item["task_id"]
        importance = _finite(item.get("task_importance", 1), f"{tid}.task_importance")
        difficulty = _finite(item.get("difficulty_weight", 1), f"{tid}.difficulty_weight")
        cat_weight = _finite(item.get("category_weight", 1), f"{tid}.category_weight")
        confidence = _unit(item.get("evaluation_confidence", 1), f"{tid}.evaluation_confidence")
        weight = importance * difficulty * cat_weight * confidence
        if weight <= 0: raise V3Error(f"task {tid}: combined weight must be positive")
        by_category.setdefault(item["category"], []).append((item, q, weight))
    category_values, category_weights = {}, {}
    for category, rows in by_category.items():
        total = sum(row[2] for row in rows)
        category_values[category] = sum(q * w for _, q, w in rows) / total
        category_weights[category] = max(row[0].get("category_weight", 1) for row in rows)
    audit.append({"stage": 3, "name": "category_normalization", "status": "valid", "categories": len(by_category)})
    total_cat_weight = sum(category_weights.values())
    base_quality = _unit(sum(category_values[c] * category_weights[c] for c in by_category) / total_cat_weight, "base quality")
    audit.append({"stage": 4, "name": "base_quality", "status": "valid", "Q": base_quality, "category_quality": category_values})
    quality = quality or {}
    weights = quality_weights or {"completeness": 0, "factual_reliability": 0, "instruction_adherence": 0, "robustness": 0}
    adjustment_quality, quality_parts = 0.0, {}
    for name in ("completeness", "factual_reliability", "instruction_adherence", "robustness"):
        weight = _finite(weights.get(name, 0), f"quality weight {name}")
        if weight < 0: raise V3Error(f"quality weight {name} cannot be negative")
        if quality.get(name) is None:
            quality_parts[name] = {"value": None, "weight": weight, "status": "unavailable"}; continue
        value = _unit(quality[name], name)
        adjustment_quality += weight * (2 * value - 1)
        quality_parts[name] = {"value": value, "weight": weight, "status": "available"}
    audit.append({"stage": 5, "name": "capability_quality", "status": "valid", "adjustment_points": adjustment_quality, "components": quality_parts})
    retention = quantization_retention(quantized_score, reference_score)
    q_weight = _finite(quantization_weight, "quantization_weight")
    if q_weight < 0: raise V3Error("quantization_weight cannot be negative")
    quant_adjustment = q_weight * (2 * retention - 1) if retention is not None else 0.0
    research = _finite(research_points, "research_points")
    audit.append({"stage": 6, "name": "quantization_research", "status": "valid", "quantization_retention": retention, "quantization_adjustment": quant_adjustment, "research_points": research})
    hardware, penalties = _finite(hardware_points, "hardware_points"), _finite(penalty_points, "penalty_points")
    if penalties < 0: raise V3Error("penalty_points must be nonnegative")
    audit.append({"stage": 7, "name": "hardware_penalties", "status": "valid", "hardware_points": hardware, "penalty_points": penalties})
    raw = -500 + 150500 * base_quality + adjustment_quality + quant_adjustment + research + hardware - penalties
    final = smooth_clamp(raw, k)
    audit.append({"stage": 8, "name": "smooth_clamp", "status": "valid", "raw_score": raw, "k": float(k), "score": final, "bounds": [SCORE_MIN, SCORE_MAX]})
    if not math.isfinite(final) or not SCORE_MIN <= final <= SCORE_MAX: raise V3Error("final score failed integrity validation")
    audit.append({"stage": 9, "name": "score_integrity", "status": "valid", "finite": True, "within_bounds": True, "task_ids_unique": True})
    return {"scoring_version": VERSION, "score": final, "raw_score": raw, "normalized_quality": base_quality,
            "range": {"min": SCORE_MIN, "max": SCORE_MAX}, "task_count": len(checked), "category_count": len(by_category),
            "coverage": 1.0, "quantization_retention": retention,
            "adjustments": {"quality": adjustment_quality, "quantization": quant_adjustment, "research": research,
                            "hardware": hardware, "penalties": penalties}, "audit": audit, "validation_status": "valid"}
