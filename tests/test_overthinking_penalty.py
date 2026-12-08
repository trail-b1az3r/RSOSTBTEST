from types import SimpleNamespace

from rsostb.runner.runner import overthinking_penalty


def task(category="general", expected=100):
    return SimpleNamespace(category=category, data={
        "prompt": "Answer briefly.",
        "metadata": {"expected_max_tokens": expected},
    })


def penalty(tokens, budget=100):
    return overthinking_penalty(task(expected=budget), "word " * tokens,
                                {"output_tokens": tokens})


def test_no_penalty_at_or_below_budget():
    assert penalty(99) is None
    assert penalty(100) is None


def test_linear_ramp_from_zero_to_45():
    at_125 = penalty(125)
    at_150 = penalty(150)
    at_175 = penalty(175)
    at_200 = penalty(200)
    assert at_125["raw_penalty"] == 11.25
    assert at_150["raw_penalty"] == 22.5
    assert at_175["raw_penalty"] == 33.75
    assert at_200["raw_penalty"] == 45.0
    assert at_200["curve"] == "linear"


def test_exponential_growth_after_45_and_cap():
    at_300 = penalty(300)
    at_400 = penalty(400)
    at_700 = penalty(700)
    at_10000 = penalty(10000)
    assert at_300["raw_penalty"] == 90.0
    assert at_400["raw_penalty"] == 180.0
    assert at_700["raw_penalty"] == 1440.0
    assert at_10000["raw_penalty"] == 1535.0
    assert at_300["curve"] == "exponential"


def test_estimated_tokens_use_same_curve():
    result = overthinking_penalty(task(expected=100), "word " * 120, None)
    assert result is not None
    assert result["token_source"] == "estimated"
    assert result["raw_penalty"] > 0


def test_repetition_is_recorded_when_length_is_over_budget():
    repeated = "This sentence repeats the same exact content. " * 8
    result = overthinking_penalty(task(expected=20), repeated, {"output_tokens": 100})
    assert result is not None
    assert result["repetition_detected"] is True


def test_long_form_categories_are_exempt():
    long_task = task(category="creative_writing")
    assert overthinking_penalty(long_task, "word " * 1000,
                                {"output_tokens": 2000}) is None


def test_explicit_long_response_exemption():
    t = task()
    t.data["metadata"]["allow_long_response"] = True
    assert overthinking_penalty(t, "word " * 1000, {"output_tokens": 2000}) is None
