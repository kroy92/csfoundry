"""A run's reports and files, masked like everything csfoundryevals writes. In runs/<when it started>/:
- share/, for everyone who reads the results (a pipeline publishes this folder): summary.md (what a person reads
  first), report.html, run.json (the run and each test's result), results.json (everything the reports are made
  from) and junit.xml (for a pipeline's Tests tab). The checks' and judges' reasons are there, but the chats are
  not, unless the project says [privacy] share_chat_text = true.
- private/: report.html with each chat as a timeline and links to the judge calls, chats.json, and the judge calls
  (judges.py). It is deleted after [privacy] keep_private_days days.
The reports also show the trend of the project's last runs (history.py) and, with a grades.csv, how often each
judge agrees with a person (calibration.py). csfoundryevals report writes them again from results.json and chats.json.
"""

import json
import shutil
import time

from csfoundryevals import (
    calibration,
    history,
    judge_records,
    junit,
    masking,
    outcomes,
    report_html,
    report_summary,
    verdicts,
)


def outcome_of(ending):
    """A test's result in a word: passed, failed (the agent's failure), stopped (by a problem), skipped, or known
    defect (a failure the test expects, outcomes.py)."""
    if ending["outcome"] == "failed" and ending["code"] > 1:
        return "stopped"
    return ending["outcome"]


def test_results(endings, tests, mode):
    """Each test's result: how it ended and why, its severity, known defect and writes, whether it is flaky, its
    checks, and its judge calls. endings says how each test ended (pytest_plugin.py), tests what each one did
    (run.TESTS)."""
    results = []
    for name in endings:
        ending = endings[name]
        # A test that used no csfoundryevals step has no record.
        record = tests.get(name, {"checks": [], "judged": [], "recording": None})
        result = {"test": name, "result": outcome_of(ending), "code": ending["code"], "reason": ending["reason"]}
        result["seconds"] = ending.get("seconds", 0)
        result["captured_on"] = "unknown"
        if record.get("recording") is not None:
            result["captured_on"] = record["recording"].get("captured_on", "unknown")
        elif "captured_on" in record:
            result["captured_on"] = record["captured_on"]  # saved by this run
        elif mode in ["live", "record"] and record.get("chats"):
            # A live chat this run did not save: a live run, or a recording run that a problem stopped.
            result["captured_on"] = "live"
        result["severity"] = outcomes.severity_of(record)
        result["known_defect"] = record.get("known_defect", "")
        result["writes"] = record.get("writes", "")
        # Whether the agent failed (None when a problem stopped the test), for the flaky tests (outcomes.py).
        result["agent_failed"] = record.get("agent_failed")
        result["flaky"] = False
        result["checks"] = record["checks"]
        result["judged"] = judged_of(record, mode)
        results.append(result)
    return results


def judged_of(record, mode):
    """A test's judge calls: each judge, its verdict in a few words, its tokens and its saved call. In a rejudge,
    also its verdict in the recording ("before")."""
    if mode.startswith("rejudge"):
        recorded = []
        if record["recording"] is not None:
            recorded = record["recording"]["judged"]
        before = previous_verdicts(recorded, record["judged"])
    found = []
    for number in range(len(record["judged"])):
        judged = record["judged"][number]
        name = judged["judge"]
        item = {"judge": name, "whole_chat": judged.get("whole_chat", False)}
        item["verdict"] = verdicts.short_verdict(name, judged["result"])
        # The verdict as the test graded it, when the run kept it: a replay may give a new threshold or answer.
        if number < len(record.get("verdicts", [])):
            item["verdict"] = record["verdicts"][number]
        # The tokens this run used: a replay's verdicts come from the recording, so they cost nothing now.
        item["tokens"] = 0
        if mode != "replay":
            item["tokens"] = verdicts.tokens_of(name, judged["result"])
        item["call"] = judged.get("call", "")
        if mode.startswith("rejudge"):
            item["before"] = before[number]
        found.append(item)
    return found


def previous_verdicts(recorded, calls):
    """Match each saved call once. Only a match in the same place can show a verdict."""
    before = {}
    unused = list(range(len(recorded)))
    for number in range(min(len(recorded), len(calls))):
        old = recorded[number]
        if same_question(old, calls[number]):
            before[number] = verdicts.short_verdict(old["judge"], old["result"])
            unused.remove(number)
    # Look for moves before explaining differences. A moved call can look like a changed turn.
    for number in range(len(calls)):
        if number in before:
            continue
        for index in unused:
            if same_question(recorded[index], calls[number]):
                before[number] = "judge calls in a different order"
                unused.remove(index)
                break
    for number in range(len(calls)):
        if number in before:
            continue
        index = changed_call(recorded, unused, calls[number], number)
        if index is None:
            before[number] = "not in the recording"
        else:
            before[number] = "not compared because " + comparison_problem(recorded[index], calls[number])
            unused.remove(index)
    return before


def changed_call(recorded, unused, judged, number):
    """Find the same judge among unmatched calls, preferring its original place."""
    if number in unused and recorded[number]["judge"] == judged["judge"]:
        return number
    for index in unused:
        if recorded[index]["judge"] == judged["judge"]:
            return index
    return None


def same_question(recorded, judged):
    """Compare only calls that gave the same judge the same material."""
    return recorded["judge"] == judged["judge"] and not comparison_problem(recorded, judged)


def comparison_problem(recorded, judged):
    """Explain why two calls to the same judge are different."""
    if recorded.get("whole_chat", False) != judged.get("whole_chat", False):
        return "only one call judged the whole chat"
    problem = judge_records.position_problem(recorded, judged)
    if problem:
        return "this call " + problem
    missing = judge_records.missing_evidence(recorded, judged.get("given", {}))
    if missing:
        return "the recording does not keep " + missing
    changed = judge_records.different_input(recorded, judged.get("given", {}))
    if changed:
        return "the " + changed + " changed"
    return ""


def chats_of(tests):
    """Each test's chats, by test: the agent and the turns, for the private report's timelines."""
    chats = {}
    for name in tests:
        chats[name] = []
        for chat in tests[name]["chats"]:
            chats[name].append({"agent": chat["agent"]["name"], "turns": chat["turns"]})
    return chats


def run_info(name, mode, code, code_line):
    """What run.json says about the run, besides each test's result: its name, mode and exit code."""
    return {"run": name, "mode": mode, "exit_code": code, "summary": code_line}


def add_run_details(info, settings, minutes, judge_calls):
    """The rest of what run.json says: when the run finished, how long it took, its judge calls, and whether its
    shared report may show the chats."""
    info["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    info["minutes"] = minutes
    info["judge_calls"] = judge_calls
    info["share_chat_text"] = settings.get("privacy", {}).get("share_chat_text", False)
    return info


def write_reports(run_folder, info, results, chats):
    """Write the run's files in share/ and private/. Gives back the path of the report to open first: the private
    one, which has the chats."""
    project_folder = run_folder.parent.parent
    trend = history.last_rows(project_folder / "runs", 10)
    agreement = calibration.agreement_of(project_folder, results)
    share = run_folder / "share"
    private = run_folder / "private"
    write_json(share / "run.json", run_json_of(info, results))
    write_json(share / "results.json", results)
    write_text(share / "summary.md", report_summary.summary_text(info, results, trend, agreement))
    write_text(share / "junit.xml", junit.junit_text(info, results))
    shared_chats = {}
    if info["share_chat_text"]:
        shared_chats = chats
    write_text(share / "report.html", report_html.page(info, results, shared_chats, trend, agreement, False))
    write_json(private / "chats.json", chats)
    write_text(private / "report.html", report_html.page(info, results, chats, trend, agreement, True))
    return private / "report.html"


def run_json_of(info, results):
    """run.json: the run's info, each test's result and exit code, and the flaky tests, for a pipeline."""
    data = dict(info)
    data["tests"] = {}
    data["flaky"] = []
    for result in results:
        data["tests"][result["test"]] = {"result": result["result"], "code": result["code"]}
        name = outcomes.without_repeat(result["test"])
        if result["flaky"] and name not in data["flaky"]:
            data["flaky"].append(name)
    return data


def write_json(path, data):
    """Write data as JSON, masked, making its folder first."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(masking.mask_data(data), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def write_text(path, text):
    """Write text, masked, making its folder first. (report.html is masked part by part, before it is escaped.)"""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix != ".html":
        text = masking.mask_text(text)
    path.write_text(text, encoding="utf-8")


def read_run(run_folder):
    """A finished run's info, results and chats (no chats when its private folder is gone), for csfoundryevals report.
    Gives back (info, results, chats)."""
    info = json.loads((run_folder / "share" / "run.json").read_text(encoding="utf-8"))
    results = json.loads((run_folder / "share" / "results.json").read_text(encoding="utf-8"))
    chats = {}
    if (run_folder / "private" / "chats.json").is_file():
        chats = json.loads((run_folder / "private" / "chats.json").read_text(encoding="utf-8"))
    return info, results, chats


def remove_old_private_folders(runs_folder, days):
    """Delete the private folder of every run older than days. Gives back how many were deleted."""
    if days is None or not runs_folder.is_dir():
        return 0
    # A run's folder is named by the time it started, like 2026-12-28_14-05-33, so names compare like times.
    oldest = time.strftime("%Y-%m-%d_%H-%M-%S", time.localtime(time.time() - days * 24 * 60 * 60))
    count = 0
    for run_folder in sorted(runs_folder.iterdir()):
        private = run_folder / "private"
        if run_folder.name < oldest and private.is_dir():
            shutil.rmtree(private)
            count = count + 1
    return count
