from __future__ import annotations

from rsostb.config import load_scoring_config
from rsostb.scoring import get_scorer


def test_v3adv_combines_four_components_and_uses_requested_range(bench):
    tasks = {task.id: task for task in bench.tasks}
    selected = [task for task in bench.active_tasks() if task.visibility == "public"]
    rows = [
        {"task_id": task.id, "credit": 0.75, "usage": {"output_tokens": 200},
         "latency_seconds": 2.0, "events": {}, "bonus_events": {}, "flags": [],
         "status": "scored", "coverage": 1.0, "details": {}}
        for task in selected
    ]
    scoring = load_scoring_config(version="v3adv")
    scored, summary = get_scorer("v3adv").score_run(rows, tasks, bench.config, scoring)
    assert len(scored) == len(rows)
    assert summary["scoring_version"] == "v3adv"
    assert 0.00001 <= summary["rsostb_score"] <= 500001
    assert set(summary["breakdown"]["component_scores"]) == {"cgapus", "v3", "v2", "v1"}
    assert summary["breakdown"]["cgapus"]["status"] == "valid"
    assert summary["breakdown"]["coverage"] == 1.0
    risky = [dict(row, events={"hallucination": 1.0} if index == 0 else {})
             for index, row in enumerate(rows)]
    _, risk_summary = get_scorer("v3adv").score_run(risky, tasks, bench.config, scoring)
    assert risk_summary["rsostb_score"] < summary["rsostb_score"]


def test_v3_report_has_v2_style_breakdowns(bench):
    tasks = {task.id: task for task in bench.tasks}
    selected = [task for task in bench.active_tasks() if task.visibility == "public"]
    rows = [
        {"task_id": task.id, "credit": 0.5, "usage": {"output_tokens": 100},
         "latency_seconds": 2.0, "events": {}, "bonus_events": {}, "flags": [],
         "status": "scored", "coverage": 1.0, "details": {}}
        for task in selected
    ]
    scoring = load_scoring_config(version="v3")
    _, summary = get_scorer("v3").score_run(rows, tasks, bench.config, scoring)
    for key in ("categories", "difficulty", "evaluation_types", "evaluation_families",
                "metrics", "statistics", "coverage", "confidence_interval"):
        assert key in summary
    assert summary["difficulty"]
    assert summary["evaluation_types"]
    assert summary["statistics"]["task_scores"]["n"] == len(rows)
