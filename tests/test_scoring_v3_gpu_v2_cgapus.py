# ruff: noqa: E701, E702, I001
import pytest
from rsostb.scoring.v3 import GRADE_SCALE, V3Error, quantization_retention, score_v3, smooth_clamp
from rsostb.scoring.gpu_v2 import GPUScoreError, normalize_metric, score_gpu_v2
from rsostb.scoring.cgapus import calculate_cgapus, CGAPUSError

def test_v3_exact_grade_scale_and_rejection():
    assert GRADE_SCALE == (0, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1, 1.2, 1.5, 1.7, 1.8, 2)
    with pytest.raises(V3Error): score_v3([{"task_id": "a", "category": "math", "grade": 1.1}])
def test_v3_category_balancing_and_nine_stage_audit():
    r = score_v3([{"task_id":"a","category":"large","grade":2},{"task_id":"b","category":"large","grade":2},{"task_id":"c","category":"small","grade":0}])
    assert r["normalized_quality"] == pytest.approx(.5)
    assert len(r["audit"]) == 9
def test_v3_clamp_and_quantization():
    assert smooth_clamp(-1e9) == -500
    assert smooth_clamp(1e9) == 150000
    assert smooth_clamp(0) == pytest.approx(0, abs=1e-8)
    assert quantization_retention(90, 0) is None
    assert quantization_retention(80, 100) == pytest.approx(.8)
    with pytest.raises(V3Error): smooth_clamp(1, 0)
def test_gpu_baseline_and_direction():
    assert normalize_metric(10,10) == pytest.approx(.5)
    assert normalize_metric(20,10) > .5
    assert normalize_metric(5,10,direction="lower") > .5
    with pytest.raises(GPUScoreError): normalize_metric(0,10)
def test_gpu_coverage_and_unavailable():
    r=score_gpu_v2({"quality":{"value":90,"baseline":100,"weight":1},"cost":{"value":None,"baseline":1,"direction":"lower","weight":1}},quality=.8)
    assert r["status"]=="valid" and r["coverage"]==pytest.approx(.5) and 0<=r["score"]<=100
    u=score_gpu_v2({"missing":{"value":None,"baseline":1}},quality=.5)
    assert u["status"]=="unavailable" and u["score"] is None
def test_cgapus_full_geomean_zero_and_missing():
    r=calculate_cgapus(v3_score=150000,gpu_v2_score=100,legacy_v2_score=150000)
    assert r["normalized"]==pytest.approx(1) and r["score"]==pytest.approx(150000)
    z=calculate_cgapus(v3_score=-500,gpu_v2_score=100,legacy_v2_score=150000)
    assert z["normalized"]==0 and z["score"]==-500
    u=calculate_cgapus(v3_score=100,gpu_v2_score=None,legacy_v2_score=100)
    assert u["status"]=="incomplete" and u["score"] is None
def test_cgapus_validation():
    with pytest.raises(CGAPUSError): calculate_cgapus(v3_score=150001,gpu_v2_score=100,legacy_v2_score=0)
    with pytest.raises(CGAPUSError): calculate_cgapus(v3_score=0,gpu_v2_score=100,legacy_v2_score=0,weights={"v3":-1,"gpu_v2":1,"legacy_v2":1})

def test_gpu_v2_four_exponents_are_applied_independently():
    metrics = {"speed": {"value": 20, "baseline": 10, "weight": 1}}
    base = score_gpu_v2(metrics, quality=.8)
    stronger_metric_exponent = score_gpu_v2(metrics, quality=.8, metric_exponent=2)
    stronger_quality_exponent = score_gpu_v2(metrics, quality=.8, quality_exponent=2)
    partial_metrics = {"measured": {"value": 20, "baseline": 10, "weight": 1},
                       "missing": {"value": None, "baseline": 1, "weight": 1}}
    stronger_confidence_exponent = score_gpu_v2(
        partial_metrics, quality=.8, confidence_exponent=2
    )
    stronger_reliability_penalty = score_gpu_v2(
        metrics, quality=.8, reliability_penalty=.2, reliability_exponent=2
    )
    assert stronger_metric_exponent["metric_gate"] == pytest.approx(base["metric_gate"] ** 2)
    assert stronger_quality_exponent["quality_factor"] == pytest.approx(base["quality_factor"] ** 2)
    assert stronger_confidence_exponent["confidence_factor"] == pytest.approx(
        stronger_confidence_exponent["confidence_gate"] ** 2
    )
    assert stronger_reliability_penalty["reliability_gate"] == pytest.approx(.8 ** 2)
    assert 0 <= stronger_metric_exponent["score"] <= 100


def test_v3_applies_overthinking_as_a_direct_bounded_penalty(bench):
    from rsostb.scoring.v3 import score_run
    from rsostb.config import load_scoring_config

    tasks = {task.id: task for task in bench.tasks}
    task = bench.active_tasks()[0]
    rows = [{"task_id": task.id, "credit": 1.0, "events": {"overthinking": 1.0}}]
    _, scores = score_run(rows, tasks, bench.config, load_scoring_config(bench.root, version="v3"))
    assert scores["breakdown"]["overthinking_penalty_points"] == 1535.0
    assert scores["rsostb_score"] < 150000.0
