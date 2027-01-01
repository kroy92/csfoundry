"""csfoundryevals' pytest plugin. pytest loads it in every project that installs csfoundryevals (pyproject.toml, entry
point pytest11), and it acts only when pytest's root folder, or one above it, has a csfoundryevals.toml.

- Options: --live talks to the real agents and judges, and only with CSFOUNDRYEVALS_LIVE=1, so nobody calls them by
  accident. --rejudge replays the chats but calls the real judges, also only with CSFOUNDRYEVALS_LIVE=1. --record
  saves each test's chats as its recording (with --live), or its new judge results (with --rejudge). Without
  them, every test replays its recording: free, offline and quick. --repeat 3 (with --live) runs each test three
  times, to find flaky ones.
- At the start: csfoundryevals.toml is read and checked. Once the tests are chosen, the preflight checks the sign-ins
  of the agents they start (a live run), or only the judge (a rejudge). A problem stops the run at once.
- Each test: its checks and judges keep going after a failure ([run] keep_going), and at its end outcomes.py
  decides how it ends: a failed check, a likely defect in a critical test, or a known defect.
- After each test: how it ended, and in a recording run, its recording.
- At the end (run_end.py): csfoundryevals' exit code (exit_codes.py) in place of pytest's own, the flaky tests, the
  project's history (history.py), and the run's reports in share/ and private/ (report.py), also when the run was
  stopped with Ctrl+C.
- pytest -n 3 (pytest-xdist) runs the tests in three workers. They write to one run folder and share the judges'
  budget and the message pacing (shared.py); the controller runs the preflight once and writes the reports.
"""

import os
import sys
import time

import pytest

from csfoundryevals import (
    calibration,
    check_judges,
    check_project,
    checks,
    exit_codes,
    masking,
    outcomes,
    preflight,
    project,
    recording_paths,
    recordings,
    report,
    rubrics,
    run,
    run_end,
    shared,
)

# Whether the plugin acts in this pytest run (a project was found). At the end: the run's exit code, its report,
# and how many old private folders were deleted.
PLUGIN = {"active": False, "code": 0, "removed": 0, "stopped": None, "flaky": []}
# How each test ended, by its name: {"outcome": "passed", "failed", "skipped" or "known defect", "code": ...,
# "reason": ...}.
ENDINGS = {}
# The tests a recording run saved, and the ones a problem stopped (their old recordings stay).
RECORDED = {"saved": [], "kept": []}
# The modes that save each test's recording when it is over.
RECORDING_MODES = ["record", "rejudge and record"]


def pytest_addoption(parser):
    """Add csfoundryevals' options to pytest."""
    if project.old_package_installed():
        masking.say(project.OLD_PACKAGE)
        sys.exit(exit_codes.CONFIG)
    group = parser.getgroup("csfoundryevals")
    group.addoption(
        "--live", action="store_true", help="chat with the real agents and judges (needs CSFOUNDRYEVALS_LIVE=1)"
    )
    group.addoption(
        "--rejudge", action="store_true", help="replay the chats and call the real judges (needs CSFOUNDRYEVALS_LIVE=1)"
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
    options = {"live": config.getoption("live"), "rejudge": config.getoption("rejudge")}
    options["record"] = config.getoption("record")
    options["repeat"] = config.getoption("repeat")
    mode, problem = run.mode_of(options)
    if problem != "":
        pytest.exit(problem, returncode=exit_codes.CONFIG)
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
    # The workers of a parallel run write to the run folder the controller named (pytest_configure_node).
    name = time.strftime("%Y-%m-%d_%H-%M-%S")
    if hasattr(config, "workerinput"):
        name = config.workerinput["csfoundry_run"]
    run.setup(mode, folder, settings, folder / "runs" / name)
    run.RUN["keep_going"] = settings.get("run", {}).get("keep_going", True)
    run.RUN["rubrics"] = rubric_data
    PLUGIN["active"] = True
    PLUGIN["started"] = time.monotonic()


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


# pytest-xdist calls this for each worker it starts. optionalhook: it is xdist's hook, not pytest's own.
@pytest.hookimpl(optionalhook=True)
def pytest_configure_node(node):
    """A parallel run: each worker gets the run folder's name, so they all write to one run."""
    if PLUGIN["active"]:
        node.workerinput["csfoundry_run"] = run.RUN["run_folder"].name
        # In "each" mode every worker runs every test, even if it was selected only once.
        each = node.config.getoption("dist") == "each" and node.workerinput["workercount"] > 1
        node.workerinput["same_recording"] = each and run.RUN["mode"] in RECORDING_MODES


def parallel_controller(config):
    """True in the controller of a parallel run (pytest -n 3): it runs no test itself; its workers do."""
    return not hasattr(config, "workerinput") and config.getoption("dist", "no") != "no"


def pytest_sessionstart(session):
    """A parallel run: the preflight runs here, once, before the workers start. The workers choose the tests, so
    it checks every agent."""
    if PLUGIN["active"] and parallel_controller(session.config):
        check_before_calls(session.config, None)


def pytest_collection_finish(session):
    """Each worker collects the full selection. Only the controller runs the preflight."""
    if not PLUGIN["active"]:
        return
    worker = hasattr(session.config, "workerinput")
    if run.RUN["mode"] != "live":
        problem = recording_paths.check_selection(session.items, getattr(session.config, "workerinput", None))
        if problem:
            stop(problem, exit_codes.CONFIG)
    if not worker:
        check_before_calls(session.config, session.items)


def check_before_calls(config, items):
    """The preflight of a live run or a rejudge. A problem stops the run with its exit code."""
    # Someone can answer a sign-in only when pytest leaves the keyboard alone (pytest -s) in a terminal.
    attended = config.getoption("capture") == "no" and sys.__stdin__.isatty()
    code, words = preflight.before_calls(items, attended)
    if code != exit_codes.PASSED:
        stop("The preflight found problems:\n" + words, code)


def stop(message, code):
    """Stop the run at once, with csfoundryevals' own exit code."""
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


# pytest needs this decorator for a hook that wraps the making of each report.
@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    """Add to the report of a test phase that raised a problem its exit code and reason, by its kind. They go with
    the report to the controller of a parallel run."""
    report_of_phase = yield
    if PLUGIN["active"] and call.excinfo is not None:
        error = call.excinfo.value
        if isinstance(error, pytest.xfail.Exception):
            return report_of_phase
        reason = str(error)
        # A step that stopped the test after some checks had failed: those checks come first in the reason.
        record = run.TESTS.get(item.nodeid)
        if record is not None and isinstance(error, AssertionError):
            earlier = checks.failed_checks(record)
            if earlier != "" and earlier != reason:
                reason = earlier + "\n" + reason
        report_of_phase.csfoundry_code = exit_codes.code_of_error(error)
        report_of_phase.csfoundry_reason = masking.mask_text(reason)
        # A plain pytest test can expect an exception of its own, such as a ValueError.
        runner_error = isinstance(error, RuntimeError) and exit_codes.kind_of(reason) != ""
        report_of_phase.csfoundry_test = record is not None or runner_error
    return report_of_phase


def pytest_runtest_logreport(report):
    """Keep how each test ended, and in a recording run save its recording once it is over."""
    if not PLUGIN["active"]:
        return
    earlier = ENDINGS.get(report.nodeid, {})
    teardown = report.when == "teardown"
    ending = phase_result(report)
    if report.when == "call" or ending["outcome"] == "failed" or (report.skipped and not earlier):
        if teardown and earlier and exit_codes.first_to_fix([earlier["code"], ending["code"]]) == earlier["code"]:
            ending = earlier
        ENDINGS[report.nodeid] = ending
    if teardown and run.RUN["mode"] in RECORDING_MODES:
        save_recording(report.nodeid, earlier.get("ran", False))


def phase_result(report):
    """An expected failure can explain an assertion, but cannot excuse an interruption."""
    ending = {"outcome": report.outcome, "code": exit_codes.PASSED, "reason": ""}
    ending["seconds"] = round(report.duration, 1)
    expected = hasattr(report, "wasxfail")
    stopped = getattr(report, "csfoundry_code", 0) > exit_codes.FAILED
    if report.failed or (expected and stopped and getattr(report, "csfoundry_test", True)):
        ending["outcome"] = "failed"
        ending["code"] = getattr(report, "csfoundry_code", exit_codes.CONFIG)
        ending["reason"] = getattr(report, "csfoundry_reason", "")
    elif expected:
        ending["outcome"] = "known defect"
        ending["reason"] = masking.mask_text(report.wasxfail)
    ending["ran"] = report.when == "call" and ending["outcome"] != "skipped"
    return ending


def save_recording(name, ran):
    """Keep the old recording if the test skipped or a problem interrupted it."""
    if name not in run.TESTS:
        return  # the test opened no chat
    if not ran or ENDINGS[name]["code"] > exit_codes.FAILED:
        RECORDED["kept"].append(name)
        return
    recordings.save(recordings.path_of(run.RUN["folder"], name), run.TESTS[name])
    RECORDED["saved"].append(name)


def pytest_sessionfinish(session, exitstatus):
    """At the end: csfoundryevals' exit code from how each test ended, the reports and run.json, also for a run stopped
    with Ctrl+C (its finished tests). pytest's own codes for its own problems (an internal error, a mistake in the
    command, no tests found) mean something else in csfoundryevals, so they become 2. A worker of a parallel run only
    leaves its tests' results for the controller."""
    if not PLUGIN["active"] or PLUGIN["stopped"] is not None:
        return
    worker = os.environ.get("PYTEST_XDIST_WORKER", "")
    if worker != "":
        run_end.save_worker_part(run.RUN["run_folder"], worker, ENDINGS, run.TESTS, run.RUN["mode"], RECORDED)
        return
    interrupted = exitstatus == pytest.ExitCode.INTERRUPTED
    if exitstatus not in [pytest.ExitCode.OK, pytest.ExitCode.TESTS_FAILED] and not interrupted:
        session.exitstatus = exit_codes.CONFIG
        return
    PLUGIN["code"], code_line = run_end.exit_code_of(ENDINGS, interrupted)
    session.exitstatus = PLUGIN["code"]
    if parallel_controller(session.config):
        results, chats, recorded = run_end.gather_workers(run.RUN["run_folder"], ENDINGS)
        RECORDED["saved"] = recorded["saved"]
        RECORDED["kept"] = recorded["kept"]
        judge_calls = shared.read_counts(run.RUN["run_folder"]).get("judge_calls", 0)
    else:
        results = report.test_results(ENDINGS, run.TESTS, run.RUN["mode"])
        chats = report.chats_of(run.TESTS)
        judge_calls = run.RUN["judge_calls"]
    minutes = round((time.monotonic() - PLUGIN["started"]) / 60, 1)
    info = report.run_info(run.RUN["run_folder"].name, run.RUN["mode"], PLUGIN["code"], code_line)
    info = report.add_run_details(info, run.RUN["settings"], minutes, judge_calls)
    repeat = session.config.getoption("repeat")
    PLUGIN["report"], PLUGIN["flaky"] = run_end.finish(info, results, chats, run.RUN["run_folder"], repeat)
    days = run.RUN["settings"].get("privacy", {}).get("keep_private_days")
    PLUGIN["removed"] = report.remove_old_private_folders(run.RUN["folder"] / "runs", days)


def pytest_terminal_summary(terminalreporter):
    """A few lines at the end of pytest's output: the mode, the exit code's meaning, the reports, and what was
    recorded."""
    if not PLUGIN["active"] or "report" not in PLUGIN:
        return
    code = PLUGIN["code"]
    line = "csfoundryevals: " + run.RUN["mode"] + " run, exit code " + str(code) + ": " + exit_codes.MEANINGS[code]
    terminalreporter.write_line(line)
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
            why = "a problem stopped it"
            if name not in ENDINGS:
                why = "the test did not run"
            elif ENDINGS[name]["outcome"] == "skipped":
                why = "it was skipped"
            message = "Not recorded, because " + why + " (an old recording, if any, stays): " + name
            terminalreporter.write_line(masking.mask_text(message))
    if PLUGIN["removed"] > 0:
        message = "Deleted the private folders of " + str(PLUGIN["removed"]) + " old run(s)"
        terminalreporter.write_line(message + " ([privacy] keep_private_days).")
