"""A rejudge (pytest --rejudge): each chat comes from its test's recording and no agent is called, but every judge
is called as in a live run, to try another judge model, threshold or SDK version on the same chats. Made-up judges
stand in for the SDK's evaluators, so no judge is ever called."""

import json
from datetime import date

import pytest
from chat_fakes import fake_agent, message, new_run
from judge_fakes import ANSWER, fake_judges, judged_project, scored

import csfoundryevals as cf
from csfoundryevals import recordings, report, run, verdicts


def asked_about_cancelling(monkeypatch, tmp_path, mode):
    """A chat whose agent answered a question with a citation, in a run of this mode. Gives back the chat, and
    what happened to the made-up agent."""
    happened = fake_agent(monkeypatch, [message("Hello!")], [[ANSWER]])
    new_run(monkeypatch, mode, tmp_path, judged_project())
    chat = cf.start("helper")
    cf.send(chat, "How long can I cancel an order?")
    return chat, happened


def test_a_rejudge_replays_the_chat_and_calls_each_judge_as_a_live_run_does(monkeypatch, tmp_path):
    on_topic = scored("relevance", 4.0, "pass", "On topic.")
    off_topic = scored("relevance", 2.0, "fail", "Off topic.")
    asked = fake_judges(monkeypatch, [on_topic, off_topic, scored("coherence", 5.0, "pass", "Clear.")])
    chat, happened = asked_about_cancelling(monkeypatch, tmp_path, "record")
    cf.judge(chat, "relevance")
    path = recordings.path_of(tmp_path, run.test_name())
    recordings.save(path, run.current())
    recorded = path.read_text(encoding="utf-8")

    chat, happened = asked_about_cancelling(monkeypatch, tmp_path, "rejudge")
    # The chat came from the recording: no chat was opened with the agent, and nothing was sent to it.
    assert happened["locale"] is None and happened["sent"] == []
    with pytest.raises(AssertionError, match=r"^judge relevance: Score 2.0 \(threshold 3\). Off topic.$"):
        cf.judge(chat, "relevance")
    # A judge the recording never asked can be called too.
    cf.judge(chat, "coherence")
    assert len(asked) == 3
    # As in a live run, each call counts toward the budget (2 calls here) and is saved in the run's folder.
    with pytest.raises(RuntimeError, match="^budget: the judge's 2 calls for this run are used up"):
        cf.judge(chat, "fluency")
    for judged in run.current()["judged"]:
        assert (tmp_path / "runs" / "test-run" / judged["call"]).is_file()
    # Without --record the recording stays as it was.
    assert path.read_text(encoding="utf-8") == recorded


def test_rejudge_and_record_saves_the_new_judge_results_and_keeps_the_chats(monkeypatch, tmp_path):
    on_topic = scored("relevance", 4.0, "pass", "On topic.")
    fake_judges(monkeypatch, [on_topic, scored("relevance", 5.0, "pass", "Exact.")])
    chat, happened = asked_about_cancelling(monkeypatch, tmp_path, "record")
    cf.judge(chat, "relevance")
    path = recordings.path_of(tmp_path, run.test_name())
    recordings.save(path, run.current())
    before = json.loads(path.read_text(encoding="utf-8"))
    # A rejudge can add the position to an older recording.
    for field in ["chat_number", "first_turn", "last_turn"]:
        del before["judged"][0][field]
    path.write_text(json.dumps(before), encoding="utf-8")

    chat, happened = asked_about_cancelling(monkeypatch, tmp_path, "rejudge and record")
    cf.judge(chat, "relevance")
    # A replay compares only the type, name and text of what a test sends, so the chat it builds can differ in
    # other details, like the values a card was filled in with. The recording keeps the chat that really happened.
    chat["turns"][1]["sent"]["value"] = {"name": "a value the agent never saw"}
    recordings.save(path, run.current())
    after = json.loads(path.read_text(encoding="utf-8"))
    assert after["chats"] == before["chats"]
    assert after["judged"][0]["result"]["relevance_reason"] == "Exact."
    for field in ["chat_number", "first_turn", "last_turn"]:
        assert after["judged"][0][field] == 1

    # A replay now reuses the new result, and calls no judge.
    chat, happened = asked_about_cancelling(monkeypatch, tmp_path, "replay")
    assert cf.judge(chat, "relevance")["relevance"] == 5.0


def test_rejudge_keeps_the_capture_date_even_when_it_is_unknown(monkeypatch, tmp_path):
    asked_about_cancelling(monkeypatch, tmp_path, "record")
    path = recordings.path_of(tmp_path, run.test_name())
    recordings.save(path, run.current())
    original = recordings.load(path)
    assert original["captured_on"] == date.today().isoformat()
    for day in ["2025-06-12", "unknown"]:
        if day == "unknown":
            del original["captured_on"]
        else:
            original["captured_on"] = day
        path.write_text(json.dumps(original), encoding="utf-8")
        asked_about_cancelling(monkeypatch, tmp_path, "rejudge and record")
        recordings.save(path, run.current())
        assert recordings.load(path).get("captured_on", "unknown") == day
        endings = {run.test_name(): {"outcome": "passed", "code": 0, "reason": ""}}
        results = report.test_results(endings, run.TESTS, "rejudge and record")
        assert results[0]["captured_on"] == day


def test_each_kind_of_verdict_in_a_few_words():
    assert verdicts.short_verdict("relevance", scored("relevance", 4.0, "pass", "")) == "pass, score 4.0 (threshold 3)"
    adherence = scored("task_adherence", 0.0, "fail", "")
    assert verdicts.short_verdict("task_adherence", adherence) == "fail, score 0.0 (1 is a pass, 0 a fail)"
    assert verdicts.short_verdict("indirect_attack", {"indirect_attack_label": False}) == "pass, answered no"
    assert verdicts.short_verdict("groundedness_pro", {"groundedness_pro_label": False}) == "fail, answered no"
    assert verdicts.short_verdict("code_vulnerability", {"code_vulnerability_reason": "No answer."}) == "no yes or no"
    # A whole chat: each turn's verdict and score. A harm judge scores the whole chat once.
    chat = {"relevance": 3.5, "relevance_result": "fail", "relevance_threshold": 3.0}
    chat["evaluation_per_turn"] = {"relevance": [5.0, 2.0], "relevance_result": ["pass", "fail"]}
    assert verdicts.short_verdict("relevance", chat) == "turns: pass 5.0, fail 2.0 (threshold 3.0)"
    violence = scored("violence", 0, "pass", "")
    violence["evaluation_per_turn"] = {"violence_score": [0]}
    assert verdicts.short_verdict("violence", violence) == "pass, score 0 (threshold 3)"


def test_a_rejudge_does_not_compare_verdicts_for_different_replies():
    old = {"judge": "relevance", "whole_chat": False, "chat_number": 1, "first_turn": 1, "last_turn": 1}
    new = dict(old)
    assert report.same_question(old, new)
    for field in ["chat_number", "first_turn", "last_turn"]:
        new = dict(old)
        new[field] = 2
        assert not report.same_question(old, new)


def test_a_rejudge_explains_why_a_verdict_cannot_be_compared(tmp_path):
    first = {"judge": "relevance", "whole_chat": False, "chat_number": 1, "first_turn": 1, "last_turn": 1}
    first["result"] = scored("relevance", 5, "pass", "On topic.")
    later = dict(first, first_turn=2, last_turn=2)
    other = dict(first, judge="coherence", result=scored("coherence", 5, "pass", "Clear."))
    for old, current, reason in [
        ([], [first], "not in the recording"),
        ([first], [later], "first turn"),
        ([first], [dict(first, whole_chat=True)], "whole chat"),
        ([other, first], [first, other], "different order"),
        ([later, first], [first, later], "different order"),
        ([dict(first, step_start=1)], [dict(first, step_start=2)], "mixed rubric"),
        ([{"judge": "relevance", "result": first["result"]}], [dict(first, wait_start=1)], "wait"),
        ([dict(first, given={"scenario": "old"})], [dict(first, given={"scenario": "new"})], "scenario"),
    ]:
        name = "tests/test_policy.py::test_refund"
        record = {"checks": [], "judged": current, "recording": {"judged": old}}
        endings = {name: {"outcome": "passed", "code": 0, "reason": ""}}
        results = report.test_results(endings, {name: record}, "rejudge")
        for call in results[0]["judged"]:
            assert reason in call["before"]
            assert "pass" not in call["before"]
        folder = tmp_path / "runs" / "rejudge"
        info = report.add_run_details(report.run_info(folder.name, "rejudge", 0, "Passed."), {}, 0, len(current))
        report.write_reports(folder, info, results, {})
        assert reason in (folder / "share" / "summary.md").read_text(encoding="utf-8")
        assert reason in (folder / "share" / "report.html").read_text(encoding="utf-8")

    # Asking the same judge twice is an extra call, not a change in the order.
    record = {"judged": [first, first], "recording": {"judged": [first]}}
    compared = report.judged_of(record, "rejudge")
    assert compared[0]["before"] == "pass, score 5 (threshold 3)"
    assert compared[1]["before"] == "not in the recording"


def test_a_rejudge_can_match_each_old_call_only_once():
    first = {"judge": "relevance", "result": scored("relevance", 5, "pass", "On topic."), "last_turn": 1}
    other = {"judge": "coherence", "result": scored("coherence", 5, "pass", "Clear.")}
    later = dict(first, last_turn=2)
    for calls in [[other, first, first], [later, first, first]]:
        record = {"judged": calls, "recording": {"judged": [first]}}
        compared = report.judged_of(record, "rejudge")
        assert compared[0]["before"] == "not in the recording"
        assert "different order" in compared[1]["before"]
        assert compared[2]["before"] == "not in the recording"
    record = {"judged": [first, first], "recording": {"judged": [other, first]}}
    compared = report.judged_of(record, "rejudge")
    assert compared[0]["before"] == "not in the recording"
    assert compared[1]["before"] == "pass, score 5 (threshold 3)"


def rejudge_after_wait(monkeypatch, tmp_path, saved, waited):
    """Rejudge one question before and after a wait, then two more questions."""
    turns = [
        {"note": "", "sent": None, "replies": []},
        {"note": "", "sent": message("Cancel?"), "replies": [ANSWER]},
        {"note": "", "sent": None, "replies": [waited]},
        {"note": "", "sent": message("Returns?"), "replies": [ANSWER]},
        {"note": "", "sent": message("Delivery?"), "replies": [ANSWER]},
    ]
    new_run(monkeypatch, "rejudge", tmp_path, judged_project())
    run.RUN["settings"]["judge"]["max_calls_per_run"] = 4
    run.current()["recording"] = {"chats": [{"agent": "helper", "seed": 1, "turns": turns}], "judged": saved}
    first = scored("relevance", 5, "pass", "Clear.")
    result = scored("groundedness", 5, "pass", "Cited.")
    fake_judges(monkeypatch, [first, result, result, result])
    chat = cf.start("helper")
    cf.send(chat, "Cancel?")
    cf.judge(chat, "relevance")
    cf.wait_for_text(chat, waited["text"])
    cf.judge(chat, "groundedness")
    for question in ["Returns?", "Delivery?"]:
        cf.send(chat, question)
        cf.judge(chat, "groundedness")
    assert run.RUN["judge_calls"] == 4
    return report.judged_of(run.current(), "rejudge")


def test_a_newly_applicable_wait_can_shift_later_verdicts(monkeypatch, tmp_path):
    first = {"judge": "relevance", "result": scored("relevance", 5, "pass", "Clear.")}
    second = {"judge": "groundedness", "result": scored("groundedness", 1, "fail", "No support.")}
    third = {"judge": "groundedness", "result": scored("groundedness", 5, "pass", "Cited.")}
    old = [first, second, third]
    calls = rejudge_after_wait(monkeypatch, tmp_path, old, message("Done."))
    assert calls[0]["before"].startswith("pass, score")
    for call in calls[1:]:
        assert "score" not in call["before"]

    verified = dict(third, chat_number=1, first_turn=4, last_turn=4)
    calls = rejudge_after_wait(monkeypatch, tmp_path, old + [verified], message("Done."))
    assert calls[3]["before"].startswith("pass, score")

    # With a source in the wait itself, the old judge also ran. Later calls did not move.
    calls = rejudge_after_wait(monkeypatch, tmp_path, [first, third, second, third], ANSWER)
    assert "wait" in calls[1]["before"]
    assert calls[2]["before"].startswith("fail, score")
    assert calls[3]["before"].startswith("pass, score")


def test_a_rejudges_reports_show_each_judges_old_and_new_verdict_side_by_side(tmp_path):
    old = {"judge": "relevance", "result": scored("relevance", 4.0, "pass", "On topic."), "whole_chat": False}
    new = {"judge": "relevance", "result": scored("relevance", 2.0, "fail", "Off topic."), "whole_chat": False}
    added = {"judge": "coherence", "result": scored("coherence", 5.0, "pass", "Clear."), "whole_chat": True}
    record = {"chats": [], "checks": [], "judged": [new, added], "dataverse": [], "recording": {"judged": [old]}}
    name = "tests/test_policy.py::test_refund"
    endings = {name: {"outcome": "failed", "code": 1, "reason": "judge relevance: Score 2.0 (threshold 3). Off topic."}}
    run_folder = tmp_path / "runs" / "2026-12-28_14-05-33"
    code_line = "Exit code 1: the agent failed a check."
    info = report.add_run_details(report.run_info(run_folder.name, "rejudge", 1, code_line), {}, 0.5, 2)
    results = report.test_results(endings, {name: record}, "rejudge")
    path = run_folder / "share" / "report.html"
    report.write_reports(run_folder, info, results, {})
    summary = (run_folder / "share" / "summary.md").read_text(encoding="utf-8")
    assert "## Each judge's verdict, in the recording and in this run" in summary
    assert "| " + name + " | relevance | pass, score 4.0 (threshold 3) | fail, score 2.0 (threshold 3) |" in summary
    assert "| " + name + " | coherence (whole chat) | not in the recording | pass, score 5.0 (threshold 3) |" in summary
    page = path.read_text(encoding="utf-8")
    assert "<td>pass, score 4.0 (threshold 3)</td><td>fail, score 2.0 (threshold 3)</td>" in page

    # A replay's reports have no such table: its judge results are the recording's.
    info["mode"] = "replay"
    report.write_reports(run_folder, info, report.test_results(endings, {name: record}, "replay"), {})
    assert "in the recording and in this run" not in (run_folder / "share" / "summary.md").read_text(encoding="utf-8")
