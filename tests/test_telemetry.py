"""How a check reports missing evidence and spends its wait, with a made-up clock and service."""

import json
from datetime import datetime
from types import SimpleNamespace

import pytest
import requests
from chat_fakes import new_run
from urllib3.exceptions import ReadTimeoutError

import csfoundryevals as cf
from csfoundryevals import app_insights, masking, run
from csfoundryevals.exit_codes import code_of_error

COLUMNS = [{"name": "timestamp"}, {"name": "result"}]
EARLY = ["2026-12-23T10:14:59Z", "Filtered"]
LATE = ["2026-12-23T10:15:01Z", "Filtered"]


def table(rows):
    """The JSON body of a successful query."""
    return json.dumps({"tables": [{"columns": COLUMNS, "rows": rows}]})


def fake_reads(monkeypatch, answers):
    """Give each request a body, HTTP status or error and keep its start time and timeout."""
    new_run(monkeypatch, "live", None, {"app_insights": {"app_id": "example"}})
    monkeypatch.setattr(masking, "HIDDEN_VALUES", [])
    monkeypatch.setattr(masking, "ALIASES", {})
    clock = {"now": 0, "sign_in": 0, "oversleep": 0, "read": 0, "requests": [], "sign_ins": []}

    def now():
        return clock["now"]

    def sleep(seconds):
        clock["now"] = now() + seconds + clock["oversleep"]

    def sign_in(settings, scope):
        clock["sign_ins"].append(now())
        clock["now"] = now() + clock["sign_in"]
        return "example"

    def post(address, headers, json, timeout):
        clock["requests"].append([now(), timeout])
        clock["now"] = now() + clock["read"]
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, int):
            return SimpleNamespace(status_code=answer, text="")
        return response(answer)

    monkeypatch.setattr(app_insights, "time", SimpleNamespace(monotonic=now, sleep=sleep))
    monkeypatch.setattr(app_insights.sign_in_app, "service_token", sign_in)
    monkeypatch.setattr(app_insights.requests, "post", post)
    return clock


def response(body):
    """Decode the body when the check asks for JSON, just like Requests."""

    def read_json():
        return json.loads(body)

    return SimpleNamespace(status_code=200, json=read_json)


def question():
    """One question sent at 10:15 UTC by the test computer's clock."""
    turns = [{"replies": []}, {"replies": [{"conversation": {"id": "made-up-chat"}}]}]
    sent_at = datetime.fromisoformat("2026-12-23T10:15:00Z").timestamp()
    return {"number": 1, "turns": turns, "questions": 1, "sent_at": sent_at, "question_turn": 1}


def check_missing(reason):
    """An optional check continues and a required check stops with 4. Both explain why."""
    for required in [False, True]:
        if required:
            with pytest.raises(RuntimeError) as problem:
                cf.expect_answer_outcome(question(), "Filtered", wait_s=0)
            assert code_of_error(problem.value) == 4
        else:
            cf.expect_answer_outcome(question(), "Filtered", wait_s=0, critical=False)
        check = run.current()["checks"][-1]
        assert check["result"] == "n/a" and check["critical"] == required
        assert reason in check["reason"]


def test_an_empty_or_unreadable_body_cannot_grade_the_reply(monkeypatch):
    for body in ["", "not JSON", "null", "[]", "{}", '{"tables":null}', '{"tables":{}}']:
        fake_reads(monkeypatch, [body, body])
        check_missing("table")


def test_only_a_usable_conversation_can_start_a_query(monkeypatch):
    for broken in ["unknown", [None], {"id": 7}, {"id": "  "}]:
        clock = fake_reads(monkeypatch, [])
        chat = question()
        replies = chat["turns"][1]["replies"]
        replies.insert(0, {"conversation": broken})
        assert app_insights.conversation_id(chat) == replies[1]["conversation"]["id"]
        replies.pop()
        cf.expect_answer_outcome(chat, "Filtered", wait_s=0, critical=False)
        assert run.current()["checks"][-1]["result"] == "n/a"
        with pytest.raises(RuntimeError, match="^service: .*conversation id") as problem:
            cf.expect_answer_outcome(chat, "Filtered", wait_s=0)
        assert code_of_error(problem.value) == 4
        assert not clock["requests"] and not masking.HIDDEN_VALUES


def test_the_whole_table_must_be_readable(monkeypatch):
    for broken in [
        None,
        {"rows": []},
        {"columns": None, "rows": []},
        {"columns": [], "rows": []},
        {"columns": [None], "rows": []},
        {"columns": [{}], "rows": []},
        {"columns": COLUMNS + COLUMNS, "rows": []},
        {"columns": [{"name": []}], "rows": []},
        {"columns": COLUMNS},
        {"columns": COLUMNS, "rows": None},
        {"columns": COLUMNS, "rows": [None]},
        {"columns": COLUMNS, "rows": [LATE, ["Filtered"]]},
        {"columns": COLUMNS, "rows": [LATE + ["extra"]]},
    ]:
        body = json.dumps({"tables": [broken]})
        fake_reads(monkeypatch, [body, body])
        check_missing("table")


def test_a_timeout_reading_the_body_is_still_a_timeout(monkeypatch):
    wrapped = requests.ConnectionError(ReadTimeoutError(None, None, "read timed out"))
    for timeout in [requests.ReadTimeout(), wrapped, requests.ConnectionError(requests.ReadTimeout())]:
        fake_reads(monkeypatch, [timeout, timeout])
        check_missing("timed out")


def test_an_optional_check_shows_na_when_the_service_cannot_be_read(monkeypatch):
    # A short wait can end while connecting. Like a read that timed out, an optional check then shows n/a.
    for answer, reason in [
        (requests.ConnectionError("offline"), "connection: could not reach"),
        (requests.ConnectTimeout(), "connection: timed out connecting"),
        (429, "throttled: Application Insights answered 429"),
        (503, "service: Application Insights answered 503"),
    ]:
        fake_reads(monkeypatch, [answer, answer])
        cf.expect_answer_outcome(question(), "Filtered", wait_s=0, critical=False)
        check = run.current()["checks"][-1]
        assert check["result"] == "n/a" and reason in check["reason"]
        assert run.current()["app_insights"][-1]["problem"] == reason.split(":")[0]
        # A required check still stops with 4.
        with pytest.raises(RuntimeError, match="^" + reason) as problem:
            cf.expect_answer_outcome(question(), "Filtered", wait_s=0)
        assert code_of_error(problem.value) == 4


def test_a_refused_sign_in_still_stops_an_optional_check(monkeypatch):
    fake_reads(monkeypatch, [403])
    with pytest.raises(RuntimeError, match="^sign-in:") as problem:
        cf.expect_answer_outcome(question(), "Filtered", wait_s=0, critical=False)
    assert code_of_error(problem.value) == 3


def test_a_failed_sign_in_stops_before_the_query(monkeypatch):
    clock = fake_reads(monkeypatch, [])

    def refused(settings, scope):
        raise RuntimeError("sign-in: access denied")

    monkeypatch.setattr(app_insights.sign_in_app, "service_token", refused)
    with pytest.raises(RuntimeError, match="^sign-in:") as problem:
        cf.expect_answer_outcome(question(), "Filtered", wait_s=1, critical=False)
    assert code_of_error(problem.value) == 3 and clock["requests"] == []


def test_zero_allows_one_normal_read_even_with_a_slow_sign_in(monkeypatch):
    clock = fake_reads(monkeypatch, [table([])])
    clock["sign_in"] = 5
    cf.expect_answer_outcome(question(), "Filtered", wait_s=0, critical=False)
    assert clock["requests"] == [[5, 60]]


def test_each_read_only_has_the_time_left_after_sign_in(monkeypatch):
    for wait in [1, 20, 30]:
        clock = fake_reads(monkeypatch, [table([]), table([LATE])])
        clock["sign_in"] = 0.25
        cf.expect_answer_outcome(question(), "Filtered", wait_s=wait, critical=False)
        assert len(clock["requests"]) == 2
        for start, timeout in clock["requests"]:
            assert start < wait and timeout == wait - start
        assert "verified link" in run.current()["checks"][-1]["reason"]


def test_sign_in_can_use_up_the_whole_wait(monkeypatch):
    clock = fake_reads(monkeypatch, [])
    clock["sign_in"] = 1
    cf.expect_answer_outcome(question(), "Filtered", wait_s=1, critical=False)
    assert clock["requests"] == []
    assert clock["sign_ins"] == [0]
    assert "before" in run.current()["checks"][-1]["reason"]
    assert "first query" in run.current()["checks"][-1]["reason"]


def test_sign_in_can_use_up_the_time_left_for_a_retry(monkeypatch):
    clock = fake_reads(monkeypatch, [table([])])
    clock["sign_in"] = 1
    with pytest.raises(RuntimeError) as problem:
        cf.expect_answer_outcome(question(), "Filtered", wait_s=3)
    assert code_of_error(problem.value) == 4
    assert clock["sign_ins"] == [0, 2]
    assert clock["requests"] == [[1, 2]]
    check = run.current()["checks"][-1]
    assert check["result"] == "n/a"
    assert "no events" in check["reason"] and "before the retry" in check["reason"]


def test_query_preparation_counts_towards_the_wait(monkeypatch):
    clock = fake_reads(monkeypatch, [table([LATE])])

    def lookup(chat):
        clock["now"] = clock["now"] + 2
        return "made-up-chat"

    monkeypatch.setattr(app_insights, "conversation_id", lookup)
    cf.expect_answer_outcome(question(), "Filtered", wait_s=1, critical=False)
    assert clock["requests"] == []
    assert clock["sign_ins"] == []
    assert "before" in run.current()["checks"][-1]["reason"]
    assert "first query" in run.current()["checks"][-1]["reason"]


def test_an_oversleep_or_late_response_cannot_start_another_request(monkeypatch):
    clock = fake_reads(monkeypatch, [table([])])
    clock["oversleep"] = 1
    cf.expect_answer_outcome(question(), "Filtered", wait_s=1, critical=False)
    assert clock["requests"] == [[0, 1]]
    assert clock["sign_ins"] == [0]
    clock = fake_reads(monkeypatch, [table([LATE])])
    clock["read"] = 2
    cf.expect_answer_outcome(question(), "Filtered", wait_s=1, critical=False)
    assert clock["requests"] == [[0, 1]]
    check = run.current()["checks"][-1]
    assert check["result"] == "n/a" and "after the wait" in check["reason"]


def test_either_clock_can_be_ahead(monkeypatch):
    for row in [EARLY, LATE]:
        body = table([row])
        fake_reads(monkeypatch, [body, body])
        check_missing("clock")
        assert "verified link" in run.current()["checks"][-1]["reason"]


def test_one_match_cannot_rule_out_a_later_event(monkeypatch):
    second = ["2026-12-23T10:15:02Z", "Answered"]
    clock = fake_reads(monkeypatch, [table([LATE]), table([LATE, second])])
    for reason in ["verified link", "Several events"]:
        clock["now"] = clock["now"] + 1
        cf.expect_answer_outcome(question(), "Filtered", wait_s=0, critical=False)
        check = run.current()["checks"][-1]
        assert check["result"] == "n/a" and reason in check["reason"]
