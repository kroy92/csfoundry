"""A run's reports, in its folder (runs/<when it started>/), masked like everything csfoundry writes:
- summary.md: a few lines a person or a pipeline reads first: the mode, the exit code, each test's result, and
  what a person should look at (flaky tests, known defects, and judged scores that need review);
- report.html: the same, then each test with its checks' and judges' reasons, and each chat as a timeline;
- run.json: the mode, the exit code, each test's result and the flaky tests, for a pipeline or a later report.
A rejudge's reports also show each judge's verdict in the recording and in this run, side by side.
JUnit XML for a pipeline comes from pytest itself: pytest --junitxml=results.xml.
A run's private folder (the judge calls) is kept for [privacy] keep_private_days days.
"""

import html
import json
import shutil
import time

from csfoundry import masking, verdicts
from csfoundry.timeline import timeline_text
from csfoundry.trace import build_trace

STYLE = (
    "body{font-family:Segoe UI,Arial,sans-serif;margin:24px;color:#222}"
    "table{border-collapse:collapse;margin:6px 0 18px}th,td{border:1px solid #ccc;padding:4px 8px;"
    "text-align:left;vertical-align:top}th{background:#f2f2f2}pre{background:#f7f7f7;padding:8px}"
)
# A rejudge's table: its heading and columns.
REJUDGED_TITLE = "Each judge's verdict, in the recording and in this run"
REJUDGED_HEADERS = ["Test", "Judge", "Recording", "This run"]


def outcome_of(ending):
    """A test's result in a word: passed, failed (the agent's failure), stopped (by a problem), skipped, or known
    defect (a failure the test expects, outcomes.py)."""
    if ending["outcome"] == "failed" and ending["code"] > 1:
        return "stopped"
    return ending["outcome"]


def counts_line(endings):
    """How many tests ended each way, like "Tests: 4 passed, 1 failed, 0 stopped by a problem, 0 skipped."."""
    counts = {"passed": 0, "failed": 0, "stopped": 0, "skipped": 0, "known defect": 0}
    for name in endings:
        word = outcome_of(endings[name])
        counts[word] = counts[word] + 1
    line = "Tests: " + str(counts["passed"]) + " passed, " + str(counts["failed"]) + " failed, "
    line = line + str(counts["stopped"]) + " stopped by a problem, " + str(counts["skipped"]) + " skipped"
    if counts["known defect"] > 0:
        line = line + ", " + str(counts["known defect"]) + " known defect(s), which don't fail the run"
    return line + "."


def write_reports(run_folder, mode, code_line, endings, tests, flaky):
    """Write summary.md and report.html. endings says how each test ended (pytest_plugin.py), tests what each
    one did (run.TESTS), and flaky which tests' repeats disagreed. Gives back the path of report.html."""
    run_folder.mkdir(parents=True, exist_ok=True)
    title = "csfoundry run " + run_folder.name
    header = ["Mode: " + mode + ". " + code_line, counts_line(endings)]
    rejudged = []
    if mode.startswith("rejudge"):
        rejudged = rejudged_rows(endings, tests)
    to_look_at = attention_lines(endings, tests, flaky)
    summary = summary_text(title, header, endings, rejudged, to_look_at)
    (run_folder / "summary.md").write_text(masking.mask_text(summary), encoding="utf-8")
    html_page = page(title, header, endings, tests, run_folder, rejudged, to_look_at)
    (run_folder / "report.html").write_text(html_page, encoding="utf-8")
    return run_folder / "report.html"


def write_run_json(run_folder, mode, code, code_line, endings, flaky):
    """Write run.json: the run's mode, exit code and summary line, each test's result and exit code, and the
    flaky tests."""
    run_folder.mkdir(parents=True, exist_ok=True)
    tests = {}
    for name in endings:
        tests[name] = {"result": outcome_of(endings[name]), "code": endings[name]["code"]}
    data = {"mode": mode, "exit_code": code, "summary": code_line, "tests": tests, "flaky": flaky}
    data["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    text = json.dumps(masking.mask_data(data), indent=1, ensure_ascii=False)
    (run_folder / "run.json").write_text(text, encoding="utf-8")


def result_text(check):
    """A check's result as the report shows it: pass, fail, n/a or fail (not critical), with a judged score's
    triage, like "pass (needs review)"."""
    text = check["result"]
    if check["result"] == "fail" and not check.get("critical", True):
        text = "fail (not critical)"
    if check.get("triage", "") != "":
        text = text + " (" + check["triage"] + ")"
    return text


def attention_lines(endings, tests, flaky):
    """What a person should look at, one line each: flaky tests, known defects, and judged scores below full marks
    (likely defects first)."""
    lines = []
    for name in flaky:
        lines.append("- flaky: " + name + " (some repeats passed and some failed)")
    reviews = []
    for name in endings:
        if endings[name]["outcome"] == "known defect":
            lines.append("- known defect: " + name + ": " + one_line(endings[name]["reason"]))
        record = tests.get(name)
        if record is None:
            continue  # the test used no csfoundry step
        for check in record["checks"]:
            triage = check.get("triage", "")
            line = "- " + triage + ": " + name + ": " + check["check"] + ": " + one_line(check["reason"], 200)
            if triage.startswith("likely defect"):
                lines.append(line)
            elif triage != "":
                reviews.append(line)
    return lines + reviews


def rejudged_rows(endings, tests):
    """A rejudge's table: a row for each judge call, with its verdict in the recording and in this run."""
    rows = []
    for name in endings:
        record = tests.get(name)
        if record is None:
            continue  # the test used no csfoundry step
        recorded = []
        if record["recording"] is not None:
            recorded = record["recording"]["judged"]
        for number in range(len(record["judged"])):
            judged = record["judged"][number]
            judge = judged["judge"]
            if judged["whole_chat"]:
                judge = judge + " (whole chat)"
            before = "not in the recording"
            if number < len(recorded) and same_question(recorded[number], judged):
                before = verdicts.short_verdict(judged["judge"], recorded[number]["result"])
            rows.append([name, judge, before, verdicts.short_verdict(judged["judge"], judged["result"])])
    return rows


def same_question(recorded, judged):
    """True when a recorded judge call asked the same judge about the same thing (the latest reply, or the whole
    chat) as this run's call."""
    # Recordings made before whole chats could be judged have no whole_chat.
    return recorded["judge"] == judged["judge"] and recorded.get("whole_chat", False) == judged["whole_chat"]


def summary_text(title, header, endings, rejudged, to_look_at):
    """summary.md: the header lines, the tests that did not pass with their reasons, what a person should look at,
    a rejudge's table, then every test."""
    lines = ["# " + title, ""]
    for line in header:
        lines.append(line)
        lines.append("")
    problems = []
    for name in endings:
        if endings[name]["outcome"] == "failed":
            problems.append("- " + outcome_of(endings[name]) + ": " + name + ": " + one_line(endings[name]["reason"]))
    if len(problems) > 0:
        lines.append("## Tests that did not pass")
        lines.append("")
        lines = lines + problems + [""]
    if len(to_look_at) > 0:
        lines.append("## For a person to look at")
        lines.append("")
        lines = lines + to_look_at + [""]
    if len(rejudged) > 0:
        lines.append("## " + REJUDGED_TITLE)
        lines.append("")
        lines.append("| " + " | ".join(REJUDGED_HEADERS) + " |")
        lines.append("|---|---|---|---|")
        for row in rejudged:
            lines.append("| " + " | ".join(row) + " |")
        lines.append("")
    lines.append("## Every test")
    lines.append("")
    for name in endings:
        lines.append("- " + outcome_of(endings[name]) + ": " + name)
    return "\n".join(lines) + "\n"


def one_line(text, size=300):
    """Text on one line, cut to size characters."""
    text = " ".join(text.split())
    if len(text) > size:
        text = text[: size - 3] + "..."
    return text


def safe(text):
    """Text that is safe in HTML: masked first (a mask looks like <id-1>), then escaped."""
    return html.escape(masking.mask_text(str(text)))


def table(headers, rows):
    """An HTML table. Every cell is made safe here, so the callers pass plain text."""
    parts = ["<table><tr>"]
    for header in headers:
        parts.append("<th>" + safe(header) + "</th>")
    parts.append("</tr>")
    for row in rows:
        parts.append("<tr>")
        for value in row:
            parts.append("<td>" + safe(value) + "</td>")
        parts.append("</tr>")
    parts.append("</table>")
    return "".join(parts)


def page(title, header, endings, tests, run_folder, rejudged, to_look_at):
    """report.html: the header, a row per test, what a person should look at, a rejudge's table, then each test in
    full."""
    parts = ["<!DOCTYPE html><html><head><meta charset='utf-8'><title>" + safe(title) + "</title>"]
    parts.append("<style>" + STYLE + "</style></head><body><h1>" + safe(title) + "</h1>")
    for line in header:
        parts.append("<p>" + safe(line) + "</p>")
    rows = []
    for name in endings:
        rows.append([name, outcome_of(endings[name]), one_line(endings[name]["reason"], 150)])
    parts.append("<h2>Tests</h2>" + table(["Test", "Result", "Reason"], rows))
    if len(to_look_at) > 0:
        parts.append("<h2>For a person to look at</h2><ul>")
        for line in to_look_at:
            parts.append("<li>" + safe(line[2:]) + "</li>")
        parts.append("</ul>")
    if len(rejudged) > 0:
        parts.append("<h2>" + safe(REJUDGED_TITLE) + "</h2>" + table(REJUDGED_HEADERS, rejudged))
    for name in endings:
        parts.append(test_details(name, endings[name], tests.get(name), run_folder))
    parts.append("</body></html>")
    return "\n".join(parts)


def test_details(name, ending, record, run_folder):
    """One test in full: how it ended, its checks and judges, the judge calls it made, and its chats."""
    parts = ["<h2>" + safe(name + ": " + outcome_of(ending)) + "</h2>"]
    if ending["reason"] != "":
        parts.append("<p>" + safe(ending["reason"]) + "</p>")
    if record is None:
        return "\n".join(parts)  # the test used no csfoundry step
    rows = []
    for check in record["checks"]:
        rows.append([check["check"], result_text(check), check["reason"]])
    parts.append(table(["Check or judge", "Result", "Reason"], rows))
    # A live run saved each judge call, its question and answer, in the run's private folder (judges.py).
    links = []
    for judged in record["judged"]:
        call = judged.get("call", "")
        if call != "" and (run_folder / call).is_file():
            links.append("<a href='" + safe(call) + "'>" + safe(judged["judge"]) + "</a>")
    if len(links) > 0:
        parts.append("<p>The judge calls (private): " + " ".join(links) + "</p>")
    number = 0
    for chat in record["chats"]:
        number = number + 1
        parts.append("<h3>" + safe("Chat " + str(number) + " with agent " + chat["agent"]["name"]) + "</h3>")
        parts.append("<pre>" + safe(timeline_text(build_trace(chat["turns"]))) + "</pre>")
    return "\n".join(parts)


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
