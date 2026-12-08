from types import SimpleNamespace

from rsostb.runner.runner import overthinking_penalty


def task(category="general", expected=100):
    return SimpleNamespace(category=category, data={
        "prompt": "Answer briefly.",
        "metadata": {"expected_max_tokens": expected},
    })


def test_length_penalty_scales_with_provider_output_tokens():
    short = "word " * 120
    medium = "word " * 150
    long = "word " * 200

    a = overthinking_penalty(task(), short, {"output_tokens": 120})
    b = overthinking_penalty(task(), medium, {"output_tokens": 150})
    c = overthinking_penalty(task(), long, {"output_tokens": 200})

    assert a is not None and b is not None and c is not None
    assert a["raw_penalty"] < b["raw_penalty"] < c["raw_penalty"]
    assert c["raw_penalty"] == 45.0
    assert a["token_source"] == "provider"


def test_length_penalty_uses_text_estimate_when_usage_missing():
    result = overthinking_penalty(task(expected=100), "word " * 100, None)
    assert result is not None
    assert result["token_source"] == "estimated"
    assert 0 < result["raw_penalty"] < 45


def test_repetition_penalty_scales_with_tokens():
    repeated = "This sentence repeats the same exact content. " * 8
    small = overthinking_penalty(task(expected=200), repeated, {"output_tokens": 100})
    larger = overthinking_penalty(task(expected=200), repeated, {"output_tokens": 150})
    assert small is not None and larger is not None
    assert small["raw_penalty"] < larger["raw_penalty"]


def test_long_form_categories_are_exempt():
    assert overthinking_penalty(task(category="creative_writing"), "word " * 1000,
                                {"output_tokens": 2000}) is None


def test_explicit_long_response_exemption():
    t = task()
    t.data["metadata"]["allow_long_response"] = True
    assert overthinking_penalty(t, "word " * 1000, {"output_tokens": 2000}) is None


def test_within_budget_is_not_penalized():
    assert overthinking_penalty(task(expected=200), "word " * 100, {"output_tokens": 200}) is None
