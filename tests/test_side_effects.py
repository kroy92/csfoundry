"""Tests that change data, and the checks of what a chat saved (side_effects.py): the limits on writing tests,
the values a query can use, keeping to the chat's own rows, reading again, and replaying the rows. A fake answers
for Dataverse and a made-up agent for the chat, so nothing is called."""

import time
from types import SimpleNamespace

import pytest
import requests
from chat_fakes import fake_agent, message, new_run
from sign_in_fakes import fake_azure_sign_in

import csfoundryevals as cf
from csfoundryevals import dataverse, recordings, run, side_effects

AGENT = {"transport": "directline", "auth": "directline_token_endpoint", "token_endpoint": "env:HELPER_TOKEN"}
AGENT["writes_allowed"] = True
AGENT["user"] = "env:HELPER_TEST_USER"
SETTINGS = {"schema": 1, "agents": {"helper": AGENT}, "dataverse": {"url": "env:DATAVERSE_URL"}}
SETTINGS["limits"] = {"max_write_tests_per_run": 1}
# The chat opens at 2026-12-23 10:15:00 UTC in these tests.
OPENED = 1798020900
WINDOW = "createdon ge {chat_started} and createdon le {chat_finished}"
TICKETS = "cse_tickets?$filter=cse_ordernumber eq '1001' and " + WINDOW
TICKET = {"cse_ticketid": "ticket-1", "cse_title": "Order 1001: Damaged", "cse_details": "The box was crushed."}


def fake_tables(monkeypatch, tables):
    """Dataverse answers each GET with the next rows planned for its table. Gives back the addresses asked."""
    asked = []

    def get(url, headers, timeout):
        asked.append(url.split("/api/data/v9.2/")[1])
        table = dataverse.table_of(asked[-1])
        rows = tables[table].pop(0)

        def read_json():
            return {"value": rows}

        return SimpleNamespace(status_code=200, text="", json=read_json)

    monkeypatch.setattr(dataverse, "requests", SimpleNamespace(get=get, RequestException=requests.RequestException))
    monkeypatch.setenv("DATAVERSE_URL", "https://org1.crm.example.com/")
    monkeypatch.setenv("HELPER_TEST_USER", "test-user-1")
    fake_azure_sign_in(monkeypatch)
    return asked


def live_chat(monkeypatch, tmp_path, settings):
    """A live run with a chat opened at OPENED with the made-up agent."""
    new_run(monkeypatch, "live", tmp_path, settings)
    run.RUN["keep_going"] = True
    fake_agent(monkeypatch, [message("Hi")], [[message("I opened ticket Order 1001: Damaged.")]])
    monkeypatch.setattr(time, "time", made_up_clock)
    chat = cf.start("helper")
    cf.send(chat, "Order 1001 arrived damaged. Please open a ticket.")
    return chat


def made_up_clock():
    """The made-up clock of these tests: always the moment the chat opens."""
    return OPENED


def results():
    """What each check of the running test found: [check, result, reason]."""
    found = []
    for check in run.current()["checks"]:
        found.append([check["check"], check["result"], check["reason"]])
    return found


def test_a_test_that_writes_runs_live_only_within_the_limit_and_with_an_allowed_agent(monkeypatch, tmp_path):
    fake_agent(monkeypatch, [message("Hi")], [])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    cf.writes("opens a support ticket")
    cf.start("helper")
    assert run.current()["writes"] == "opens a support ticket"
    with pytest.raises(RuntimeError, match="^setup: call cf.writes before cf.start"):
        cf.writes("opens a support ticket")
    # The next test that writes is one too many for max_write_tests_per_run = 1.
    run.TESTS.clear()
    message_start = r"^setup: this test changes data \(opens a ticket\), but the run has reached \[limits\] "
    with pytest.raises(RuntimeError, match=message_start + "max_write_tests_per_run = 1$"):
        cf.writes("opens a ticket")

    # Without a limit in csfoundryevals.toml no test may write; a replay writes nothing, so it has no limit.
    no_limit = {"schema": 1, "agents": {"helper": AGENT}}
    new_run(monkeypatch, "live", tmp_path, no_limit)
    with pytest.raises(RuntimeError, match="max_write_tests_per_run = 0$"):
        cf.writes("opens a ticket")
    new_run(monkeypatch, "replay", tmp_path, no_limit)
    cf.writes("opens a ticket")

    # Only an agent with writes_allowed = true may chat in a test that writes.
    not_allowed = {"schema": 1, "agents": {"helper": dict(AGENT)}, "limits": {"max_write_tests_per_run": 5}}
    del not_allowed["agents"]["helper"]["writes_allowed"]
    new_run(monkeypatch, "live", tmp_path, not_allowed)
    cf.writes("opens a ticket")
    with pytest.raises(RuntimeError, match="^setup: this test changes data .* agent helper has no writes_allowed"):
        cf.start("helper")


def test_expect_rows_fills_in_the_values_saves_a_row_and_replays(monkeypatch, tmp_path):
    tables = {"cse_tickets": [[TICKET]], "systemusers": [[{"systemuserid": "user-1"}]], "cse_notes": [[], []]}
    asked = fake_tables(monkeypatch, tables)
    chat = live_chat(monkeypatch, tmp_path, SETTINGS)
    rows = cf.expect_rows(chat, TICKETS, at_least=1, at_most=1, not_null=["cse_details"], save_as="ticket")
    assert rows == [TICKET]
    window = "createdon ge 2026-12-23T10:15:00Z and createdon le 2026-12-23T10:16:00Z"
    assert asked[0] == "cse_tickets?$filter=cse_ordernumber eq '1001' and " + window
    # A saved row's column and the test user's id, looked up once per run.
    notes = "cse_notes?$filter=_cse_ticket_value eq {ticket.cse_ticketid} and _createdby_value eq {test_user_id}"
    cf.expect_no_rows(chat, notes)
    cf.expect_no_rows(chat, notes)
    assert asked[1] == "systemusers?$select=systemuserid&$filter=domainname eq 'test-user-1'"
    assert asked[2] == "cse_notes?$filter=_cse_ticket_value eq ticket-1 and _createdby_value eq user-1"
    assert len(asked) == 4
    expected = [
        ["expect_rows", "pass", "Expected 1 row in cse_tickets, each with cse_details. Found 1 row."],
        ["expect_no_rows", "pass", "Expected no row in cse_notes. Found 0 rows."],
        ["expect_no_rows", "pass", "Expected no row in cse_notes. Found 0 rows."],
    ]
    assert results() == expected
    recordings.save(recordings.path_of(tmp_path, run.test_name()), run.current())

    # The replay grades the recorded rows again and asks Dataverse nothing.
    new_run(monkeypatch, "replay", tmp_path, SETTINGS)
    run.RUN["keep_going"] = True
    chat = cf.start("helper")
    cf.send(chat, "Order 1001 arrived damaged. Please open a ticket.")
    cf.expect_rows(chat, TICKETS, at_least=1, at_most=1, not_null=["cse_details"], save_as="ticket")
    cf.expect_no_rows(chat, notes)
    cf.expect_no_rows(chat, notes)
    assert results() == expected
    assert len(asked) == 4


def test_a_query_keeps_to_the_chat_and_uses_known_values(monkeypatch, tmp_path):
    fake_tables(monkeypatch, {"cse_tickets": [[], [TICKET, TICKET]]})
    chat = live_chat(monkeypatch, tmp_path, SETTINGS)
    with pytest.raises(RuntimeError, match=r"^setup: expect_rows: the query must keep to this chat's rows"):
        cf.expect_rows(chat, "cse_tickets?$filter=cse_ordernumber eq '1001'")
    with pytest.raises(RuntimeError, match=r"a query can use \{chat_started\}, .* but not \{order\}$"):
        cf.expect_rows(chat, "cse_tickets?$filter=cse_ordernumber eq {order} and " + WINDOW)
    with pytest.raises(RuntimeError, match=r"\{ticket.cse_ticketid\} needs an earlier check with save_as='ticket'"):
        cf.expect_no_rows(chat, "cse_notes?$filter=_cse_ticket_value eq {ticket.cse_ticketid}")

    # No ticket came, so the check that needs its id can't apply; too many tickets fail at_most.
    cf.expect_rows(chat, TICKETS, save_as="ticket")
    cf.expect_no_rows(chat, "cse_notes?$filter=_cse_ticket_value eq {ticket.cse_ticketid}")
    cf.expect_rows(chat, TICKETS, at_most=1)
    found = results()
    assert found[0] == ["expect_rows", "fail", "Expected at least 1 row in cse_tickets. Found 0 rows."]
    assert found[1][:2] == ["expect_no_rows", "n/a"]
    assert found[1][2].startswith("Expected {ticket.cse_ticketid} from the row an earlier check saved. Found none")
    assert found[2] == ["expect_rows", "fail", "Expected 1 row in cse_tickets. Found 2 rows."]


def test_expect_rows_reads_again_until_the_rows_come(monkeypatch, tmp_path):
    asked = fake_tables(monkeypatch, {"cse_tickets": [[], [], [TICKET], [], []]})
    chat = live_chat(monkeypatch, tmp_path, SETTINGS)
    waits = []
    monkeypatch.setattr(side_effects.time, "sleep", waits.append)
    cf.expect_rows(chat, TICKETS, wait_s=60)
    cf.expect_rows(chat, TICKETS, wait_s=10, critical=False)
    assert waits == [10, 10, 10]
    assert len(asked) == 5
    expected = [
        ["expect_rows", "pass", "Expected at least 1 row in cse_tickets. Found 1 row. (Read again for 20 s.)"],
        ["expect_rows", "fail", "Expected at least 1 row in cse_tickets. Found 0 rows. (Read again for 10 s.)"],
    ]
    assert results() == expected
    # The recording keeps each check's last read, so the replay says the same.
    recordings.save(recordings.path_of(tmp_path, run.test_name()), run.current())
    new_run(monkeypatch, "replay", tmp_path, SETTINGS)
    run.RUN["keep_going"] = True
    chat = cf.start("helper")
    cf.send(chat, "Order 1001 arrived damaged. Please open a ticket.")
    cf.expect_rows(chat, TICKETS, wait_s=60)
    cf.expect_rows(chat, TICKETS, wait_s=10, critical=False)
    assert results() == expected
    assert waits == [10, 10, 10]


def test_expect_balanced_spreads_the_values_evenly(monkeypatch, tmp_path):
    shuffled = []
    for letter in ["A", "B", "C", "D", "NA", "B", "A", "D", "C"]:
        shuffled.append({"cr123_answer": letter})
    bunched = [{"cr123_answer": "A"}, {"cr123_answer": "A"}, {"cr123_answer": "A"}, {"cr123_answer": "B"}]
    choices = [{"cr123_level": 1}, {"cr123_level": 2}, {"cr123_level": 1}]
    fake_tables(monkeypatch, {"cr123_answers": [shuffled, bunched], "cr123_levels": [choices]})
    chat = live_chat(monkeypatch, tmp_path, SETTINGS)
    answers = "cr123_answers?$filter=" + WINDOW
    cf.expect_balanced(chat, answers, "cr123_answer", ["A", "B", "C", "D"], max_run=2)
    cf.expect_balanced(chat, answers, "cr123_answer", ["A", "B", "C", "D"], max_run=2)
    cf.expect_balanced(chat, "cr123_levels?$filter=" + WINDOW, "cr123_level", [1, 2], max_run=1)
    rule = "Expected cr123_answer spread evenly over A, B, C, D, at most 2 the same in a row."
    levels = " Found 1 2 1."
    bunched_found = "Found A A A B: A 3 times (expected 1 to 1), C 0 times (expected 1 to 1), D 0 times (expected"
    assert results() == [
        ["expect_balanced", "pass", rule + " Found A B C D B A D C."],
        ["expect_balanced", "fail", rule + " " + bunched_found + " 1 to 1), 3 the same in a row."],
        [
            "expect_balanced",
            "pass",
            "Expected cr123_level spread evenly over 1, 2, at most 1 the same in a row." + levels,
        ],
    ]


def test_test_user_needs_an_agent_with_a_test_user(monkeypatch, tmp_path):
    fake_tables(monkeypatch, {})
    no_user = dict(AGENT)
    del no_user["user"]
    chat = live_chat(monkeypatch, tmp_path, {"schema": 1, "agents": {"helper": no_user}, "dataverse": {"url": "x"}})
    with pytest.raises(RuntimeError, match=r"^setup: \{test_user\} needs an agent with a test user"):
        cf.expect_rows(chat, "contoso_learners?$filter=contoso_email eq '{test_user}' and " + WINDOW)
