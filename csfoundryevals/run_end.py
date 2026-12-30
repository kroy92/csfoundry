"""The end of a run, for the pytest plugin: its exit code, each test's result, the flaky tests, the project's
history and the reports. In a parallel run (pytest -n 3, with pytest-xdist) the workers run the tests: each one
leaves its tests' results and chats in the run's folder (workers/<worker>.json), and the controller gathers them
into one set of reports.
"""

import json
import shutil

from csfoundryevals import exit_codes, history, outcomes, report


def exit_code_of(endings, interrupted):
    """The run's exit code, from how each test ended, and its line for the reports."""
    codes = []
    for name in endings:
        codes.append(endings[name]["code"])
    if interrupted:
        codes.append(exit_codes.CONFIG)
    code = exit_codes.first_to_fix(codes)
    line = "Exit code " + str(code) + ": " + exit_codes.MEANINGS[code] + "."
    if interrupted:
        line = "Exit code 2: the run was stopped before its end, so only the tests that finished are here."
    return code, line


def save_worker_part(run_folder, worker, endings, tests, mode, recorded):
    """In a worker of a parallel run: leave its tests' results and chats, and the recordings it saved, for the
    controller."""
    data = {"results": report.test_results(endings, tests, mode), "chats": report.chats_of(tests)}
    data["recorded"] = recorded
    report.write_json(run_folder / "workers" / (worker + ".json"), data)


def gather_workers(run_folder, endings):
    """In the controller of a parallel run: the results, chats and saved recordings its workers left, the results
    in the order the tests ended. Gives back (results, chats, recorded)."""
    by_test = {}
    chats = {}
    recorded = {"saved": [], "kept": []}
    for path in sorted((run_folder / "workers").glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for result in data["results"]:
            by_test[result["test"]] = result
        for name in data["chats"]:
            chats[name] = data["chats"][name]
        recorded["saved"] = recorded["saved"] + data["recorded"]["saved"]
        recorded["kept"] = recorded["kept"] + data["recorded"]["kept"]
    shutil.rmtree(run_folder / "workers", ignore_errors=True)
    results = []
    for name in endings:
        if name in by_test:
            results.append(by_test[name])
    return results, chats, recorded


def finish(info, results, chats, run_folder, repeat):
    """Mark the flaky tests (with --repeat), add the run to the project's history, and write its reports. Gives
    back (the report's path, the flaky tests)."""
    flaky = []
    if repeat > 1:
        flaky = outcomes.mark_flaky(results)
    history.add_run(run_folder.parent, info, results)
    return report.write_reports(run_folder, info, results, chats), flaky
