"""A rejudge (pytest --rejudge): each chat comes from its test's recording and no agent is called, but every judge
is called as in a live run, to try another judge model, threshold or SDK version on the same chats. Made-up judges
stand in for the SDK's evaluators, so no judge is ever called."""

import json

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

    chat, happened = asked_about_cancelling(monkeypatch, tmp_path, "rejudge and record")
    cf.judge(chat, "relevance")
    # A replay compares only the type, name and text of what a test sends, so the chat it builds can differ in
    # other details, like the values a card was filled in with. The recording keeps the chat that really happened.
    chat["turns"][1]["sent"]["value"] = {"name": "a value the agent never saw"}
    recordings.save(path, run.current())
    after = json.loads(path.read_text(encoding="utf-8"))
    assert after["chats"] == before["chats"]
    assert after["judged"][0]["result"]["relevance_reason"] == "Exact."

    # A replay now reuses the new result, and calls no judge.
    chat, happened = asked_about_cancelling(monkeypatch, tmp_path, "replay")
    assert cf.judge(chat, "relevance")["relevance"] == 5.0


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
