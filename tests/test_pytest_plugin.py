"""csfoundry's pytest plugin (pytest_plugin.py): each test runs pytest in its own process on a made-up project,
so the plugin's state never mixes with this run's. A made-up agent (the project's conftest.py) answers live
chats, so nothing is called."""

import json
import sys

from csfoundry import cli

SETTINGS_TEXT = """schema = 1

[agents.helper]
transport = "directline"
auth = "directline_token_endpoint"
token_endpoint = "env:HELPER_TOKEN_ENDPOINT"
"""
TEST_TEXT = """import csfoundry as cf


def test_opening_hours():
    chat = cf.start("helper")
    cf.send(chat, "When do you open?")
    cf.expect_text_any(chat, ["9"])
"""
# The project's conftest.py for a live run: a made-up agent, and a preflight that finds what PROBLEMS lists.
FAKES_TEXT = """from types import SimpleNamespace

from csfoundry import chat, preflight

PROBLEMS = []


def open_live(the_chat, locale):
    the_chat["live"] = "a made-up chat"
    return [{"type": "message", "text": "Hello!"}]


def send(live, activity, timeout_s):
    return [{"type": "message", "text": "We open at 9."}]


def channel_of(the_chat):
    return SimpleNamespace(send=send)


def made_up_preflight(settings, folder, attended):
    return PROBLEMS


chat.open_live = open_live
chat.channel_of = channel_of
preflight.preflight = made_up_preflight
"""
RECORDING = {
    "test": "tests/test_helper.py::test_opening_hours",
    "chats": [
        {
            "agent": "helper",
            "seed": 1,
            "turns": [
                {"note": "open a new chat", "sent": None, "replies": [{"type": "message", "text": "Hello!"}]},
                {
                    "note": "type 'When do you open?'",
                    "sent": {"type": "message", "text": "When do you open?"},
                    "replies": [{"type": "message", "text": "We open at 9."}],
                },
            ],
        }
    ],
    "judged": [],
    "dataverse": [],
}


def make_project(pytester, tests_text):
    """A project in pytester's folder with one agent and this test file. Gives back its folder."""
    folder = pytester.path
    (folder / "csfoundry.toml").write_text(SETTINGS_TEXT, encoding="utf-8")
    (folder / "pytest.ini").write_text("[pytest]\ntestpaths = tests\n", encoding="utf-8")
    (folder / "tests").mkdir()
    (folder / "tests" / "test_helper.py").write_text(tests_text, encoding="utf-8")
    return folder


def add_recording(folder):
    """The recording of test_opening_hours."""
    (folder / "recordings" / "test_helper").mkdir(parents=True)
    path = folder / "recordings" / "test_helper" / "test_opening_hours.json"
    path.write_text(json.dumps(RECORDING), encoding="utf-8")


def test_a_project_replays_its_recordings_by_default(pytester):
    add_recording(make_project(pytester, TEST_TEXT))
    result = pytester.runpytest_subprocess()
    assert result.ret == 0
    result.assert_outcomes(passed=1)
    result.stdout.fnmatch_lines(["csfoundry: replay run, exit code 0: everything passed", "Report: *report.html"])
    # The run's folder has its reports.
    run_folder = list((pytester.path / "runs").iterdir())[0]
    assert "- passed: tests/test_helper.py::test_opening_hours" in (run_folder / "summary.md").read_text("utf-8")
    assert "We open at 9." in (run_folder / "report.html").read_text("utf-8")


def test_live_needs_the_switch_and_record_needs_live(pytester, monkeypatch):
    make_project(pytester, TEST_TEXT)
    monkeypatch.delenv("CSFOUNDRY_LIVE", raising=False)
    result = pytester.runpytest_subprocess("--live")
    assert result.ret == 2
    result.stderr.fnmatch_lines(["*it needs CSFOUNDRY_LIVE=1 as well as --live*"])
    result = pytester.runpytest_subprocess("--record")
    assert result.ret == 2
    result.stderr.fnmatch_lines(["*--record saves what a live run did, so it needs --live too*"])


def test_a_recording_run_saves_each_test_and_its_replay_passes(pytester, monkeypatch):
    folder = make_project(pytester, TEST_TEXT)
    (folder / "conftest.py").write_text(FAKES_TEXT, encoding="utf-8")
    monkeypatch.setenv("CSFOUNDRY_LIVE", "1")
    monkeypatch.setenv("HELPER_TOKEN_ENDPOINT", "https://made-up.example/token")
    result = pytester.runpytest_subprocess("--live", "--record")
    assert result.ret == 0
    result.stdout.fnmatch_lines(["csfoundry: record run, exit code 0: everything passed", "Recorded 1 test(s) in *"])
    saved = json.loads((folder / "recordings" / "test_helper" / "test_opening_hours.json").read_text("utf-8"))
    assert saved["chats"][0]["turns"][1]["replies"] == [{"type": "message", "text": "We open at 9."}]

    # Without the made-up agent, the replay needs nothing but the recording.
    (folder / "conftest.py").unlink()
    monkeypatch.delenv("CSFOUNDRY_LIVE")
    assert pytester.runpytest_subprocess().ret == 0


def test_the_preflight_stops_a_live_run_before_its_first_chat(pytester, monkeypatch):
    folder = make_project(pytester, TEST_TEXT)
    problems = 'PROBLEMS = [[3, "Agent helper: sign-in: made-up problem for learner@contoso.com"]]'
    (folder / "conftest.py").write_text(FAKES_TEXT.replace("PROBLEMS = []", problems), encoding="utf-8")
    monkeypatch.setenv("CSFOUNDRY_LIVE", "1")
    result = pytester.runpytest_subprocess("--live")
    assert result.ret == 3
    result.stderr.fnmatch_lines(
        ["*The preflight found problems:*", "Agent helper: sign-in: made-up problem for <email>"]
    )
    assert "passed" not in result.stdout.str()


EXIT_CODE_TESTS = """import csfoundry as cf


def test_a_failed_check():
    cf.expect_text_any({"turns": [{"replies": []}], "step_start": 0}, ["9"])


def test_a_sign_in_problem():
    raise RuntimeError("sign-in: a made-up problem")


def test_a_missing_recording():
    cf.start("helper")


def test_a_mistake_in_the_test():
    undefined_name
"""


def test_the_exit_code_is_the_first_problem_to_fix(pytester):
    make_project(pytester, EXIT_CODE_TESTS)
    # Setup mistakes come first (2), then sign-in problems (3), then the agent's failures (1).
    assert pytester.runpytest_subprocess().ret == 2
    assert pytester.runpytest_subprocess("-k", "check or sign_in").ret == 3
    result = pytester.runpytest_subprocess("-k", "check")
    assert result.ret == 1
    result.stdout.fnmatch_lines(["csfoundry: replay run, exit code 1: the agent failed a check"])
    assert pytester.runpytest_subprocess("-k", "mistake").ret == 2


def test_a_test_stopped_by_a_problem_keeps_its_old_recording(pytester, monkeypatch):
    stopped = TEST_TEXT.replace('cf.send(chat, "When do you open?")', 'raise RuntimeError("timeout: made-up")')
    folder = make_project(pytester, stopped)
    add_recording(folder)
    (folder / "conftest.py").write_text(FAKES_TEXT, encoding="utf-8")
    monkeypatch.setenv("CSFOUNDRY_LIVE", "1")
    result = pytester.runpytest_subprocess("--live", "--record")
    assert result.ret == 4
    result.stdout.fnmatch_lines(["Not recorded, because a problem stopped it (an old recording, if any, stays): *"])
    saved = json.loads((folder / "recordings" / "test_helper" / "test_opening_hours.json").read_text("utf-8"))
    assert saved == RECORDING


def test_settings_with_mistakes_stop_the_run(pytester):
    folder = make_project(pytester, TEST_TEXT)
    (folder / "csfoundry.toml").write_text(SETTINGS_TEXT.replace("directline", "web", 1), encoding="utf-8")
    result = pytester.runpytest_subprocess()
    assert result.ret == 2
    result.stderr.fnmatch_lines(["*csfoundry.toml has problems:*", "*transport: 'web' must be one of*"])


def test_a_new_projects_first_run_says_how_to_record(pytester):
    folder = pytester.path / "faq"
    assert cli.main(["new", str(folder)]) == 0
    result = pytester.runpytest_subprocess(str(folder))
    assert result.ret == 2
    result.stdout.fnmatch_lines(["*setup: this test has no recording yet; record it with pytest --live --record*"])
    # csfoundry run runs the same tests, and gives back the same exit code.
    result = pytester.run(sys.executable, "-m", "csfoundry", "run", str(folder))
    assert result.ret == 2
    result.stdout.fnmatch_lines(["csfoundry: replay run, exit code 2: a mistake in the settings or a test"])
    assert cli.main(["run"]) == 2
    assert cli.main(["run", str(folder), "--fast"]) == 2


def test_without_a_project_the_plugin_does_nothing(pytester):
    pytester.makepyfile(test_plain="def test_plain():\n    assert 1 == 2\n")
    result = pytester.runpytest_subprocess()
    assert result.ret == 1
    assert "csfoundry:" not in result.stdout.str()
