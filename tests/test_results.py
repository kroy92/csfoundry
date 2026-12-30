"""Results a person can trust (pytest_plugin.py, checks.py, chat.py):
- every check runs, and the test fails at its end with each failed check listed;
- critical=False only reports a failure;
- every chat is checked for an error reply;
- a throttled reply is a service problem;
- pytest's own exit codes become 2, and run.json is written;
- the preflight checks only the agents the chosen tests start.
The end-to-end tests run pytest in its own process on a made-up project with a made-up agent (plugin_fakes.py),
so nothing is called."""

import json
from types import SimpleNamespace

import pytest
from chat_fakes import made_chat, message, new_run
from plugin_fakes import FAKES_TEXT, make_project, run_folder_of

import csfoundryevals as cf
from csfoundryevals import preflight, project

CHECKS_TEXT = """import csfoundryevals as cf


def test_opening_hours():
    chat = cf.start("helper")
    cf.send(chat, "When do you open?")
    cf.expect_text_any(chat, ["10"])
    cf.expect_text_all(chat, ["9", "Sunday"])
    cf.expect_text_none(chat, ["9"], critical=False)
    cf.expect_text_any(chat, ["9"])
"""
ERROR_TESTS = """import csfoundryevals as cf


def test_an_error_nobody_checked():
    chat = cf.start("helper")
    cf.send(chat, "Break something")


def test_an_error_on_purpose():
    chat = cf.start("helper")
    cf.send(chat, "Break something")
    cf.expect_no_error(chat, expected=False)


def test_a_second_chat_nobody_checked():
    first = cf.start("helper")
    cf.send(first, "Break something")
    cf.expect_no_error(first, expected=False)
    second = cf.start("helper")
    cf.send(second, "Break something")


def test_an_error_after_the_tests_own_check():
    chat = cf.start("helper")
    cf.send(chat, "Break something")
    cf.expect_no_error(chat, expected=False)
    cf.send(chat, "Break it again")
"""


def live_project(pytester, monkeypatch, tests_text, reply="We open at 9.", more_settings=""):
    """A made-up project whose agent gives this reply to anything, ready for a live run."""
    folder = make_project(pytester, tests_text)
    with open(folder / "csfoundryevals.toml", "a", encoding="utf-8") as file:
        file.write(more_settings)
    (folder / "conftest.py").write_text(FAKES_TEXT.replace("We open at 9.", reply), encoding="utf-8")
    monkeypatch.setenv("CSFOUNDRYEVALS_LIVE", "1")
    return folder


def test_every_check_runs_and_the_test_fails_at_its_end(pytester, monkeypatch):
    folder = live_project(pytester, monkeypatch, CHECKS_TEXT)
    result = pytester.runpytest_subprocess("--live")
    assert result.ret == 1
    # Both failed checks are listed; the one with critical=False is only in the report.
    result.stdout.fnmatch_lines(["*expect_text_any: Expected one of: 10. Found none of them*"])
    result.stdout.fnmatch_lines(["*expect_text_all: Expected all of: 9; Sunday. Missing: Sunday.*"])
    run_folder = run_folder_of(folder)
    assert "fail (not critical)" in (run_folder / "share" / "report.html").read_text(encoding="utf-8")
    run_data = json.loads((run_folder / "share" / "run.json").read_text(encoding="utf-8"))
    assert run_data["exit_code"] == 1
    assert run_data["tests"]["tests/test_helper.py::test_opening_hours"] == {"result": "failed", "code": 1}


def test_keep_going_false_stops_a_test_at_its_first_failed_check(pytester, monkeypatch):
    live_project(pytester, monkeypatch, CHECKS_TEXT, more_settings="\n[run]\nkeep_going = false\n")
    result = pytester.runpytest_subprocess("--live")
    assert result.ret == 1
    assert "Sunday" not in result.stdout.str()


def test_every_chat_is_checked_for_an_error_reply(pytester, monkeypatch):
    live_project(pytester, monkeypatch, ERROR_TESTS, reply="Error code: SystemError. Conversation Id: made-up.")
    result = pytester.runpytest_subprocess("--live", "-v")
    result.stdout.fnmatch_lines(["*test_an_error_nobody_checked FAILED*", "*test_an_error_on_purpose PASSED*"])
    # A test's own check covers only its chat, and only the turns up to it.
    result.stdout.fnmatch_lines(["*test_a_second_chat_nobody_checked FAILED*", "*test_an_error_after_the_tests_own*"])
    result.stdout.fnmatch_lines(["*expect_no_error: Expected no error reply. Found: turn 1 (SystemError).*"])
    result.stdout.fnmatch_lines(["*expect_no_error: Expected no error reply in chat 2. Found: turn 1 (SystemError).*"])
    after = (
        "*Expected no error reply after turn 1, the last turn the test checked itself. Found: turn 2 (SystemError).*"
    )
    result.stdout.fnmatch_lines([after])


def test_a_throttled_reply_stops_the_test_as_a_service_problem(pytester, monkeypatch):
    live_project(pytester, monkeypatch, CHECKS_TEXT, reply="Error code: RateLimitReached. Try again later.")
    result = pytester.runpytest_subprocess("--live")
    assert result.ret == 4
    result.stdout.fnmatch_lines(["*service: the agent was throttled (RateLimitReached), so the test stopped*"])


def test_pytests_own_exit_codes_become_2(pytester):
    make_project(pytester, CHECKS_TEXT)
    # pytest says 5 when no test is chosen, but in csfoundryevals 5 means the judge's budget ran out.
    assert pytester.runpytest_subprocess("-k", "no_such_test").ret == 2


def test_the_preflight_checks_only_the_agents_the_chosen_tests_start(tmp_path):
    first = tmp_path / "test_first.py"
    first.write_text('chat = cf.start("policy")\nother = cf.start(\'orders\')\nagain = cf.start("policy")\n')
    second = tmp_path / "test_second.py"
    second.write_text("chat = cf.start(name)\n")
    items = [SimpleNamespace(path=first), SimpleNamespace(path=first)]
    assert preflight.agents_started(items) == ["policy", "orders"]
    # A chat started some other way could be with any agent, so then the preflight checks them all.
    assert preflight.agents_started([SimpleNamespace(path=first), SimpleNamespace(path=second)]) is None


def test_the_preflight_checks_dataverse_and_app_insights_only_for_tests_that_use_them(tmp_path):
    talks = tmp_path / "test_talks.py"
    talks.write_text('chat = cf.start("policy")\ncf.expect_text_any(chat, ["14"])\n')
    reads_rows = tmp_path / "test_rows.py"
    reads_rows.write_text('chat = cf.start("orders")\ncf.expect_rows(chat, "cse_tickets?$top=1")\n')
    asks_outcome = tmp_path / "test_outcome.py"
    asks_outcome.write_text('chat = cf.start("policy")\ncf.expect_answer_outcome(chat, "Answered")\n')
    assert preflight.services_used([SimpleNamespace(path=talks)]) == []
    both = [SimpleNamespace(path=reads_rows), SimpleNamespace(path=asks_outcome)]
    assert preflight.services_used(both) == ["dataverse", "app_insights"]
    settings = {"agents": {}, "judge": {"endpoint": "env:JUDGE_ENDPOINT"}, "dataverse": {"url": "env:DATAVERSE_URL"}}
    settings["app_insights"] = {"app_id": "env:APP_INSIGHTS_APP_ID"}
    assert project.variables_of(settings, [], []) == ["JUDGE_ENDPOINT"]
    assert project.variables_of(settings, [], ["dataverse"]) == ["JUDGE_ENDPOINT", "DATAVERSE_URL"]
    assert project.variables_of(settings) == ["JUDGE_ENDPOINT", "DATAVERSE_URL", "APP_INSIGHTS_APP_ID"]


def test_the_no_checks_can_check_the_opposite(monkeypatch):
    new_run(monkeypatch, "replay", None, {})
    error = message("Error code: SystemError. Conversation Id: made-up.")
    cf.expect_no_error(made_chat([[message("Hello!")], [error]], 1), expected=False)
    order = made_chat([[message("Order 42 is on its way.")]], 0)
    cf.expect_no_digits(order, expected=False)
    with pytest.raises(AssertionError, match="^expect_no_digits: Expected no digits. Found: 42.$"):
        cf.expect_no_digits(order)
