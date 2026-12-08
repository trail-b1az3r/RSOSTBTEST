from rsostb.runner.ai_judge import load_ai_judge_tasks


def test_ai_judge_suite_has_250_balanced_questions():
    tasks = load_ai_judge_tasks()
    assert len(tasks) == 250
    assert tasks[0].id == "ai_judge-001"
    assert tasks[-1].id == "ai_judge-250"
    for difficulty in ("easy", "medium", "hard", "expert", "adversarial"):
        assert sum(task.difficulty == difficulty for task in tasks) == 50


def test_ai_judge_tasks_have_hallucination_and_chat_rubrics():
    tasks = load_ai_judge_tasks()
    for task in tasks:
        criteria = {criterion["id"] for criterion in task.rubric["criteria"]}
        assert {"factual_accuracy", "hallucination_control", "relevance",
                "communication", "instruction_compliance"} <= criteria
        assert task.requires_judge
        assert "canary" not in task.data
