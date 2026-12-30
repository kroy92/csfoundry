"""The project's history of runs, in its runs folder: history.jsonl, one line for each test of each run, and
trend.csv, one row for each run, for the trend in the reports and for a spreadsheet. Both stay when old private
folders are deleted. Both are masked, and hold no chat text.
"""

import csv
import json

from csfoundryevals import masking

TREND_COLUMNS = ["run", "mode", "exit_code", "tests", "passed", "failed", "stopped", "skipped", "known_defects"]
TREND_COLUMNS = TREND_COLUMNS + ["flaky", "needs_review", "likely_defects", "pass_rate", "judge_calls"]
TREND_COLUMNS = TREND_COLUMNS + ["judge_tokens", "minutes"]


def counts_of(results):
    """How many tests ended each way, how many are flaky, need review or have a likely defect, and the judges'
    tokens."""
    counts = {"tests": 0, "passed": 0, "failed": 0, "stopped": 0, "skipped": 0, "known defect": 0}
    counts["flaky"] = 0
    counts["needs review"] = 0
    counts["likely defect"] = 0
    counts["tokens"] = 0
    for result in results:
        counts["tests"] = counts["tests"] + 1
        counts[result["result"]] = counts[result["result"]] + 1
        if result["flaky"]:
            counts["flaky"] = counts["flaky"] + 1
        triage = triage_of(result)
        if triage != "":
            counts[triage] = counts[triage] + 1
        for judged in result["judged"]:
            counts["tokens"] = counts["tokens"] + judged["tokens"]
    return counts


def triage_of(result):
    """A test's worst triage: "likely defect", "needs review", or "" when every judged score had full marks."""
    found = ""
    for check in result["checks"]:
        triage = check.get("triage", "")
        if triage.startswith("likely defect"):
            return "likely defect"
        if triage != "":
            found = "needs review"
    return found


def add_run(runs_folder, info, results):
    """Add a run to the history: a line for each test in history.jsonl, and a row in trend.csv."""
    runs_folder.mkdir(parents=True, exist_ok=True)
    # "a" adds to the end of the file, so the earlier runs stay in it.
    with open(runs_folder / "history.jsonl", "a", encoding="utf-8") as file:
        for result in results:
            line = {"run": info["run"], "mode": info["mode"], "test": result["test"], "result": result["result"]}
            line["code"] = result["code"]
            line["severity"] = result["severity"]
            line["flaky"] = result["flaky"]
            line["known_defect"] = result["known_defect"]
            line["triage"] = triage_of(result)
            line["judges"] = []
            for judged in result["judged"]:
                line["judges"].append(judged["judge"] + ": " + judged["verdict"])
            file.write(json.dumps(masking.mask_data(line), ensure_ascii=False) + "\n")
    path = runs_folder / "trend.csv"
    is_new = not path.is_file()
    with open(path, "a", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=TREND_COLUMNS)
        if is_new:
            writer.writeheader()
        writer.writerow(trend_row(info, results))


def trend_row(info, results):
    """A run's row of trend.csv."""
    counts = counts_of(results)
    row = {"run": info["run"], "mode": info["mode"], "exit_code": info["exit_code"], "tests": counts["tests"]}
    for name in ["passed", "failed", "stopped", "skipped", "flaky"]:
        row[name] = counts[name]
    row["known_defects"] = counts["known defect"]
    row["needs_review"] = counts["needs review"]
    row["likely_defects"] = counts["likely defect"]
    # As expected: the tests that passed, and the known defects that showed.
    row["pass_rate"] = ""
    if counts["tests"] > 0:
        row["pass_rate"] = round((counts["passed"] + counts["known defect"]) / counts["tests"], 2)
    row["judge_calls"] = info["judge_calls"]
    row["judge_tokens"] = counts["tokens"]
    row["minutes"] = info["minutes"]
    return row


def last_rows(runs_folder, count):
    """The last count rows of trend.csv, oldest first (none before the first run)."""
    path = runs_folder / "trend.csv"
    if not path.is_file():
        return []
    with open(path, encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    return rows[-count:]
