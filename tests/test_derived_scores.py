"""End-to-end derived-score bridge tests; historical scores remain pinned."""
from __future__ import annotations

from rsostb.scoring.derived import derive_scores


def _full_doc(bench):
    tasks = [t for t in bench.active_tasks() if t.visibility == "public"]
    rows = [{"task_id": t.id, "credit": 0.5, "usage": {"output_tokens": 100}, "latency_seconds": 2.0}
            for t in tasks]
    return {
        "scoring_version": "v3",
        "dataset_hash": bench.dataset_hash,
        "model": {"name": "Example 7B", "parameters": "7B",
                  "pricing": {"input_per_mtok": 1.0, "output_per_mtok": 2.0, "currency": "USD"}},
        "task_results": rows,
        "run": {"subset": {"full": True}},
    }


def test_full_current_v3_run_produces_all_derived_scores(bench):
    result = derive_scores(_full_doc(bench), {"rsostb_score": 50000.0}, bench)
    assert result["version"] == "derived-scores-v1"
    assert result["v3"]["status"] == "valid", result["v3"].get("reason")
    assert -500 <= result["v3"]["score"] <= 150000
    assert result["gpu_v2"]["status"] == "valid"
    assert 0 <= result["gpu_v2"]["score"] <= 100
    assert result["gpu_v2"]["coverage"] == 1.0
    assert result["legacy_v2"]["status"] == "valid"
    assert result["cgapus"]["status"] == "valid"
    assert -500 <= result["cgapus"]["score"] <= 150000


def test_partial_run_never_gets_official_cgapus(bench):
    doc = _full_doc(bench)
    doc["task_results"] = doc["task_results"][:1]
    doc["run"]["subset"]["full"] = False
    result = derive_scores(doc, {"rsostb_score": 50000.0}, bench)
    assert result["v3"]["status"] == "partial", result["v3"].get("reason")
    assert result["gpu_v2"]["status"] == "partial"
    assert result["legacy_v2"]["status"] == "partial"
    assert result["cgapus"]["status"] == "incomplete"
    assert result["cgapus"]["score"] is None


def test_historical_v1_entries_do_not_get_relabelled_as_v3(bench):
    doc = _full_doc(bench)
    doc["scoring_version"] = "v1"
    result = derive_scores(doc, {"rsostb_score": 1000.0}, bench)
    assert result["v3"]["status"] == "unavailable"
    assert result["gpu_v2"]["status"] == "unavailable"
    assert result["legacy_v2"]["status"] == "unavailable"
    assert result["cgapus"]["status"] == "incomplete"
