"""Answers that change from run to run: how a test ends, known defects, the triage of judged scores, and flaky
tests found by repeats.

- At a test's end, every chat is checked for an error reply (unless the test did that itself), and the test fails
  when a check failed or triage found a likely defect in a critical test.
- cf.known_defect("BUG-12: ...") marks a test the agent is known to fail. Its failure is then expected (pytest's
  xfail) and doesn't fail the run. Its pass fails the run, because the defect may be fixed: check it and remove
  the mark.
- Triage says which judged scores a person should read: a score below full marks needs review. If the judge's
  reason has one of the project's [triage] critical_phrases (like "even though"), it is a likely defect, and a
  likely defect fails a test whose severity is critical (cf.severity, else [defaults] severity, else major).
- pytest --live --repeat 3 runs each test three times, named test[r1], test[r2] and test[r3]. A test whose
  repeats disagree (some passed, some failed because of the agent) is flaky. Its failed repeats still fail the run.
  The flaky tests are found from the results at the run's end (run_end.py).
"""

import math
import re

import pytest

from csfoundryevals import checks, run, verdicts

SEVERITIES = ["critical", "major", "minor"]
# A repeat's part of a test's name: [r2] alone, or -r2] after the test's own parameters, like test[a-r2].
REPEAT_PART = re.compile(r"[\[-]r[0-9]+\]$")


def known_defect(why):
    """Mark a test the agent is known to fail, like "BUG-12: quotes the wrong refund window". Call it at the test's
    start. Its failure then doesn't fail the run; its pass does, until the mark is removed."""
    run.current()["known_defect"] = why


def severity(level):
    """How bad a failure of this test is: critical, major or minor. A likely defect fails a critical test."""
    if level not in SEVERITIES:
        raise RuntimeError("setup: severity '" + str(level) + "' must be one of: " + ", ".join(SEVERITIES))
    run.current()["severity"] = level


def severity_of(record):
    """A test's severity: its own, else the project's [defaults] severity, else major."""
    default = run.RUN["settings"].get("defaults", {}).get("severity", "major")
    return record.get("severity", default)


def end_test(record, stopped, failure):
    """Decide how a test ends. stopped says whether an AssertionError stopped it, and failure is its text. A test
    that ran to its end has its chats checked for an error reply, and fails on a failed check or on a likely
    defect in a critical test. A known defect turns a failure into an expected one (pytest's xfail), and a pass
    into a failure."""
    if stopped and failure == "":
        failure = "an assert in the test failed"
    if not stopped:
        check_error_replies(record)
        failure = failures_of(record)
    # Flaky tests are found from this (mark_flaky): whether the agent failed, not a problem like a sign-in.
    record["agent_failed"] = failure != ""
    known = record.get("known_defect", "")
    if failure != "" and known != "":
        pytest.xfail("known defect (" + known + "): " + failure)
    if failure != "" and not stopped:
        raise AssertionError(failure)
    if failure == "" and known != "":
        message = "the known defect (" + known + ") did not show, so it may be fixed: check it and remove"
        raise AssertionError(message + " cf.known_defect")


def check_error_replies(record):
    """Check each chat of the test for an error reply, in the turns the test's own expect_no_error didn't look at:
    all of them, or those after its last check of that chat. (A test of On Error expects one, and checks it.)"""
    for number in range(len(record["chats"])):
        chat = record["chats"][number]
        checked = chat.get("errors_checked", 0)
        if checked >= len(chat["turns"]):
            continue
        where = ""
        if len(record["chats"]) > 1:
            where = " in chat " + str(number + 1)
        try:
            checks.expect_no_error_after(chat, checked, where)
        except AssertionError:
            pass  # with [run] keep_going = false: the failed check is kept, and failures_of lists it


def failures_of(record):
    """Why a test that ran to its end fails, one line each: its failed checks, and its likely defects when it is
    critical. "" when it passes."""
    lines = []
    failed = checks.failed_checks(record)
    if failed != "":
        lines.append(failed)
    if severity_of(record) == "critical":
        for check in record["checks"]:
            if check.get("triage", "").startswith("likely defect"):
                lines.append(check["check"] + ": " + check["triage"] + ", in a critical test: " + check["reason"])
    return "\n".join(lines)


def triage_judge(name, result, kind):
    """Triage the judge's latest result, and keep it with its check for the report and failures_of. kind is the
    judge's kind (judges.py JUDGES) or "rubric"."""
    check = run.current()["checks"][-1]
    found = triage(name, result, kind)
    if check["result"] != "n/a" and found != "":
        check["triage"] = found


def triage(name, result, kind):
    """ "" (full marks, or no score to triage), "needs review" (a score below full marks) or "likely defect:
    '<phrase>'" (and the judge's reason for that score has one of the critical phrases)."""
    best = best_score(name, result, kind)
    if best is None:
        return ""
    phrases = run.RUN["settings"].get("triage", {}).get("critical_phrases", [])
    found = ""
    for score, reason in scores_of(name, result):
        # best is an end of the scale, so any other score is below full marks.
        if isinstance(score, (int, float)) and not math.isnan(score) and score != best:
            found = "needs review"
            for phrase in phrases:
                if phrase.lower() in str(reason).lower():
                    return "likely defect: '" + phrase + "'"
    return found


def best_score(name, result, kind):
    """Full marks on a judge's scale; None for one with no score to triage: a yes or no, an answer, or plain maths
    (it gives no reason)."""
    if kind == "nlp" or name in verdicts.LABEL_JUDGES or name + "_answer" in result:
        return None
    # The safety judges (and a content_safety rubric) score harm, so 0 is full marks.
    if name in verdicts.HARM_JUDGES or result.get(name + "_lower_is_better", False):
        return 0
    if name in verdicts.YES_NO_SCORES:
        return 1
    # A rubric's steps are scored from 0 to 10, and the SDK's model judges from 1 to 5.
    if kind == "rubric":
        return 10
    return 5


def scores_of(name, result):
    """Each score in a judge's result with the judge's reason for it: one for a reply, one per turn for a whole
    chat."""
    per_turn = result.get("evaluation_per_turn")
    if per_turn is None or name in verdicts.HARM_JUDGES:
        return [[result.get(name + "_score", result.get(name)), result.get(name + "_reason")]]
    scores = per_turn.get(name + "_score", per_turn.get(name))
    pairs = []
    for number in range(len(scores)):
        # A turn that could not be judged has no score to triage.
        if per_turn[name + "_result"][number] == "not_applicable":
            continue
        pairs.append([scores[number], per_turn[name + "_reason"][number]])
    return pairs


def without_repeat(name):
    """A test's name without its repeat: test for test[r2], and test[a] for test[a-r2]."""
    found = REPEAT_PART.search(name)
    if found is None:
        return name
    if found.group(0).startswith("["):
        return name[: found.start()]
    return name[: found.start()] + "]"


def mark_flaky(results):
    """Mark the tests whose repeats disagree: some passed and some failed because of the agent. A repeat stopped by
    a problem (a sign-in, a service) doesn't count. Gives back their names without the repeat."""
    seen = {}
    for result in results:
        if result["agent_failed"] is not None:
            key = without_repeat(result["test"])
            if key not in seen:
                seen[key] = []
            if result["agent_failed"] not in seen[key]:
                seen[key].append(result["agent_failed"])
    flaky = []
    for key in seen:
        if len(seen[key]) == 2:
            flaky.append(key)
    for result in results:
        if without_repeat(result["test"]) in flaky:
            result["flaky"] = True
    return flaky
