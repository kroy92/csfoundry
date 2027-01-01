"""report.html: the run's header, a table with a row for each test and a column for each check and judge, what a
person should look at, the judges, a rejudge's verdicts, the calibration and the trend; then each test in full.
The private report also has each chat as a timeline and links to the saved judge calls; the shared one has the
chats only when the project shares chat text. Every part is masked, then escaped.
"""

import html

from csfoundryevals import masking, report_summary
from csfoundryevals.timeline import timeline_text
from csfoundryevals.trace import build_trace

STYLE = (
    "body{font-family:Segoe UI,Arial,sans-serif;margin:24px;color:#222}"
    "table{border-collapse:collapse;margin:6px 0 18px}th,td{border:1px solid #ccc;padding:4px 8px;"
    "text-align:left;vertical-align:top}th{background:#f2f2f2}pre{background:#f7f7f7;padding:8px}"
)
TREND_HEADERS = ["Run", "Mode", "Tests", "Passed", "Failed", "Stopped", "Known defects", "Flaky", "Needs review"]
TREND_COLUMNS = ["run", "mode", "tests", "passed", "failed", "stopped", "known_defects", "flaky", "needs_review"]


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


def page(info, results, chats, trend, agreement, private):
    """The whole page. chats are each test's chats to show (none in a shared report without chat text); private
    says whether this is the private report, which links the judge calls."""
    title = "csfoundryevals run " + info["run"]
    parts = ["<!DOCTYPE html><html><head><meta charset='utf-8'><title>" + safe(title) + "</title>"]
    parts.append("<style>" + STYLE + "</style></head><body><h1>" + safe(title) + "</h1>")
    for line in report_summary.header_lines(info, results):
        parts.append("<p>" + safe(line) + "</p>")
    parts.append("<h2>Tests</h2>" + tests_table(results))
    to_look_at = report_summary.attention_lines(results)
    if len(to_look_at) > 0:
        parts.append("<h2>For a person to look at</h2><ul>")
        for line in to_look_at:
            parts.append("<li>" + safe(line[2:]) + "</li>")
        parts.append("</ul>")
    judge_rows = report_summary.judge_rows(results)
    if len(judge_rows) > 0:
        parts.append("<h2>Judges</h2>" + table(report_summary.JUDGE_HEADERS, judge_rows))
    rejudged = report_summary.rejudged_rows(results)
    if len(rejudged) > 0:
        title = report_summary.REJUDGED_TITLE
        parts.append("<h2>" + safe(title) + "</h2>" + table(report_summary.REJUDGED_HEADERS, rejudged))
    if agreement is not None:
        title = report_summary.CALIBRATION_TITLE
        parts.append("<h2>" + safe(title) + "</h2>" + table(report_summary.CALIBRATION_HEADERS, agreement["rows"]))
        for line in agreement["disagree"]:
            parts.append("<p>" + safe(line[2:]) + "</p>")
    parts.append("<h2>Trend of the last runs, oldest first</h2>" + trend_table(trend))
    for result in results:
        parts.append(test_details(result, chats.get(result["test"], []), private))
    parts.append("</body></html>")
    return "\n".join(parts)


def tests_table(results):
    """A row for each test: its result and reason, then a column for each check and judge of the run, in the
    order they first came."""
    names = []
    for result in results:
        for check in result["checks"]:
            if check["check"] not in names:
                names.append(check["check"])
    rows = []
    for result in results:
        row = [result["test"], result["result"], report_summary.one_line(result["reason"], 150)]
        row.append(result.get("captured_on", "unknown"))
        for name in names:
            found = []
            for check in result["checks"]:
                if check["check"] == name:
                    found.append(report_summary.result_text(check))
            row.append(", ".join(found))
        rows.append(row)
    return table(["Test", "Result", "Reason", "Captured on"] + names, rows)


def trend_table(trend):
    """The project's last runs, oldest first (trend.csv)."""
    rows = []
    for found in trend:
        row = []
        for column in TREND_COLUMNS:
            row.append(found[column])
        rows.append(row)
    if len(rows) == 0:
        return "<p>This is the first run.</p>"
    return table(TREND_HEADERS, rows)


def test_details(result, chats, private):
    """One test in full: how it ended, its checks and judges, the judge calls it made, and its chats."""
    parts = ["<h2>" + safe(result["test"] + ": " + result["result"]) + "</h2>"]
    if result["reason"] != "":
        parts.append("<p>" + safe(result["reason"]) + "</p>")
    rows = []
    for check in result["checks"]:
        rows.append([check["check"], report_summary.result_text(check), check["reason"]])
    if len(rows) > 0:
        parts.append(table(["Check or judge", "Result", "Reason"], rows))
    # A live run saved each judge call, its question and answer, in the run's private folder (judges.py). The
    # private report sits in that folder, so its links leave out "private/".
    links = []
    for judged in result["judged"]:
        if private and judged["call"].startswith("private/"):
            call = judged["call"][len("private/") :]
            links.append("<a href='" + safe(call) + "'>" + safe(judged["judge"]) + "</a>")
    if len(links) > 0:
        parts.append("<p>The judge calls: " + " ".join(links) + "</p>")
    number = 0
    for chat in chats:
        number = number + 1
        parts.append("<h3>" + safe("Chat " + str(number) + " with agent " + chat["agent"]) + "</h3>")
        parts.append("<pre>" + safe(timeline_text(build_trace(chat["turns"]))) + "</pre>")
    return "\n".join(parts)
