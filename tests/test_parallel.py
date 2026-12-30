"""Parallel runs (pytest -n, with pytest-xdist): the counts every worker shares (shared.py), and a whole run of a
made-up project in two workers, whose results the controller gathers into one set of reports (run_end.py)."""

import json
import time

from chat_fakes import new_run
from plugin_fakes import FAKES_TEXT, make_project, run_folder_of

from csfoundryevals import run, shared

PARALLEL_TESTS = """import csfoundryevals as cf


def test_opening_hours():
    chat = cf.start("helper")
    cf.send(chat, "When do you open?")
    cf.expect_text_any(chat, ["9"])


def test_closing_hours():
    chat = cf.start("helper")
    cf.send(chat, "When do you close?")
    cf.expect_text_any(chat, ["17"])


def test_a_ticket():
    cf.writes("opens a ticket")
    chat = cf.start("helper")
    cf.send(chat, "Open a ticket")


def test_another_ticket():
    cf.writes("opens a ticket")
    chat = cf.start("helper")
    cf.send(chat, "Open another ticket")
"""
# The preflight writes a line each time it runs, so the test can count them.
COUNTED_PREFLIGHT = """

def counted_preflight(settings, folder, attended, agent_names=None, services=None):
    with open("preflights.txt", "a", encoding="utf-8") as file:
        file.write(str(agent_names) + "\\n")
    return []


preflight.preflight = counted_preflight
"""


def test_the_workers_share_their_counts_and_the_message_pacing(monkeypatch, tmp_path):
    new_run(monkeypatch, "live", tmp_path, {"schema": 1, "agents": {}})
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw0")
    assert shared.parallel()
    assert shared.add("judge_calls", 2, 3) is True
    assert shared.add("judge_calls", 2, 3) is False
    assert shared.add("judge_tokens", 500) is True
    assert shared.count("judge_calls") == 2 and shared.count("judge_tokens") == 500
    assert json.loads((tmp_path / "runs" / "test-run" / "shared.json").read_text(encoding="utf-8")) == {
        "judge_calls": 2,
        "judge_tokens": 500,
    }
    # Each message books the next free moment, gap_s after the last one.
    monkeypatch.setattr(time, "time", made_up_now)
    assert shared.message_wait(10) == 0
    assert shared.message_wait(10) == 10
    assert not (tmp_path / "runs" / "test-run" / "shared.lock").exists()
    # A lock left by a worker that stopped is taken after LOCK_WAIT_S.
    (tmp_path / "runs" / "test-run" / "shared.lock").write_text("", encoding="utf-8")
    monkeypatch.setattr(shared, "LOCK_WAIT_S", 0.1)
    assert shared.add("write_tests", 1, 1) is True
    monkeypatch.delenv("PYTEST_XDIST_WORKER")
    assert not shared.parallel() and run.RUN["write_tests"] == 1


def made_up_now():
    """The made-up clock of these tests."""
    return 1798020900.0


def test_a_run_in_two_workers_makes_one_set_of_reports(pytester, monkeypatch):
    folder = make_project(pytester, PARALLEL_TESTS)
    # The made-up agent may be in a test that writes, and one such test may run; messages 0.1 s apart.
    with open(folder / "csfoundryevals.toml", "a", encoding="utf-8") as file:
        file.write("writes_allowed = true\n\n[limits]\nmax_write_tests_per_run = 1\nmax_messages_per_minute = 600\n")
    (folder / "conftest.py").write_text(FAKES_TEXT + COUNTED_PREFLIGHT, encoding="utf-8")
    monkeypatch.setenv("CSFOUNDRYEVALS_LIVE", "1")
    result = pytester.runpytest_subprocess("--live", "-n", "2")
    # One ticket test may write, the other stops with a setup problem (2), which is fixed before the failed
    # check of test_closing_hours (1).
    assert result.ret == 2
    result.stdout.fnmatch_lines(["csfoundryevals: live run, exit code 2: a mistake in the settings or a test"])
    # The controller ran the preflight once, for every agent, before the workers started.
    assert (folder / "preflights.txt").read_text(encoding="utf-8") == "None\n"
    run_folder = run_folder_of(folder)
    run_data = json.loads((run_folder / "share" / "run.json").read_text(encoding="utf-8"))
    assert len(run_data["tests"]) == 4
    assert run_data["tests"]["tests/test_helper.py::test_opening_hours"] == {"result": "passed", "code": 0}
    assert run_data["tests"]["tests/test_helper.py::test_closing_hours"] == {"result": "failed", "code": 1}
    ticket_codes = []
    for name in ["test_a_ticket", "test_another_ticket"]:
        ticket_codes.append(run_data["tests"]["tests/test_helper.py::" + name]["code"])
    assert sorted(ticket_codes) == [0, 2]
    # The workers' parts are gathered and gone; the chats are in the private report; one row in the trend.
    assert not (run_folder / "workers").exists()
    assert "We open at 9." in (run_folder / "private" / "report.html").read_text(encoding="utf-8")
    assert len((folder / "runs" / "trend.csv").read_text(encoding="utf-8").splitlines()) == 2
