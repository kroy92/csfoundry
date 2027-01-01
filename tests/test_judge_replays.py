"""What a replay reuses from a judge's recording (judge_records.py): its verdict, but only when the judge would be
given the same besides the chat. A new expected answer, rubric, scenario or file needs the judge again; a new
threshold doesn't. Made-up judges answer, so nothing is called."""

import json

import pytest
from chat_fakes import fake_agent, message, new_run
from judge_fakes import answered_chat, fake_judges, judged_project, scored

import csfoundryevals as cf
from csfoundryevals import content_safety, judge_models, recordings, rubric_judges, run, verdicts

AGAIN = "; judge the test again with pytest --rejudge --record$"


def save_recording(tmp_path):
    """Save the running test's recording."""
    recordings.save(recordings.path_of(tmp_path, run.test_name()), run.current())


def test_mixed_scope_replay_and_reports_need_the_same_step():
    from csfoundryevals import judge_records, report

    chat = {"number": 1, "step_start": 1, "turns": [{}, {"sent": {}}, {"sent": {}}]}
    rubric = {"kind": "steps", "reads": ["chat", "reply"]}
    saved = {"judge": "flow", "whole_chat": False}
    saved.update(judge_records.position_of(chat, False, rubric))
    record = {"judged": [], "recording": {"judged": [saved]}}
    assert report.same_question(saved, saved)
    chat["step_start"] = 2
    position = judge_records.position_of(chat, False, rubric)
    for old in [saved, {"judge": "flow", "first_turn": 0}]:
        record["recording"]["judged"] = [old]
        with pytest.raises(RuntimeError, match="^setup: .*step"):
            judge_records.recorded_judgement(record, "flow", False, {}, position)
        assert not report.same_question(old, dict(saved, **position))


def test_old_waits_explain_changed_material_before_matching_judge_slots(monkeypatch, tmp_path):
    from judge_fakes import ANSWER

    from csfoundryevals import report

    fake_agent(monkeypatch, [], [[ANSWER], [message("Done")]])
    new_run(monkeypatch, "record", tmp_path, judged_project())
    chat = cf.start("helper")
    cf.send(chat, "Cancel?")
    cf.wait_for_text(chat, "Done")
    save_recording(tmp_path)
    new_run(monkeypatch, "replay", tmp_path, judged_project())
    chat = cf.start("helper")
    cf.send(chat, "Cancel?")
    cf.wait_for_text(chat, "Done")
    old = {"judge": "relevance", "result": scored("relevance", 5, "pass", "OK")}
    whole = {"judge": "groundedness", "whole_chat": True, "result": scored("groundedness", 5, "pass", "Cited.")}
    for name in ["relevance", "groundedness"]:
        for calls in [[old], [], [whole]]:
            run.current()["recording"]["judged"] = calls
            with pytest.raises(RuntimeError, match="^setup: .*wait"):
                cf.judge(chat, name)
            assert not run.current()["judged"]
    assert not report.same_question(old, dict(old, whole_chat=False, wait_start=1))

    # A test that only judged the whole chat can still use that call.
    new_run(monkeypatch, "replay", tmp_path, judged_project())
    chat = cf.start("helper")
    cf.send(chat, "Cancel?")
    cf.wait_for_text(chat, "Done")
    run.current()["recording"]["judged"] = [whole]
    assert cf.judge(chat, "groundedness", whole_chat=True)["groundedness_result"] == "pass"


def test_a_sign_in_before_any_question_keeps_the_step_an_old_call_judged():
    from csfoundryevals import foundry_inputs, judge_records, report
    from csfoundryevals.trace import SIGN_IN_NOTES

    greeting = {"note": "open a new chat", "sent": None, "replies": []}
    wait = {"note": "wait for 'sign in'", "sent": None, "replies": [message("Please sign in")]}
    question = {"note": "type 'Hours?'", "sent": {"type": "message", "text": "Hours?"}, "replies": wait["replies"]}
    sign_in = {"note": SIGN_IN_NOTES["token_post"], "sent": None, "replies": [message("Ready")]}
    old = {"judge": "relevance", "whole_chat": False, "result": scored("relevance", 5, "pass", "OK")}
    record = {"judged": [], "recording": {"judged": [old]}}

    # Nothing was asked before the sign-in, so the judge reads the sign-in step, as old recordings did.
    delayed = {"number": 1, "step_start": 2, "turns": [greeting, wait, sign_in]}
    assert foundry_inputs.question_of(delayed, "relevance") == "[" + SIGN_IN_NOTES["token_post"] + "]"
    assert foundry_inputs.step_reply(delayed) == "Ready"
    position = judge_records.position_of(delayed, False, None)
    assert position["first_turn"] == 2 and "wait_start" not in position
    assert judge_records.recorded_judgement(record, "relevance", False, {}, position) == old
    assert report.same_question(old, dict(old, **position))

    # A sign-in after a real question still judges that question and the whole reply to it.
    asked = {"number": 1, "step_start": 2, "turns": [greeting, question, sign_in]}
    assert foundry_inputs.question_of(asked, "relevance") == "Hours?"
    assert foundry_inputs.step_reply(asked) == "Please sign in\nReady"
    assert judge_records.position_of(asked, False, None)["first_turn"] == 1


def test_replay_rejects_a_judge_moved_to_a_later_turn(monkeypatch, tmp_path):
    answer = scored("relevance", 5, "pass", "On topic.")
    asked = fake_judges(monkeypatch, [answer, answer])
    for whole_chat in [False, True]:
        fake_agent(monkeypatch, [], [[message("Checking.")], [message("Done.")]])
        new_run(monkeypatch, "record", tmp_path, judged_project())
        chat = cf.start("helper")
        cf.send(chat, "Any news?")
        cf.judge(chat, "relevance", whole_chat=whole_chat)
        cf.wait_for_text(chat, "Done")
        save_recording(tmp_path)

        new_run(monkeypatch, "replay", tmp_path, judged_project())
        chat = cf.start("helper")
        cf.send(chat, "Any news?")
        cf.wait_for_text(chat, "Done")
        with pytest.raises(RuntimeError, match="^setup: judge call 1 .*last turn 2.*1" + AGAIN):
            cf.judge(chat, "relevance", whole_chat=whole_chat)
    assert len(asked) == 2


def test_the_same_judge_cannot_move_between_two_questions(monkeypatch, tmp_path):
    asked = fake_judges(monkeypatch, [scored("relevance", 5, "pass", "On topic.")])
    fake_agent(monkeypatch, [], [[message("14 days.")], [message("60 days.")]])
    new_run(monkeypatch, "record", tmp_path, judged_project())
    chat = cf.start("helper")
    cf.send(chat, "Cancellation?")
    cf.judge(chat, "relevance")
    cf.send(chat, "Returns?")
    save_recording(tmp_path)

    new_run(monkeypatch, "replay", tmp_path, judged_project())
    chat = cf.start("helper")
    cf.send(chat, "Cancellation?")
    cf.send(chat, "Returns?")
    with pytest.raises(RuntimeError, match="^setup: judge call 1 .*first turn 2.*1" + AGAIN):
        cf.judge(chat, "relevance")
    assert len(asked) == 1


def test_replay_checks_each_saved_position_and_accepts_old_calls(monkeypatch, tmp_path):
    asked = fake_judges(monkeypatch, [scored("relevance", 5, "pass", "On topic.")])
    fake_agent(monkeypatch, [], [[message("First.")], [message("Second.")]])
    new_run(monkeypatch, "record", tmp_path, judged_project())
    first = cf.start("helper")
    cf.send(first, "Hello")
    second = cf.start("helper")
    cf.send(second, "Hello")
    cf.judge(second, "relevance")
    save_recording(tmp_path)

    new_run(monkeypatch, "replay", tmp_path, judged_project())
    first = cf.start("helper")
    cf.send(first, "Hello")
    second = cf.start("helper")
    cf.send(second, "Hello")
    with pytest.raises(RuntimeError, match="^setup: judge call 1 .*chat 1.*2" + AGAIN):
        cf.judge(first, "relevance")
    saved = run.current()["recording"]["judged"][0]
    del saved["chat_number"]
    del saved["last_turn"]
    saved["first_turn"] = 2
    with pytest.raises(RuntimeError, match="^setup: judge call 1 .*first turn 1.*2" + AGAIN):
        cf.judge(second, "relevance")
    del saved["first_turn"]
    assert cf.judge(second, "relevance")["relevance_result"] == "pass"
    assert "chat_number" not in run.current()["judged"][0]
    assert len(asked) == 1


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


def test_a_new_threshold_cannot_turn_an_invalid_score_into_a_pass():
    form = {"score": 7, "reason": "Invalid: The policy was missing."}
    rubric = {"pass_mark": 0.75}
    saved = rubric_judges.steps_result("flow", form, rubric, None, {})
    assert saved["flow_result"] == "not_applicable"
    assert verdicts.regraded("flow", saved, 6, None) == saved

    form["reason"] = "The policy covers most of the reply."
    saved = rubric_judges.steps_result("flow", form, rubric, None, {})
    assert saved["flow_result"] == "fail"
    assert verdicts.regraded("flow", saved, 6, None)["flow_result"] == "pass"


def test_a_new_expected_label_cannot_turn_an_invalid_answer_into_a_pass():
    form = {"answer": "English", "reason": "Invalid: Too little text."}
    saved = rubric_judges.answer_result("language", form, "French", {})
    assert saved["language_result"] == "not_applicable"
    assert verdicts.regraded("language", saved, None, "English") == saved

    form["reason"] = "The whole reply is in English."
    saved = rubric_judges.answer_result("language", form, "French", {})
    assert saved["language_result"] == "fail"
    assert verdicts.regraded("language", saved, None, "English")["language_result"] == "pass"


def test_a_new_threshold_only_regrades_the_usable_turns():
    turns = {"relevance": [2, 2], "relevance_result": ["fail", "not_applicable"], "relevance_threshold": [3, 3]}
    result = {"relevance_result": "not_applicable", "evaluation_per_turn": turns}
    graded = verdicts.regraded("relevance", result, 2, None)
    assert graded["evaluation_per_turn"]["relevance_result"] == ["pass", "not_applicable"]


def test_replay_grades_seven_out_of_ten_with_the_current_pass_mark(monkeypatch, tmp_path):
    replies = ["Mostly right.", "Mostly right.", "Invalid: Not enough evidence."]

    def ask(table, system, user):
        return json.dumps({"score": 7, "reason": replies.pop(0)}), {}

    monkeypatch.setattr(judge_models, "ask", ask)
    metric = {"flow": {"steps": ["Answers the question."]}}
    cases = [(0.75, 0.6, "fail", "pass"), (0.6, 0.75, "pass", "fail"), (0.75, 0.6, "not_applicable", "not_applicable")]
    for old, current, before, after in cases:
        chat = answered_chat(monkeypatch, tmp_path, "live")
        run.RUN["rubrics"] = {"metric": metric, "pass_mark": old}
        saved = cf.judge(chat, "flow", critical=False)
        assert saved["flow_result"] == before
        save_recording(tmp_path)

        chat = answered_chat(monkeypatch, tmp_path, "replay")
        run.RUN["rubrics"] = {"metric": metric, "pass_mark": current}
        graded = cf.judge(chat, "flow", critical=False)
        assert graded["flow_result"] == after
        if before == "not_applicable":
            assert graded == saved
        else:
            assert graded["flow_threshold"] == current * 10
        assert run.RUN["judge_calls"] == 0

        chat = answered_chat(monkeypatch, tmp_path, "replay")
        run.RUN["rubrics"] = {"metric": metric, "pass_mark": current}
        assert cf.judge(chat, "flow", threshold=old * 10, critical=False) == saved
        assert run.RUN["judge_calls"] == 0
    assert replies == []


def test_replay_uses_the_current_safety_limit_on_the_severity_scale(monkeypatch, tmp_path):
    def rate(table, text, categories):
        return [["Hate", 2]]

    monkeypatch.setattr(content_safety, "rate", rate)
    rubric = {"kind": "content_safety", "categories": ["Hate"], "max_severity": 2}
    chat = answered_chat(monkeypatch, tmp_path, "live")
    run.RUN["settings"]["content_safety"] = {}
    run.RUN["rubrics"] = {"metric": {"safe": rubric}}
    assert cf.judge(chat, "safe")["safe_result"] == "pass"
    save_recording(tmp_path)

    chat = answered_chat(monkeypatch, tmp_path, "replay")
    rubric["max_severity"] = 0
    run.RUN["rubrics"] = {"metric": {"safe": rubric}}
    assert cf.judge(chat, "safe", critical=False)["safe_result"] == "fail"
    assert run.RUN["judge_calls"] == 0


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
