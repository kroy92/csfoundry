"""What a replay reuses from a judge's recording (judge_records.py): its verdict, but only when the judge would be
given the same besides the chat. A new expected answer, rubric, scenario or file needs the judge again; a new
threshold doesn't. Made-up judges answer, so nothing is called."""

import json

import pytest
from judge_fakes import answered_chat, fake_judges, scored

import csfoundryevals as cf
from csfoundryevals import judge_models, recordings, run

AGAIN = "; judge the test again with pytest --rejudge --record$"


def save_recording(tmp_path):
    """Save the running test's recording."""
    recordings.save(recordings.path_of(tmp_path, run.test_name()), run.current())


def test_a_new_expected_answer_needs_the_judge_again(monkeypatch, tmp_path):
    fake_judges(monkeypatch, [scored("similarity", 5.0, "pass", "Same meaning.")])
    chat = answered_chat(monkeypatch, tmp_path, "live")
    cf.judge(chat, "similarity", expected="You have 14 days to cancel.")
    save_recording(tmp_path)
    # The same expected answer reuses the recorded verdict, with a new threshold too.
    chat = answered_chat(monkeypatch, tmp_path, "replay")
    cf.judge(chat, "similarity", expected="You have 14 days to cancel.", threshold=4)
    # The reply was never compared with a new expected answer.
    chat = answered_chat(monkeypatch, tmp_path, "replay")
    with pytest.raises(RuntimeError, match="^setup: judge call 1 \\(similarity\\) was recorded with another expected"):
        cf.judge(chat, "similarity", expected="You have 30 days to cancel.")
    # A recording made before csfoundryevals kept what a judge was given replays as before.
    path = recordings.path_of(tmp_path, run.test_name())
    old = recordings.load(path)
    del old["judged"][0]["given"]
    path.write_text(json.dumps(old), encoding="utf-8")
    chat = answered_chat(monkeypatch, tmp_path, "replay")
    assert cf.judge(chat, "similarity", expected="You have 30 days to cancel.")["similarity_result"] == "pass"


def made_up_model(monkeypatch):
    """A made-up judge model that gives every rubric 9 out of 10."""

    def ask(table, system, user):
        return '{"steps": [], "score": 9, "reason": "Fine."}', {"prompt_tokens": 10, "completion_tokens": 5}

    monkeypatch.setattr(judge_models, "ask", ask)


def with_goal(chat, steps):
    """The chat, with a rubric called goal that reads the reply, the test's scenario and a file."""
    goal = {"reads": ["reply", "scenario", "files"], "steps": steps}
    run.RUN["rubrics"] = {"schema": 1, "metric": {"goal": goal}}
    return chat


def test_a_changed_rubric_scenario_or_file_needs_the_judge_again(monkeypatch, tmp_path):
    made_up_model(monkeypatch)
    (tmp_path / "policy.txt").write_text("Orders ship in two days.", encoding="utf-8")
    chat = with_goal(answered_chat(monkeypatch, tmp_path, "live"), ["Reaches the outcome."])
    cf.judge(chat, "goal", scenario="A customer asks.", files=["policy.txt"])
    save_recording(tmp_path)
    chat = with_goal(answered_chat(monkeypatch, tmp_path, "replay"), ["Reaches the outcome."])
    cf.judge(chat, "goal", scenario="A customer asks.", files=["policy.txt"], threshold=8)
    mistakes = [
        [["Says it was sent."], "A customer asks.", "rubric in rubrics.toml"],
        [["Reaches the outcome."], "A shop manager asks.", "scenario"],
    ]
    for steps, scenario, part in mistakes:
        chat = with_goal(answered_chat(monkeypatch, tmp_path, "replay"), steps)
        with pytest.raises(RuntimeError, match="^setup: judge call 1 \\(goal\\) was recorded with another " + part):
            cf.judge(chat, "goal", scenario=scenario, files=["policy.txt"])
    (tmp_path / "policy.txt").write_text("Orders ship in five days.", encoding="utf-8")
    chat = with_goal(answered_chat(monkeypatch, tmp_path, "replay"), ["Reaches the outcome."])
    with pytest.raises(RuntimeError, match="^setup: judge call 1 \\(goal\\) was recorded with another files" + AGAIN):
        cf.judge(chat, "goal", scenario="A customer asks.", files=["policy.txt"])
