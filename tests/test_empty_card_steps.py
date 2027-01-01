"""A card step can send nothing. A sent question can get no answer. Only the second can fail relevance."""

import pytest
from chat_fakes import card_message, fake_agent, message, new_run
from judge_fakes import ANSWER, answered_chat, fake_judges, judged_project, scored

import csfoundryevals as cf
from csfoundryevals import judge_records, judges, outcomes, report, rubrics, run


def test_a_local_button_cannot_grade_an_earlier_reply(monkeypatch, tmp_path):
    link = {"type": "Action.OpenUrl", "title": "Details", "url": "https://example.com/details"}
    reply = card_message({"type": "AdaptiveCard", "actions": [link]})
    reply["text"] = "See the details."
    reply["suggestedActions"] = {"actions": [{"type": "openUrl", "title": "Help", "value": "https://example.com"}]}
    asked = fake_judges(monkeypatch, [scored("relevance", 5, "pass", "On topic.")])
    for action in ["execute", "click"]:
        happened = fake_agent(monkeypatch, [], [[reply]])
        new_run(monkeypatch, "live", tmp_path, judged_project())
        chat = cf.start("helper")
        cf.send(chat, "Help?")
        cf.expect_card_link(chat, "details")
        if action == "execute":
            assert cf.execute(chat, "Details") == []
        else:
            assert cf.click(chat, "Help") == []
        assert cf.judge(chat, "relevance") is None
        assert "sent nothing" in run.current()["checks"][-1]["reason"]
        assert cf.answer_text(chat) == ""
        assert len(happened["sent"]) == 1
        outcomes.end_test(run.current(), False, "")
        assert not run.current()["agent_failed"]
    assert asked == []


def test_a_sent_question_with_no_reply_fails_only_when_required(monkeypatch, tmp_path):
    asked = fake_judges(monkeypatch, [])
    for required in [True, False]:
        fake_agent(monkeypatch, [], [[]])
        new_run(monkeypatch, "live", tmp_path, judged_project())
        run.RUN["keep_going"] = True
        chat = cf.start("helper")
        cf.send(chat, "Help?")
        assert cf.judge(chat, "relevance", critical=required) is None
        assert run.current()["checks"][-1]["result"] == "fail"
        if required:
            with pytest.raises(AssertionError, match="judge relevance: The agent sent no reply"):
                outcomes.end_test(run.current(), False, "")
        else:
            outcomes.end_test(run.current(), False, "")
        assert run.current()["agent_failed"] == required
    assert asked == []


def transcript_inputs(chat):
    """What each transcript judge reads and which turns it covers."""
    settings = {"metric": {"safe": {"kind": "content_safety"}, "flow": {"reads": ["chat"]}}}
    given = {"scenario": None, "expected_outcome": None, "files": None}
    inputs = []
    for name in ["relevance", "flow", "safe"]:
        rubric = rubrics.metric(settings, name)
        whole = name == "relevance"
        inputs.append(judges.inputs_of(chat, name, rubric, None, whole, given))
        inputs.append(judge_records.position_of(chat, whole, rubric))
    return inputs


def test_empty_card_steps_leave_transcript_judges_and_saved_calls_alone(monkeypatch, tmp_path):
    chat = answered_chat(monkeypatch, tmp_path, "live")
    before = transcript_inputs(chat)
    run.RUN["mode"] = "replay"
    old = {"judge": "relevance", "result": scored("relevance", 5, "pass", "On topic.")}
    run.current()["recording"] = {"judged": [old]}
    # A stop text that already matches ends the step before any card: it sent nothing.
    cf.answer_cards(chat, stop_when_text="14 days")
    assert transcript_inputs(chat) == before
    assert cf.judge(chat, "relevance", critical=True) is None
    assert run.current()["checks"][-1]["result"] == "n/a"
    assert run.current()["judged"] == []
    outcomes.end_test(run.current(), False, "")
    assert not run.current()["agent_failed"]


def after_link(monkeypatch, tmp_path, mode, saved):
    """Open a local link, then ask a second question on a recorded chat."""
    reply = message("See the details.")
    reply["suggestedActions"] = {"actions": [{"type": "openUrl", "title": "Details", "value": "https://example.com"}]}
    turns = [
        {"note": "", "sent": None, "replies": []},
        {"note": "", "sent": message("Help?"), "replies": [reply]},
        {"note": "", "sent": message("Price?"), "replies": [message("Blue.")]},
        {"note": "", "sent": message("Where?"), "replies": [message("At the shop.")]},
    ]
    new_run(monkeypatch, mode, tmp_path, judged_project())
    run.current()["recording"] = {"chats": [{"agent": "helper", "seed": 1, "turns": turns}], "judged": saved}
    chat = cf.start("helper")
    cf.send(chat, "Help?")
    cf.click(chat, "Details")
    assert cf.judge(chat, "relevance") is None
    assert run.current()["checks"][-1]["result"] == "n/a"
    assert not run.current()["judged"]
    cf.send(chat, "Price?")
    return chat


def test_a_link_cannot_move_a_saved_pass_to_the_next_question(monkeypatch, tmp_path):
    first = {"judge": "relevance", "result": scored("relevance", 5, "pass", "Helpful.")}
    last = {"judge": "relevance", "result": scored("relevance", 1, "fail", "Off topic.")}
    chat = after_link(monkeypatch, tmp_path, "replay", [first, last])
    with pytest.raises(RuntimeError, match="^setup: .*local button.*--rejudge --record"):
        cf.judge(chat, "relevance")
    assert not run.current()["judged"]

    asked = fake_judges(monkeypatch, [last["result"]])
    chat = after_link(monkeypatch, tmp_path, "rejudge", [first, last])
    cf.judge(chat, "relevance", critical=False)
    assert len(asked) == 1
    before = report.judged_of(run.current(), "rejudge")[0]["before"]
    assert "local button" in before and "pass" not in before


def test_a_link_keeps_verified_calls_and_unrelated_old_calls(monkeypatch, tmp_path):
    local = {"judge": "relevance", "result": scored("relevance", 5, "pass", "Helpful.")}
    whole = dict(local, whole_chat=True)
    other = {"judge": "coherence", "result": scored("coherence", 5, "pass", "Clear.")}
    saved = dict(local, chat_number=1, first_turn=2, last_turn=2)
    chat = after_link(monkeypatch, tmp_path, "replay", [saved])
    assert cf.judge(chat, "relevance")["relevance_result"] == "pass"

    # The next saved call judged the whole chat. It cannot be the skipped step.
    chat = after_link(monkeypatch, tmp_path, "replay", [whole, other, local])
    assert cf.judge(chat, "relevance", whole_chat=True)["relevance_result"] == "pass"
    assert cf.judge(chat, "coherence")["coherence_result"] == "pass"
    assert cf.judge(chat, "relevance")["relevance_result"] == "pass"


def test_a_skipped_button_judge_can_shift_later_calls_to_a_different_judge(monkeypatch, tmp_path):
    first = {"judge": "relevance", "result": scored("relevance", 5, "pass", "Helpful.")}
    second = {"judge": "coherence", "result": scored("coherence", 1, "fail", "Confusing.")}
    third = {"judge": "coherence", "result": scored("coherence", 5, "pass", "Clear.")}
    fake_judges(monkeypatch, [second["result"], third["result"]])
    chat = after_link(monkeypatch, tmp_path, "rejudge", [first, second, third])
    cf.judge(chat, "coherence", critical=False)
    cf.send(chat, "Where?")
    cf.judge(chat, "coherence")
    for call in report.judged_of(run.current(), "rejudge"):
        assert "local button" in call["before"]
        assert "score" not in call["before"]


def judge_after_button(monkeypatch, tmp_path, name, had_material):
    """The second reply has a source and a tool. The first might have neither."""
    tool = {"type": "event", "name": "DynamicPlanStepTriggered", "value": {"taskDialogId": "shop.GetOrder"}}
    link = message("More details here.")
    link["suggestedActions"] = {"actions": [{"type": "openUrl", "title": "Details", "value": "https://example.com"}]}
    first = [link]
    if had_material:
        first = [ANSWER, tool, link]
    turns = [
        {"note": "", "sent": None, "replies": []},
        {"note": "", "sent": message("Help?"), "replies": first},
        {"note": "", "sent": message("Can I cancel?"), "replies": [tool, ANSWER]},
    ]
    saved = {"judge": name, "result": scored(name, 5, "pass", "Helpful.")}
    # A call saved today keeps the agent's role for the judges that read it. The made-up agent has none.
    if "messages" in judges.JUDGES[name]["inputs"]:
        saved["given"] = {"role": ""}
    new_run(monkeypatch, "replay", tmp_path, judged_project())
    run.current()["recording"] = {"chats": [{"agent": "helper", "seed": 1, "turns": turns}], "judged": [saved]}
    chat = cf.start("helper")
    cf.send(chat, "Help?")
    cf.click(chat, "Details")
    cf.click(chat, "Details")
    assert cf.judge(chat, name) is None
    assert len(run.current()["checks"]) == 1
    assert run.current()["checks"][0]["result"] == "n/a"
    assert not run.current()["judged"]
    cf.send(chat, "Can I cancel?")
    if had_material:
        with pytest.raises(RuntimeError, match="^setup: .*local button"):
            cf.judge(chat, name)
    else:
        assert cf.judge(chat, name)[name + "_result"] == "pass"
    assert run.RUN["judge_calls"] == 0


def test_a_local_button_cannot_shift_groundedness_without_a_source(monkeypatch, tmp_path):
    judge_after_button(monkeypatch, tmp_path, "groundedness", True)
    judge_after_button(monkeypatch, tmp_path, "groundedness", False)


def test_a_local_button_cannot_shift_retrieval_without_a_source(monkeypatch, tmp_path):
    judge_after_button(monkeypatch, tmp_path, "retrieval", True)
    judge_after_button(monkeypatch, tmp_path, "retrieval", False)


def test_a_local_button_cannot_shift_tool_accuracy_without_a_tool(monkeypatch, tmp_path):
    judge_after_button(monkeypatch, tmp_path, "tool_call_accuracy", True)
    judge_after_button(monkeypatch, tmp_path, "tool_call_accuracy", False)
