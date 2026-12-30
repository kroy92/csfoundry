"""The run's reports and files (report.py, report_summary.py, report_html.py, history.py, junit.py,
calibration.py, cli_run.py): share/ without chat text, private/ with it, the history and trend, junit.xml, the
calibration against a person's grades, csfoundryevals report, and the clean-up of old private folders. Everything is
masked and escaped."""

import json
import time
import xml.etree.ElementTree as ElementTree

from csfoundryevals import calibration, cli, history, masking, report

ENDINGS = {
    "tests/test_policy.py::test_cancel_window": {"outcome": "passed", "code": 0, "reason": "", "seconds": 2.5},
    "tests/test_policy.py::test_refund": {
        "outcome": "failed",
        "code": 1,
        "reason": "expect_text_any: Expected one of: 30 days. Found none of them. Mail <b>learner@contoso.com</b>.",
    },
    "tests/test_policy.py::test_sign_in": {"outcome": "failed", "code": 3, "reason": "sign-in: made-up problem"},
    "tests/test_policy.py::test_later": {"outcome": "skipped", "code": 0, "reason": ""},
    "tests/test_policy.py::test_bug": {"outcome": "known defect", "code": 0, "reason": "known defect (BUG-12): ..."},
}
TURNS = [
    {"note": "open a new chat", "sent": None, "replies": [{"type": "message", "text": "Hello!", "received_ms": 900}]},
    {
        "note": "type 'Refund?'",
        "sent": {"type": "message", "text": "Refund?"},
        "replies": [{"type": "message", "text": "Within 14 days.", "received_ms": 2100}],
    },
]
RELEVANCE = {"relevance": 4.0, "relevance_result": "pass", "relevance_threshold": 3, "relevance_reason": "Close."}
RELEVANCE["relevance_properties"] = {"total_tokens": 1200}
TESTS = {
    "tests/test_policy.py::test_refund": {
        "chats": [{"agent": {"name": "policy"}, "turns": TURNS}],
        "checks": [
            {"check": "expect_text_any", "result": "fail", "reason": "Expected one of: 30 days.", "critical": True},
            {"check": "judge relevance", "result": "pass", "reason": "Score 4.0.", "critical": True},
        ],
        "judged": [{"judge": "relevance", "result": RELEVANCE, "call": "private/judge_calls/1_relevance.json"}],
        "recording": None,
    }
}
TESTS["tests/test_policy.py::test_refund"]["checks"][1]["triage"] = "needs review"


def made_run(tmp_path, mode, share_chat_text=False):
    """A finished run's info, results and chats, from ENDINGS and TESTS. Gives back (run folder, info, results,
    chats)."""
    run_folder = tmp_path / "runs" / "2026-12-28_14-05-33"
    info = report.run_info(run_folder.name, mode, 3, "Exit code 3: a sign-in problem.")
    settings = {"privacy": {"share_chat_text": share_chat_text}}
    info = report.add_run_details(info, settings, 1.5, 1)
    results = report.test_results(ENDINGS, TESTS, mode)
    return run_folder, info, results, report.chats_of(TESTS)


def test_the_summary_lists_what_did_not_pass_first(tmp_path):
    run_folder, info, results, chats = made_run(tmp_path, "live")
    report.write_reports(run_folder, info, results, chats)
    summary = (run_folder / "share" / "summary.md").read_text(encoding="utf-8")
    assert summary.startswith(
        "# csfoundryevals run 2026-12-28_14-05-33\n\nMode: live. Exit code 3: a sign-in problem.\n"
    )
    tests_line = "Tests: 1 passed, 1 failed, 1 stopped by a problem, 1 skipped, 1 known defect(s), which don't fail"
    assert tests_line + " the run." in summary
    assert "Judges: 1 calls, 1200 tokens in this run." in summary
    assert "- failed: tests/test_policy.py::test_refund: expect_text_any: Expected one of: 30 days." in summary
    assert "- stopped: tests/test_policy.py::test_sign_in: sign-in: made-up problem" in summary
    assert "- known defect: tests/test_policy.py::test_bug: known defect (BUG-12): ..." in summary
    assert "- needs review: tests/test_policy.py::test_refund: judge relevance: Score 4.0." in summary
    row = "| tests/test_policy.py::test_refund | failed | 1 fail | relevance: pass (needs review) |"
    assert row in summary
    assert "| relevance | 1 | 1 | 0 | 0 | 1 | 0 | 1200 |" in summary
    assert "learner@contoso.com" not in summary  # masked, like everything csfoundryevals writes


def test_the_shared_report_has_no_chat_text_and_the_private_one_has_it_all(tmp_path):
    run_folder, info, results, chats = made_run(tmp_path, "live")
    path = report.write_reports(run_folder, info, results, chats)
    assert path == run_folder / "private" / "report.html"
    private = path.read_text(encoding="utf-8")
    shared = (run_folder / "share" / "report.html").read_text(encoding="utf-8")
    for page in [private, shared]:
        assert "<td>expect_text_any</td><td>fail</td><td>Expected one of: 30 days.</td>" in page
        # Masked first, then escaped: the agent's words can't add HTML, and an e-mail address never shows.
        assert "Mail &lt;b&gt;&lt;email&gt;&lt;/b&gt;." in page
        assert "learner@contoso.com" not in page
    assert "<h3>Chat 1 with agent policy</h3>" in private
    assert "Turn 1: type &#x27;Refund?&#x27; | first reply after 2.1 s | done after 2.1 s" in private
    assert "<a href='judge_calls/1_relevance.json'>relevance</a>" in private
    assert "Within 14 days." not in shared and "judge_calls" not in shared
    assert json.loads((run_folder / "private" / "chats.json").read_text(encoding="utf-8"))[
        "tests/test_policy.py::test_refund"
    ]
    # A project that shares chat text shows the chats in the shared report too, but never the judge calls.
    run_folder, info, results, chats = made_run(tmp_path, "live", share_chat_text=True)
    report.write_reports(run_folder, info, results, chats)
    shared = (run_folder / "share" / "report.html").read_text(encoding="utf-8")
    assert "Within 14 days." in shared and "judge_calls" not in shared
    assert masking.mask_text("learner@contoso.com") == "<email>"


def test_each_run_adds_to_the_history_and_the_trend(tmp_path):
    run_folder, info, results, chats = made_run(tmp_path, "live")
    runs = tmp_path / "runs"
    history.add_run(runs, info, results)
    history.add_run(runs, info, results)
    lines = (runs / "history.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 10
    first = json.loads(lines[1])
    assert first["test"] == "tests/test_policy.py::test_refund" and first["triage"] == "needs review"
    assert first["judges"] == ["relevance: pass, score 4.0 (threshold 3)"]
    rows = history.last_rows(runs, 10)
    assert len(rows) == 2
    assert rows[0]["tests"] == "5" and rows[0]["passed"] == "1" and rows[0]["known_defects"] == "1"
    assert rows[0]["pass_rate"] == "0.4" and rows[0]["judge_tokens"] == "1200" and rows[0]["needs_review"] == "1"
    report.write_reports(run_folder, info, results, chats)
    summary = (run_folder / "share" / "summary.md").read_text(encoding="utf-8")
    assert "As expected, out of all tests: 2/5 · 2/5" in summary
    assert history.last_rows(tmp_path / "nothing", 10) == []


def test_junit_xml_has_a_test_case_for_each_test(tmp_path):
    run_folder, info, results, chats = made_run(tmp_path, "replay")
    report.write_reports(run_folder, info, results, chats)
    suites = ElementTree.fromstring((run_folder / "share" / "junit.xml").read_text(encoding="utf-8"))
    assert suites.get("tests") == "5" and suites.get("failures") == "1" and suites.get("errors") == "1"
    assert suites.get("skipped") == "2"
    cases = {}
    for case in suites.iter("testcase"):
        cases[case.get("name")] = case
    assert cases["test_cancel_window"].get("time") == "2.5"
    assert cases["test_refund"].find("failure").get("message").startswith("expect_text_any: Expected one of")
    assert cases["test_sign_in"].find("error").get("type") == "exit code 3"
    properties = {}
    for found in cases["test_refund"].iter("property"):
        properties[found.get("name")] = found.get("value")
    assert properties["judge relevance"] == "pass, score 4.0 (threshold 3)"
    assert properties["triage"] == "needs review" and properties["severity"] == "major"


def test_grades_show_how_often_each_judge_agrees_with_a_person(tmp_path):
    run_folder, info, results, chats = made_run(tmp_path, "replay")
    grades = "test,judge,grade\ntests/test_policy.py::test_refund,relevance,fail\n"
    grades = grades + "tests/test_policy.py::test_gone,relevance,pass\n"
    (tmp_path / "grades.csv").write_text(grades, encoding="utf-8")
    agreement = calibration.agreement_of(tmp_path, results)
    assert agreement["rows"] == [["relevance", "1", "0", "0%"]]
    assert agreement["disagree"] == ["- tests/test_policy.py::test_refund: judge relevance said pass, a person fail"]
    report.write_reports(run_folder, info, results, chats)
    summary = (run_folder / "share" / "summary.md").read_text(encoding="utf-8")
    assert "## How often each judge agrees with a person (grades.csv)" in summary
    assert "| relevance | 1 | 0 | 0% |" in summary
    # A grade must be pass or fail, and the columns test, judge and grade.
    (tmp_path / "grades.csv").write_text("test,judge,grade\nt,relevance,good\n", encoding="utf-8")
    assert calibration.read_grades(tmp_path) == ([], "grades.csv row 1: grade 'good' must be pass or fail")
    (tmp_path / "grades.csv").write_text("test,score\nt,4\n", encoding="utf-8")
    assert calibration.read_grades(tmp_path)[1] == "grades.csv: needs the columns test, judge and grade"
    assert calibration.agreement_of(tmp_path / "nothing", results) is None


def test_csfoundry_report_writes_a_run_again_and_compares_two(tmp_path, capsys):
    run_folder, info, results, chats = made_run(tmp_path, "replay")
    report.write_reports(run_folder, info, results, chats)
    (run_folder / "share" / "summary.md").unlink()
    assert cli.main(["report", str(tmp_path / "runs" / "latest")]) == 0
    assert (run_folder / "share" / "summary.md").is_file()
    # A later run where the refund test passed and its judge said fail.
    later = tmp_path / "runs" / "2026-12-29_09-00-00"
    changed = json.loads(json.dumps(results))
    changed[1]["result"] = "passed"
    changed[1]["judged"][0]["verdict"] = "fail, score 2.0 (threshold 3)"
    report.write_json(later / "share" / "run.json", dict(info, run=later.name))
    report.write_json(later / "share" / "results.json", changed)
    assert cli.main(["report", str(run_folder), "--compare", str(later)]) == 0
    compared = (run_folder / "share" / "compare.md").read_text(encoding="utf-8")
    assert "| tests/test_policy.py::test_refund | failed | passed |" in compared
    row = "| tests/test_policy.py::test_refund | relevance | pass, score 4.0 (threshold 3) | fail, score 2.0"
    assert row in compared
    assert cli.main(["report"]) == 2
    assert cli.main(["report", str(tmp_path / "nowhere")]) == 2
    assert "No finished run at" in capsys.readouterr().out


def test_old_private_folders_are_deleted_and_reports_stay(tmp_path):
    runs = tmp_path / "runs"
    old = runs / "2020-01-01_09-00-00"
    new = runs / time.strftime("%Y-%m-%d_%H-%M-%S")
    for run_folder in [old, new]:
        (run_folder / "private" / "judge_calls").mkdir(parents=True)
        (run_folder / "share").mkdir(parents=True)
        (run_folder / "share" / "report.html").write_text("report", encoding="utf-8")
    (runs / "trend.csv").write_text("run\n", encoding="utf-8")
    assert report.remove_old_private_folders(runs, 30) == 1
    assert not (old / "private").exists() and (old / "share" / "report.html").is_file()
    assert (new / "private").is_dir()
    assert report.remove_old_private_folders(runs, None) == 0
