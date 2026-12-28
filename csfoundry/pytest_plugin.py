"""csfoundry's pytest plugin. pytest loads it in every project that installs csfoundry (pyproject.toml, entry
point pytest11), and it acts only when pytest's root folder, or one above it, has a csfoundry.toml.

- Options: --live talks to the real agents and judges, and only with CSFOUNDRY_LIVE=1, so nobody calls them by
  accident. --rejudge replays the chats but calls the real judges, also only with CSFOUNDRY_LIVE=1. --record
  saves each test's chats as its recording (with --live), or its new judge results (with --rejudge). Without
  them, every test replays its recording: free, offline and quick. --repeat 3 (with --live) runs each test three
  times, to find flaky ones.
- At the start: csfoundry.toml is read and checked. Once the tests are chosen, the preflight checks the sign-ins
  of the agents they start (a live run), or only the judge (a rejudge). A problem stops the run at once.
- Each test: its checks and judges keep going after a failure ([run] keep_going), and at its end outcomes.py
  decides how it ends: a failed check, a likely defect in a critical test, or a known defect.
- After each test: how it ended, and in a recording run, its recording.
- At the end: the flaky tests, csfoundry's exit code (exit_codes.py) in place of pytest's own, the project's
  history (history.py), and the run's reports in share/ and private/ (report.py), also when the run was stopped
  with Ctrl+C.
"""

import os
import sys
import time

import pytest

from csfoundry import (
    calibration,
    check_judges,
    check_project,
    checks,
    exit_codes,
    history,
    masking,
    outcomes,
    preflight,
    project,
    recordings,
    report,
    rubrics,
    run,
)

# Whether the plugin acts in this pytest run (a project was found). At the end: the run's exit code, its report,
# and how many old private folders were deleted.
PLUGIN = {"active": False, "code": 0, "removed": 0, "stopped": None, "flaky": []}
# The problem each failed test phase raised, by "<test> <phase>": its exit code and its words.
ERRORS = {}
# How each test ended, by its name: {"outcome": "passed", "failed", "skipped" or "known defect", "code": ...,
# "reason": ...}.
ENDINGS = {}
# The tests a recording run saved, and the ones a problem stopped (their old recordings stay).
RECORDED = {"saved": [], "kept": []}
# The modes that save each test's recording when it is over.
RECORDING_MODES = ["record", "rejudge and record"]


def pytest_addoption(parser):
    """Add csfoundry's options to pytest."""
    group = parser.getgroup("csfoundry")
    group.addoption("--live", action="store_true", help="chat with the real agents and judges (needs CSFOUNDRY_LIVE=1)")
    group.addoption(
        "--rejudge", action="store_true", help="replay the chats, but call the real judges (needs CSFOUNDRY_LIVE=1)"
    )
    group.addoption(
        "--record",
        action="store_true",
        help="with --live: save each test's chats for later replays; with --rejudge: save the new judge results",
    )
    group.addoption(
        "--repeat", type=int, default=1, help="with --live: run each test this many times, to find flaky ones"
    )


def pytest_configure(config):
    """Find the project, choose the mode, and read and check its settings."""
    folder = project.find_project(config.rootpath)
    if folder is None:
        return
    mode = choose_mode(config)
    if config.getoption("repeat") > 1 and mode != "live":
        message = "--repeat runs each test again against the real agents, so it needs --live, and not --record"
        pytest.exit(message + " (a test has one recording)", returncode=exit_codes.CONFIG)
    settings, problem = project.read_project(folder)
    if settings is None:
        pytest.exit(problem, returncode=exit_codes.CONFIG)
    rubric_data, problem = rubrics.read_rubrics(folder)
    if problem != "":
        pytest.exit(problem, returncode=exit_codes.CONFIG)
    problems = check_project.check_settings(settings) + check_judges.problems_of(settings, rubric_data)
    problem = calibration.read_grades(folder)[1]
    if problem != "":
        problems.append(problem)
    if len(problems) > 0:
        pytest.exit("The settings have problems:\n" + "\n".join(problems), returncode=exit_codes.CONFIG)
    # On a laptop the values come from the project's .env file; a pipeline's own variables win.
    project.load_env_file(folder)
    project.hide_test_users(settings)
    run.setup(mode, folder, settings, folder / "runs" / time.strftime("%Y-%m-%d_%H-%M-%S"))
    run.RUN["keep_going"] = settings.get("run", {}).get("keep_going", True)
    run.RUN["rubrics"] = rubric_data
    PLUGIN["active"] = True
    PLUGIN["started"] = time.monotonic()


def choose_mode(config):
    """replay, live, record, rejudge or "rejudge and record", from pytest's options. A run that calls the real
    agents or judges needs CSFOUNDRY_LIVE=1 too."""
    live = config.getoption("live")
    record = config.getoption("record")
    rejudge = config.getoption("rejudge")
    if live and rejudge:
        message = "--live talks to the real agents and --rejudge replays their chats, so use only one of them"
        pytest.exit(message, returncode=exit_codes.CONFIG)
    if record and not live and not rejudge:
        message = "--record saves what a live run or a rejudge did, so it needs --live or --rejudge too"
        pytest.exit(message, returncode=exit_codes.CONFIG)
    if not live and not rejudge:
        return "replay"
    if os.environ.get("CSFOUNDRY_LIVE") != "1":
        message = "A live run calls the real agents and judges, so it needs CSFOUNDRY_LIVE=1 as well as --live"
        if rejudge:
            message = "A rejudge calls the real judges, so it needs CSFOUNDRY_LIVE=1 as well as --rejudge"
        pytest.exit(message, returncode=exit_codes.CONFIG)
    if rejudge and record:
        return "rejudge and record"
    if rejudge:
        return "rejudge"
    if record:
        return "record"
    return "live"


# pytest needs this decorator so the repeat comes after a test's own parameters, like test[a-r2].
@pytest.hookimpl(trylast=True)
def pytest_generate_tests(metafunc):
    """With --repeat N, pytest runs each test N times, named test[r1], test[r2], ..."""
    count = metafunc.config.getoption("repeat")
    if not PLUGIN["active"] or count < 2:
        return
    numbers = []
    names = []
    for number in range(1, count + 1):
        numbers.append(number)
        names.append("r" + str(number))
    metafunc.fixturenames.append("csfoundry_repeat")
    metafunc.parametrize("csfoundry_repeat", numbers, ids=names)


def pytest_collection_finish(session):
    """Once the tests are chosen, before a run calls anything real: the preflight, for the agents the chosen tests
    start. A problem stops the run with its exit code."""
    if not PLUGIN["active"] or run.RUN["mode"] == "replay":
        return
    if run.is_live():
        # Someone can answer a sign-in only when pytest leaves the keyboard alone (pytest -s) in a terminal.
        attended = session.config.getoption("capture") == "no" and sys.__stdin__.isatty()
        names = preflight.agents_started(session.items)
        problems = preflight.preflight(run.RUN["settings"], run.RUN["folder"], attended, names)
    else:
        # A rejudge replays the chats, so only the judge needs checking.
        problems = preflight.judge_preflight(run.RUN["settings"])
    codes = []
    lines = []
    for code, words in problems:
        codes.append(code)
        lines.append(masking.mask_text(words))
    if len(codes) > 0:
        stop("The preflight found problems:\n" + "\n".join(lines), exit_codes.first_to_fix(codes))


def stop(message, code):
    """Stop the run at once, with csfoundry's own exit code."""
    PLUGIN["stopped"] = code
    pytest.exit(message, returncode=code)


# pytest needs this decorator for a hook that wraps the running of each test.
@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item):
    """Run a test, then let outcomes.py decide how it ends: it fails on a failed check (listing each one) or a
    likely defect in a critical test, and a known defect makes its failure expected."""
    try:
        result = yield
    except AssertionError as error:
        if PLUGIN["active"] and item.nodeid in run.TESTS:
            outcomes.end_test(run.TESTS[item.nodeid], True, str(error))
        raise
    if PLUGIN["active"] and item.nodeid in run.TESTS:
        outcomes.end_test(run.TESTS[item.nodeid], False, "")
    return result


def pytest_runtest_makereport(item, call):
    """Note the problem a test phase raised, by its kind. (pytest makes the report itself.)"""
    if PLUGIN["active"] and call.excinfo is not None:
        error = call.excinfo.value
        reason = str(error)
        # A step that stopped the test after some checks had failed: those checks come first in the reason.
        record = run.TESTS.get(item.nodeid)
        if record is not None and isinstance(error, AssertionError):
            earlier = checks.failed_checks(record)
            if earlier != "" and earlier != reason:
                reason = earlier + "\n" + reason
        ERRORS[item.nodeid + " " + call.when] = {
            "code": exit_codes.code_of_error(error),
            "reason": masking.mask_text(reason),
        }


def pytest_runtest_logreport(report):
    """Keep how each test ended, and in a recording run save its recording once it is over."""
    if not PLUGIN["active"]:
        return
    if report.when == "call" or report.failed or report.skipped:
        ending = {"outcome": report.outcome, "code": exit_codes.PASSED, "reason": ""}
        ending["seconds"] = round(report.duration, 1)
        # pytest marks an expected failure (outcomes.py, a known defect) with wasxfail.
        if hasattr(report, "wasxfail"):
            ending["outcome"] = "known defect"
            ending["reason"] = report.wasxfail
        if report.failed:
            error = ERRORS.get(report.nodeid + " " + report.when, {"code": exit_codes.CONFIG, "reason": ""})
            ending["code"] = error["code"]
            ending["reason"] = error["reason"]
        ENDINGS[report.nodeid] = ending
    if report.when == "teardown" and run.RUN["mode"] in RECORDING_MODES:
        save_recording(report.nodeid)


def save_recording(name):
    """Save a test's recording (in a rejudge, its new judge results), unless a problem (not the agent) stopped
    it: then its old recording stays, so its replays keep working."""
    if name not in run.TESTS:
        return  # the test opened no chat
    if ENDINGS[name]["code"] > exit_codes.FAILED:
        RECORDED["kept"].append(name)
        return
    recordings.save(recordings.path_of(run.RUN["folder"], name), run.TESTS[name])
    RECORDED["saved"].append(name)


def pytest_sessionfinish(session, exitstatus):
    """At the end: csfoundry's exit code from how each test ended, the reports and run.json, also for a run
    stopped with Ctrl+C (its finished tests). pytest's own codes for its own problems (an internal error, a
    mistake in the command, no tests found) mean something else in csfoundry, so they become 2."""
    if not PLUGIN["active"] or PLUGIN["stopped"] is not None:
        return
    interrupted = exitstatus == pytest.ExitCode.INTERRUPTED
    if exitstatus not in [pytest.ExitCode.OK, pytest.ExitCode.TESTS_FAILED] and not interrupted:
        session.exitstatus = exit_codes.CONFIG
        return
    codes = []
    for name in ENDINGS:
        codes.append(ENDINGS[name]["code"])
    if interrupted:
        codes.append(exit_codes.CONFIG)
    PLUGIN["code"] = exit_codes.first_to_fix(codes)
    session.exitstatus = PLUGIN["code"]
    code_line = "Exit code " + str(PLUGIN["code"]) + ": " + exit_codes.MEANINGS[PLUGIN["code"]] + "."
    if interrupted:
        code_line = "Exit code 2: the run was stopped before its end, so only the tests that finished are here."
    if session.config.getoption("repeat") > 1:
        PLUGIN["flaky"] = outcomes.flaky_tests(run.TESTS)
    minutes = round((time.monotonic() - PLUGIN["started"]) / 60, 1)
    info = report.run_info(run.RUN["run_folder"].name, run.RUN["mode"], PLUGIN["code"], code_line)
    info = report.add_run_details(info, run.RUN["settings"], minutes, run.RUN["judge_calls"])
    results = report.test_results(ENDINGS, run.TESTS, PLUGIN["flaky"], run.RUN["mode"])
    history.add_run(run.RUN["folder"] / "runs", info, results)
    PLUGIN["report"] = report.write_reports(run.RUN["run_folder"], info, results, report.chats_of(run.TESTS))
    days = run.RUN["settings"].get("privacy", {}).get("keep_private_days")
    PLUGIN["removed"] = report.remove_old_private_folders(run.RUN["folder"] / "runs", days)


def pytest_terminal_summary(terminalreporter):
    """A few lines at the end of pytest's output: the mode, the exit code's meaning, the reports, and what was
    recorded."""
    if not PLUGIN["active"] or "report" not in PLUGIN:
        return
    code = PLUGIN["code"]
    terminalreporter.write_line(
        "csfoundry: " + run.RUN["mode"] + " run, exit code " + str(code) + ": " + exit_codes.MEANINGS[code]
    )
    terminalreporter.write_line("Report: " + str(PLUGIN["report"]))
    share = PLUGIN["report"].parent.parent / "share"
    terminalreporter.write_line("To share (no chat text unless [privacy] share_chat_text): " + str(share))
    if len(PLUGIN["flaky"]) > 0:
        terminalreporter.write_line("Flaky (some repeats passed and some failed): " + ", ".join(PLUGIN["flaky"]))
    if run.RUN["mode"] in RECORDING_MODES:
        what = "Recorded " + str(len(RECORDED["saved"])) + " test(s)"
        if run.RUN["mode"] == "rejudge and record":
            what = "Saved the new judge results of " + str(len(RECORDED["saved"])) + " test(s)"
        terminalreporter.write_line(what + " in " + str(run.RUN["folder"] / "recordings"))
        for name in RECORDED["kept"]:
            terminalreporter.write_line(
                "Not recorded, because a problem stopped it (an old recording, if any, stays): " + name
            )
    if PLUGIN["removed"] > 0:
        message = "Deleted the private folders of " + str(PLUGIN["removed"]) + " old run(s)"
        terminalreporter.write_line(message + " ([privacy] keep_private_days).")
