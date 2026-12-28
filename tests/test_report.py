"""The run's reports (report.py): summary.md and report.html, masked and escaped, and the clean-up of old private
folders."""

import time

from csfoundry import masking, report

ENDINGS = {
    "tests/test_policy.py::test_cancel_window": {"outcome": "passed", "code": 0, "reason": ""},
    "tests/test_policy.py::test_refund": {
        "outcome": "failed",
        "code": 1,
        "reason": "expect_text_any: Expected one of: 30 days. Found none of them. Mail <b>learner@contoso.com</b>.",
    },
    "tests/test_policy.py::test_sign_in": {"outcome": "failed", "code": 3, "reason": "sign-in: made-up problem"},
    "tests/test_policy.py::test_later": {"outcome": "skipped", "code": 0, "reason": ""},
}
TURNS = [
    {"note": "open a new chat", "sent": None, "replies": [{"type": "message", "text": "Hello!", "received_ms": 900}]},
    {
        "note": "type 'Refund?'",
        "sent": {"type": "message", "text": "Refund?"},
        "replies": [{"type": "message", "text": "Within 14 days.", "received_ms": 2100}],
    },
]
TESTS = {
    "tests/test_policy.py::test_refund": {
        "chats": [{"agent": {"name": "policy"}, "turns": TURNS}],
        "checks": [
            {"check": "expect_text_any", "result": "fail", "reason": "Expected one of: 30 days.", "critical": True}
        ],
        "judged": [{"judge": "relevance", "result": {}, "call": "private/judge_calls/1_relevance.json"}],
        "dataverse": [],
    }
}


def test_the_summary_lists_what_did_not_pass_first(tmp_path):
    run_folder = tmp_path / "runs" / "2026-12-28_14-05-33"
    report.write_reports(run_folder, "replay", "Exit code 3: a sign-in problem.", ENDINGS, TESTS, [])
    summary = (run_folder / "summary.md").read_text(encoding="utf-8")
    assert summary.startswith("# csfoundry run 2026-12-28_14-05-33\n\nMode: replay. Exit code 3: a sign-in problem.\n")
    assert "Tests: 1 passed, 1 failed, 1 stopped by a problem, 1 skipped." in summary
    assert "- failed: tests/test_policy.py::test_refund: expect_text_any: Expected one of: 30 days." in summary
    assert "- stopped: tests/test_policy.py::test_sign_in: sign-in: made-up problem" in summary
    assert "- skipped: tests/test_policy.py::test_later" in summary
    assert "learner@contoso.com" not in summary  # masked, like everything csfoundry writes


def test_the_html_report_shows_each_test_with_its_checks_and_chats(tmp_path):
    run_folder = tmp_path / "runs" / "2026-12-28_14-05-33"
    (run_folder / "private" / "judge_calls").mkdir(parents=True)
    (run_folder / "private" / "judge_calls" / "1_relevance.json").write_text("{}", encoding="utf-8")
    path = report.write_reports(run_folder, "live", "Exit code 3: a sign-in problem.", ENDINGS, TESTS, [])
    page = path.read_text(encoding="utf-8")
    assert "<td>expect_text_any</td><td>fail</td><td>Expected one of: 30 days.</td>" in page
    assert "<h3>Chat 1 with agent policy</h3>" in page
    assert "Turn 1: type &#x27;Refund?&#x27; | first reply after 2.1 s | done after 2.1 s" in page
    assert "<a href='private/judge_calls/1_relevance.json'>relevance</a>" in page
    # Masked first, then escaped: the agent's words can't add HTML, and an e-mail address never shows.
    assert "Mail &lt;b&gt;&lt;email&gt;&lt;/b&gt;." in page
    assert "learner@contoso.com" not in page
    assert masking.mask_text("learner@contoso.com") == "<email>"


def test_old_private_folders_are_deleted_and_reports_stay(tmp_path):
    runs = tmp_path / "runs"
    old = runs / "2020-01-01_09-00-00"
    new = runs / time.strftime("%Y-%m-%d_%H-%M-%S")
    for run_folder in [old, new]:
        (run_folder / "private" / "judge_calls").mkdir(parents=True)
        (run_folder / "report.html").write_text("report", encoding="utf-8")
    assert report.remove_old_private_folders(runs, 30) == 1
    assert not (old / "private").exists() and (old / "report.html").is_file()
    assert (new / "private").is_dir()
    assert report.remove_old_private_folders(runs, None) == 0
