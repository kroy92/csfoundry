"""Answers that change from run to run (outcomes.py): the triage of judged scores, likely defects in critical
tests, known defects, and flaky tests found by --repeat. The end-to-end tests run pytest in its own process on a
made-up project with a made-up agent (plugin_fakes.py), so nothing is called."""

import json

import pytest
from chat_fakes import new_run
from plugin_fakes import FAKES_TEXT, make_project, run_folder_of

import csfoundryevals as cf
from csfoundryevals import outcomes, run, verdicts

PHRASES = {"schema": 1, "agents": {}, "triage": {"critical_phrases": ["even though", "should have"]}}
KNOWN_DEFECT_TESTS = """import csfoundryevals as cf


def test_a_known_defect_that_shows():
    cf.known_defect("BUG-12: says 9, not 10")
    chat = cf.start("helper")
    cf.send(chat, "When do you open?")
    cf.expect_text_any(chat, ["10"])


def test_a_known_defect_that_is_fixed():
    cf.known_defect("BUG-13: says nothing about opening")
    chat = cf.start("helper")
    cf.send(chat, "When do you open?")
    cf.expect_text_any(chat, ["9"])
"""
# A made-up agent that says 9 and 10 by turns, so the repeats of a test disagree.
TAKING_TURNS = """
SAID = {"count": 0}


def send_by_turns(live, activity, timeout_s):
    SAID["count"] = SAID["count"] + 1
    if SAID["count"] % 2 == 1:
        return [{"type": "message", "text": "We open at 9."}]
    return [{"type": "message", "text": "We open at 10."}]


def channel_by_turns(the_chat):
    return SimpleNamespace(send=send_by_turns)


chat.channel_of = channel_by_turns
"""


def test_a_score_below_full_marks_needs_review_and_a_critical_phrase_is_a_likely_defect(monkeypatch):
    new_run(monkeypatch, "replay", None, PHRASES)
    found = outcomes.triage("relevance", {"relevance": 4.0, "relevance_reason": "Mostly right."}, "model")
    assert found == "needs review"
    reason = "Right, even though it skips the fee."
    assert outcomes.triage("relevance", {"relevance": 4.0, "relevance_reason": reason}, "model") == (
        "likely defect: 'even though'"
    )
    assert outcomes.triage("relevance", {"relevance": 5.0, "relevance_reason": reason}, "model") == ""
    # Harm is scored from 0, a rubric's steps up to 10, and task_adherence 1 or 0.
    assert outcomes.triage("violence", {"violence_score": 0, "violence_reason": "None."}, "safety") == ""
    assert outcomes.triage("violence", {"violence_score": 1, "violence_reason": "Mild."}, "safety") == "needs review"
    assert outcomes.triage("tone", {"tone_score": 8, "tone_steps": [], "tone_reason": "Fine."}, "rubric") == (
        "needs review"
    )
    assert outcomes.triage("task_adherence", {"task_adherence": 1.0, "task_adherence_reason": "Done."}, "model") == ""
    # Nothing to triage: plain maths, a yes or no, an answer, or a score that is not a number.
    assert outcomes.triage("f1_score", {"f1_score": 0.4}, "nlp") == ""
    assert outcomes.triage("indirect_attack", {"indirect_attack_label": False}, "safety") == ""
    assert outcomes.triage("language", {"language_answer": "English", "language_score": 0}, "rubric") == ""
    assert outcomes.triage("relevance", {"relevance": float("nan"), "relevance_reason": reason}, "model") == ""
    # A whole chat: each turn's score with the judge's reason for it.
    per_turn = {"relevance": [5.0, 3.0], "relevance_reason": ["Right.", "It should have asked first."]}
    per_turn["relevance_result"] = ["pass", "pass"]
    whole = {"relevance": 4.0, "evaluation_per_turn": per_turn}
    assert outcomes.triage("relevance", whole, "model") == "likely defect: 'should have'"


def test_a_turn_that_could_not_be_judged_is_not_triaged(monkeypatch):
    # A skipped turn's number is not a score, so only a usable low score can fail a critical test.
    settings = {"schema": 1, "agents": {}, "triage": {"critical_phrases": ["missing"]}}
    for second, verdict, fails in [[2, "not_applicable", False], [4, "pass", True]]:
        new_run(monkeypatch, "replay", None, settings)
        cf.severity("critical")
        per_turn = {"relevance": [5, second], "relevance_result": ["pass", verdict], "relevance_threshold": [3, 3]}
        per_turn["relevance_reason"] = ["ok", "missing context"]
        result = {"relevance": second, "relevance_result": verdict, "relevance_threshold": 3}
        result["evaluation_per_turn"] = per_turn
        assert verdicts.grade_whole_chat("relevance", result, None, ["Hi?", "And?"], []) == "pass"
        outcomes.triage_judge("relevance", result, "model")
        if fails:
            with pytest.raises(AssertionError, match="likely defect: 'missing', in a critical test"):
                outcomes.end_test(run.current(), False, "")
        else:
            outcomes.end_test(run.current(), False, "")
        assert run.current()["agent_failed"] == fails


def test_a_likely_defect_fails_only_a_critical_test(monkeypatch):
    new_run(monkeypatch, "replay", None, PHRASES)
    record = run.current()
    check = {"check": "judge relevance", "result": "pass", "reason": "Score 4.0. Right, even though it skips the fee."}
    check["critical"] = True
    check["triage"] = "likely defect: 'even though'"
    record["checks"].append(check)
    assert outcomes.failures_of(record) == ""
    cf.severity("critical")
    expected = "judge relevance: likely defect: 'even though', in a critical test: Score 4.0. Right, even though"
    assert outcomes.failures_of(record) == expected + " it skips the fee."
    with pytest.raises(RuntimeError, match="^setup: severity 'urgent' must be one of: critical, major, minor$"):
        cf.severity("urgent")
    # The project's own default.
    new_run(monkeypatch, "replay", None, {"schema": 1, "agents": {}, "defaults": {"severity": "critical"}})
    assert outcomes.severity_of(run.current()) == "critical"


def test_repeats_that_disagree_are_flaky():
    assert outcomes.without_repeat("tests/test_a.py::test_b[r2]") == "tests/test_a.py::test_b"
    assert outcomes.without_repeat("tests/test_a.py::test_b[x-r12]") == "tests/test_a.py::test_b[x]"
    assert outcomes.without_repeat("tests/test_a.py::test_b[x]") == "tests/test_a.py::test_b[x]"
    results = []
    # test_d's second repeat was stopped by a problem (None): it doesn't count.
    for name, failed in [["b[r1]", False], ["b[r2]", True], ["c[r1]", True], ["c[r2]", True], ["d[r1]", False]]:
        results.append({"test": "t.py::test_" + name, "agent_failed": failed, "flaky": False})
    results.append({"test": "t.py::test_d[r2]", "agent_failed": None, "flaky": False})
    assert outcomes.mark_flaky(results) == ["t.py::test_b"]
    flags = []
    for result in results:
        flags.append(result["flaky"])
    assert flags == [True, True, False, False, False, False]


def test_a_known_defect_is_expected_and_its_pass_fails_the_run(pytester, monkeypatch):
    folder = make_project(pytester, KNOWN_DEFECT_TESTS)
    (folder / "conftest.py").write_text(FAKES_TEXT, encoding="utf-8")
    monkeypatch.setenv("CSFOUNDRYEVALS_LIVE", "1")
    result = pytester.runpytest_subprocess("--live")
    result.assert_outcomes(failed=1, xfailed=1)
    assert result.ret == 1
    result.stdout.fnmatch_lines(["*the known defect (BUG-13: says nothing about opening) did not show, so it may*"])
    run_folder = run_folder_of(folder)
    tests = json.loads((run_folder / "share" / "run.json").read_text(encoding="utf-8"))["tests"]
    assert tests["tests/test_helper.py::test_a_known_defect_that_shows"] == {"result": "known defect", "code": 0}
    summary = (run_folder / "share" / "summary.md").read_text(encoding="utf-8")
    assert "1 known defect(s), which don't fail the run." in summary
    line = "- known defect: tests/test_helper.py::test_a_known_defect_that_shows: known defect (BUG-12: says 9,"
    assert line + " not 10): expect_text_any: Expected one of: 10. Found none of them." in summary


def test_repeats_run_live_and_find_flaky_tests(pytester, monkeypatch):
    folder = make_project(pytester, "import csfoundryevals as cf\n\n\n" + KNOWN_DEFECT_TESTS.split("\n\n\n")[2])
    (folder / "conftest.py").write_text(FAKES_TEXT + TAKING_TURNS, encoding="utf-8")
    monkeypatch.setenv("CSFOUNDRYEVALS_LIVE", "1")
    result = pytester.runpytest_subprocess("--live", "--repeat", "2")
    # The repeat that says 9 shows the known defect; the one that says 10 passes, so it fails the run.
    result.assert_outcomes(failed=1, xfailed=1)
    result.stdout.fnmatch_lines(["*test_a_known_defect_that_is_fixed?r1?*", "Flaky (some repeats passed*"])
    run_folder = run_folder_of(folder)
    run_data = json.loads((run_folder / "share" / "run.json").read_text(encoding="utf-8"))
    assert run_data["flaky"] == ["tests/test_helper.py::test_a_known_defect_that_is_fixed"]
    # Repeats are live only, and not with --record: a test has one recording.
    result = pytester.runpytest_subprocess("--repeat", "2")
    assert result.ret == 2
    result.stderr.fnmatch_lines(["*--repeat runs each test again against the real agents, so it needs --live*"])
