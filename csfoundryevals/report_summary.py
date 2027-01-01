"""summary.md, what a person (or a pipeline's run summary) reads first: what ran and how the tests ended, the tests
that did not pass and why, what a person should look at, a row for each test, the judges, a rejudge's verdicts,
the calibration and the trend. report_html.py uses the same tables.
"""

from csfoundryevals import history, outcomes

JUDGE_HEADERS = ["Judge", "Verdicts", "Pass", "Fail", "n/a", "Needs review", "Likely defect", "Tokens"]
REJUDGED_TITLE = "Each judge's verdict, in the recording and in this run"
REJUDGED_HEADERS = ["Test", "Judge", "Recording", "This run"]
CALIBRATION_TITLE = "How often each judge agrees with a person (grades.csv)"
CALIBRATION_HEADERS = ["Judge", "Graded", "Agree", "Agreement"]


def header_lines(info, results):
    """The first lines: the mode and the exit code, how the tests ended, and the judges' calls and tokens."""
    lines = ["Mode: " + info["mode"] + ". " + info["summary"], counts_line(results)]
    tokens = history.counts_of(results)["tokens"]
    if info["judge_calls"] > 0 or tokens > 0:
        lines.append("Judges: " + str(info["judge_calls"]) + " calls, " + str(tokens) + " tokens in this run.")
    return lines


def counts_line(results):
    """How many tests ended each way, like "Tests: 4 passed, 1 failed, 0 stopped by a problem, 0 skipped."."""
    counts = history.counts_of(results)
    line = "Tests: " + str(counts["passed"]) + " passed, " + str(counts["failed"]) + " failed, "
    line = line + str(counts["stopped"]) + " stopped by a problem, " + str(counts["skipped"]) + " skipped"
    if counts["known defect"] > 0:
        line = line + ", " + str(counts["known defect"]) + " known defect(s), which don't fail the run"
    return line + "."


def summary_text(info, results, trend, agreement):
    """The whole of summary.md, in Markdown."""
    lines = ["# csfoundryevals run " + info["run"], ""]
    for line in header_lines(info, results):
        lines = lines + [line, ""]
    problems = []
    for result in results:
        if result["result"] in ["failed", "stopped"]:
            problems.append("- " + result["result"] + ": " + result["test"] + ": " + one_line(result["reason"], 300))
    lines = lines + section("Tests that did not pass", problems)
    lines = lines + section("For a person to look at", attention_lines(results))
    rows = []
    for result in results:
        row = [result["test"], result["result"], checks_cell(result), judges_cell(result)]
        rows.append(row + [result.get("captured_on", "unknown")])
    lines = lines + section("Tests", markdown_table(["Test", "Result", "Checks", "Judges", "Captured on"], rows))
    lines = lines + section("Judges", markdown_table(JUDGE_HEADERS, judge_rows(results)))
    lines = lines + section(REJUDGED_TITLE, markdown_table(REJUDGED_HEADERS, rejudged_rows(results)))
    if agreement is not None:
        found = markdown_table(CALIBRATION_HEADERS, agreement["rows"]) + [""] + agreement["disagree"]
        lines = lines + section(CALIBRATION_TITLE, found)
    lines = lines + section("Trend of the last runs, oldest first", [trend_line(trend)])
    return "\n".join(lines) + "\n"


def section(title, lines):
    """A section of summary.md: its heading and lines, or nothing when it has no lines."""
    if len(lines) == 0:
        return []
    return ["## " + title, ""] + lines + [""]


def markdown_table(headers, rows):
    """A Markdown table's lines (none when it has no rows). A "|" in a cell would end it, so it is escaped."""
    if len(rows) == 0:
        return []
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    for row in rows:
        cells = []
        for value in row:
            cells.append(one_line(value, 200).replace("|", "\\|"))
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def one_line(text, size):
    """Text on one line, cut to size characters."""
    text = " ".join(str(text).split())
    if len(text) > size:
        text = text[: size - 3] + "..."
    return text


def result_text(check):
    """A check's result as the reports show it: pass, fail, n/a or fail (not critical), with a judged score's
    triage, like "pass (needs review)"."""
    text = check["result"]
    if check["result"] == "fail" and not check.get("critical", True):
        text = "fail (not critical)"
    if check.get("triage", "") != "":
        text = text + " (" + check["triage"] + ")"
    return text


def attention_lines(results):
    """What a person should look at, one line each: flaky tests, known defects, then judged scores below full
    marks (likely defects first)."""
    lines = []
    reviews = []
    for result in results:
        name = outcomes.without_repeat(result["test"])
        flaky = "- flaky: " + name + " (some repeats passed and some failed)"
        if result["flaky"] and flaky not in lines:
            lines.append(flaky)
        if result["result"] == "known defect":
            lines.append("- known defect: " + result["test"] + ": " + one_line(result["reason"], 300))
        for check in result["checks"]:
            triage = check.get("triage", "")
            line = "- " + triage + ": " + result["test"] + ": " + check["check"] + ": " + one_line(check["reason"], 200)
            if triage.startswith("likely defect"):
                lines.append(line)
            elif triage != "":
                reviews.append(line)
    return lines + reviews


def checks_cell(result):
    """How a test's plain checks ended, like "4 pass, 1 fail"."""
    counts = {}
    for check in result["checks"]:
        if not check["check"].startswith("judge "):
            word = result_text(check)
            counts[word] = counts.get(word, 0) + 1
    parts = []
    for word in counts:
        parts.append(str(counts[word]) + " " + word)
    return ", ".join(parts)


def judges_cell(result):
    """Each judge's verdict in a test, like "relevance: pass; groundedness: pass (needs review)"."""
    parts = []
    for check in result["checks"]:
        if check["check"].startswith("judge "):
            parts.append(check["check"][len("judge ") :] + ": " + result_text(check))
    return "; ".join(parts)


def judge_rows(results):
    """A row for each judge in the run: how many verdicts, how they ended, their triage, and their tokens."""
    found = {}
    for result in results:
        for check in result["checks"]:
            if check["check"].startswith("judge "):
                name = check["check"][len("judge ") :]
                if name not in found:
                    found[name] = {"verdicts": 0, "pass": 0, "fail": 0, "n/a": 0, "review": 0, "defect": 0, "tokens": 0}
                counts = found[name]
                counts["verdicts"] = counts["verdicts"] + 1
                counts[check["result"]] = counts[check["result"]] + 1
                if check.get("triage", "").startswith("likely defect"):
                    counts["defect"] = counts["defect"] + 1
                elif check.get("triage", "") != "":
                    counts["review"] = counts["review"] + 1
        for judged in result["judged"]:
            if judged["judge"] in found:
                found[judged["judge"]]["tokens"] = found[judged["judge"]]["tokens"] + judged["tokens"]
    rows = []
    for name in found:
        counts = found[name]
        row = [name, counts["verdicts"], counts["pass"], counts["fail"], counts["n/a"], counts["review"]]
        rows.append(row + [counts["defect"], counts["tokens"]])
    return rows


def rejudged_rows(results):
    """A rejudge's table: a row for each judge call, with its verdict in the recording and in this run."""
    rows = []
    for result in results:
        for judged in result["judged"]:
            if "before" in judged:
                judge = judged["judge"]
                if judged["whole_chat"]:
                    judge = judge + " (whole chat)"
                rows.append([result["test"], judge, judged["before"], judged["verdict"]])
    return rows


def trend_line(trend):
    """The trend on one line, oldest run first: the tests that went as expected out of all, like "21/22 · 22/22"."""
    parts = []
    for row in trend:
        parts.append(str(int(row["passed"]) + int(row["known_defects"])) + "/" + row["tests"])
    if len(parts) == 0:
        return "This is the first run."
    return "As expected, out of all tests: " + " · ".join(parts)


def comparison_text(info, results, other_info, other_results):
    """compare.md: two runs side by side: how the tests ended in each, the tests whose result changed, and the
    judge verdicts that changed."""
    first = info["run"]
    second = other_info["run"]
    lines = ["# csfoundryevals runs " + first + " and " + second, ""]
    lines = lines + [first + ": " + info["mode"] + ". " + counts_line(results), ""]
    lines = lines + [second + ": " + other_info["mode"] + ". " + counts_line(other_results), ""]
    changed = []
    verdicts = []
    for result in results:
        other = find_result(other_results, result["test"])
        if other is not None:
            if other["result"] != result["result"]:
                changed.append([result["test"], result["result"], other["result"]])
            verdicts = verdicts + verdict_changes(result, other)
    only_one = only_in(results, other_results, first) + only_in(other_results, results, second)
    lines = lines + section("Tests whose result changed", markdown_table(["Test", first, second], changed))
    headers = ["Test", "Judge", first, second]
    lines = lines + section("Judge verdicts that changed", markdown_table(headers, verdicts))
    lines = lines + section("Tests in only one of the runs", only_one)
    if len(changed) == 0 and len(verdicts) == 0:
        lines = lines + ["Every test in both runs ended the same way, with the same judge verdicts.", ""]
    return "\n".join(lines)


def find_result(results, test):
    """A test's result in a run's results, or None when the run doesn't have it."""
    for result in results:
        if result["test"] == test:
            return result
    return None


def verdict_changes(result, other):
    """A test's judge verdicts that changed from one run to the other: [test, judge, verdict, other verdict]."""
    rows = []
    for number in range(min(len(result["judged"]), len(other["judged"]))):
        judged = result["judged"][number]
        other_judged = other["judged"][number]
        if judged["judge"] == other_judged["judge"] and judged["verdict"] != other_judged["verdict"]:
            rows.append([result["test"], judged["judge"], judged["verdict"], other_judged["verdict"]])
    return rows


def only_in(results, other_results, name):
    """A line for each test of results that other_results doesn't have."""
    lines = []
    for result in results:
        if find_result(other_results, result["test"]) is None:
            lines.append("- only in " + name + ": " + result["test"])
    return lines
