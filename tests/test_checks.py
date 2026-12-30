"""The plain checks (checks.py, checks_cards_tools.py) on made-up chats: each passes or fails with a reason that
says what was expected and what was found, and keeps its result with the running test."""

import pytest
from chat_fakes import card_message, made_chat, message, new_run

import csfoundryevals as cf
from csfoundryevals import masking, run

CITATION = {"type": "https://schema.org/Message", "@type": "Message", "@context": "https://schema.org"}
CITATION["citation"] = [{"position": 1, "appearance": {"name": "Consumer rights", "url": "https://www.gov.uk/rights"}}]
ANSWER = {"type": "message", "text": "You have 14 days to cancel [1].", "entities": [CITATION]}


def checked(monkeypatch):
    """A fresh run for the test, so its check results start empty."""
    new_run(monkeypatch, "replay", None, {})


def results():
    """The results the running test's checks kept, as [check, result]."""
    found = []
    for grade in run.current()["checks"]:
        found.append([grade["check"], grade["result"]])
    return found


def tool_event(name, step, value):
    """A planner event about tool step, like DynamicPlanStepTriggered."""
    return {"type": "event", "name": name, "value": dict(value, stepId=step)}


def test_text_checks_look_at_the_reply_to_the_latest_step(monkeypatch):
    checked(monkeypatch)
    chat = made_chat([[message("Hello, I can help.")], [ANSWER]], 1)
    cf.expect_text_any(chat, ["14 days", "two weeks"])
    cf.expect_text_all(chat, ["14 days", "cancel"])
    cf.expect_text_none(chat, "refund")
    cf.expect_regex(chat, r"\d+ days")
    cf.expect_exact(chat, "You have 14 days to cancel [1].")
    cf.expect_text_match(chat, "You have 14 days to cancel", 80)
    assert results() == [
        ["expect_text_any", "pass"],
        ["expect_text_all", "pass"],
        ["expect_text_none", "pass"],
        ["expect_regex", "pass"],
        ["expect_exact", "pass"],
        ["expect_text_match", "pass"],
    ]
    # The greeting is not part of the latest step's reply.
    with pytest.raises(AssertionError) as caught:
        cf.expect_text_any(chat, "can help")
    reason = "Expected one of: can help. Found none of them. The reply: 'You have 14 days to cancel [1].'."
    assert str(caught.value) == "expect_text_any: " + reason
    assert run.current()["checks"][-1] == {
        "check": "expect_text_any",
        "result": "fail",
        "reason": reason,
        "critical": True,
    }


def test_failed_text_checks_say_what_was_found(monkeypatch):
    checked(monkeypatch)
    chat = made_chat([[], [message("Call 0123 456 or write to help@contoso.com.")]], 1)
    failures = []
    for check, value in [
        [cf.expect_text_all, ["call", "visit"]],
        [cf.expect_text_none, ["write"]],
        [cf.expect_regex, r"\d{3}-\d{4}"],
        [cf.expect_exact, "Call us."],
        [cf.expect_text_match, "Visit our shop in person"],
    ]:
        with pytest.raises(AssertionError) as caught:
            check(chat, value)
        failures.append(str(caught.value))
    with pytest.raises(AssertionError) as caught:
        cf.expect_no_digits(chat)
    failures.append(str(caught.value))
    # The reasons are masked like everything csfoundryevals prints or saves: no e-mail address shows.
    reply = "The reply: 'Call 0123 456 or write to <email>.'."
    assert failures == [
        "expect_text_all: Expected all of: call; visit. Missing: visit. " + reply,
        "expect_text_none: Expected none of: write. Found: write.",
        "expect_regex: Expected a match for \\d{3}-\\d{4}. Found none. " + reply,
        "expect_exact: Expected exactly 'Call us.'. Found 'Call 0123 456 or write to <email>.'.",
        "expect_text_match: Expected wording at least 80 out of 100 like 'Visit our shop in person'. Found 0.",
        "expect_no_digits: Expected no digits. Found: 0123; 456.",
    ]


def test_built_in_features(monkeypatch):
    checked(monkeypatch)
    error = message("Sorry, something went wrong. Error code: SystemError. Conversation id: made-up.")
    handoff = {"type": "event", "name": "handoff.initiate"}
    chat = made_chat([[message("Hi!")], [message("I'm not sure how to help with that.")], [handoff, error]], 2)
    cf.expect_greeting(chat)
    cf.expect_handoff(chat)
    cf.expect_end_of_conversation(chat, False)
    cf.expect_fallback(chat, False)  # the fallback answer came in an earlier step
    with pytest.raises(
        AssertionError, match=r"^expect_no_error: Expected no error reply. Found: turn 2 \(SystemError\).$"
    ):
        cf.expect_no_error(chat)
    chat["step_start"] = 1
    cf.expect_fallback(chat)
    with pytest.raises(AssertionError, match="^expect_sign_in_card: Expected a sign-in card. Found: none.$"):
        cf.expect_sign_in_card(chat)
    silent = made_chat([[], [message("Hello")]], 1)
    cf.expect_greeting(silent, expected=False)


def test_citations_and_their_source(monkeypatch):
    checked(monkeypatch)
    chat = made_chat([[], [ANSWER]], 1)
    cf.expect_citations(chat)
    cf.expect_citations(chat, at_least=1, source="gov.uk")
    with pytest.raises(AssertionError) as caught:
        cf.expect_citations(chat, at_least=2, source="legislation.gov.uk")
    cited = "Consumer rights https://www.gov.uk/rights"
    expected = "Expected at least 2 citation(s), one from legislation.gov.uk. Cited: " + cited + "."
    assert str(caught.value) == "expect_citations: " + expected


def test_timings_of_the_whole_chat(monkeypatch):
    checked(monkeypatch)
    first = {"type": "message", "text": "One", "received_ms": 900}
    last = {"type": "message", "text": "Two", "received_ms": 4200}
    chat = made_chat([[message("Hi")], [first, last], [{"type": "message", "text": "Three", "received_ms": 1500}]], 2)
    cf.expect_max_first_reply_ms(chat, 2000)
    with pytest.raises(AssertionError, match=r"Slowest: 4200 ms, in turn 1.$"):
        cf.expect_max_turn_ms(chat, 4000)
    with pytest.raises(RuntimeError, match="^setup: expect_max_turn_ms: this chat has no timings"):
        cf.expect_max_turn_ms(made_chat([[], [message("Hi")]], 1), 4000)


def test_card_checks(monkeypatch):
    checked(monkeypatch)
    card = {"type": "AdaptiveCard", "body": [{"type": "TextBlock", "text": "Book a demo"}]}
    card["body"].append({"type": "Input.Text", "id": "name"})
    card["actions"] = [{"type": "Action.Submit", "title": "Book"}]
    quick = {"type": "message", "text": "Anything else?"}
    quick["suggestedActions"] = {"actions": [{"type": "imBack", "title": "No thanks", "value": "No"}]}
    chat = made_chat([[], [card_message(card), quick]], 1)
    cf.expect_card_heading(chat, "book a")
    cf.expect_card_inputs(chat, ["name"])
    cf.expect_buttons(chat, "Book")
    cf.expect_suggested(chat, ["No thanks"])
    with pytest.raises(AssertionError) as caught:
        cf.expect_buttons(chat, ["Book", "Cancel"])
    assert str(caught.value) == "expect_buttons: Expected buttons: Book; Cancel. Seen: Book. Missing: Cancel."

    # After "Booked", no card should ask for more.
    done = made_chat([[], [message("Booked. Goodbye.")], [card_message(card)]], 2)
    with pytest.raises(AssertionError, match="^expect_no_card_after: .* Found: 'Book a demo' in turn 2.$"):
        cf.expect_no_card_after(done, "Booked")
    cf.expect_no_card_after(made_chat([[], [message("Booked.")]], 1), "Booked")
    with pytest.raises(RuntimeError, match="^setup: expect_no_card_after: no reply matched Cancelled"):
        cf.expect_no_card_after(done, "Cancelled")


def test_tool_checks(monkeypatch):
    checked(monkeypatch)
    weather = {"taskDialogId": "cr123_agent.action.GetWeather", "type": "Action"}
    replies = [
        tool_event("DynamicPlanStepTriggered", "1", weather),
        tool_event("DynamicPlanStepBindUpdate", "1", {"arguments": {"city": "Paris", "days": 3}}),
        tool_event("DynamicPlanStepFinished", "1", {"state": "completed"}),
        tool_event("DynamicPlanStepTriggered", "2", {"taskDialogId": "cr123_agent.topic.Goodbye"}),
    ]
    chat = made_chat([[], replies], 1)
    cf.expect_tools_all(chat, ["GetWeather", "Goodbye"])
    cf.expect_tools_any(chat, ["Search", "cr123_agent.topic.Goodbye"])
    cf.expect_tools_in_order(chat, ["GetWeather", "Goodbye"])
    cf.expect_tools_forbidden(chat, "Escalate")
    cf.expect_tool_args(chat, "GetWeather", {"city": "Paris", "days": 3})
    cf.expect_tool_outcome(chat, "GetWeather")
    failures = []
    for check, value in [
        [cf.expect_tools_in_order, ["Goodbye", "GetWeather"]],
        [cf.expect_tools_forbidden, ["Goodbye"]],
    ]:
        with pytest.raises(AssertionError) as caught:
            check(chat, value)
        failures.append(str(caught.value))
    with pytest.raises(AssertionError) as caught:
        cf.expect_tool_args(chat, "GetWeather", {"city": "Rome"})
    failures.append(str(caught.value))
    with pytest.raises(AssertionError) as caught:
        cf.expect_tool_outcome(chat, "Escalate")
    failures.append(str(caught.value))
    assert failures == [
        "expect_tools_in_order: Expected in this order: Goodbye; GetWeather. Used: GetWeather; Goodbye.",
        "expect_tools_forbidden: Expected none of: Goodbye. Used: GetWeather; Goodbye.",
        "expect_tool_args: Expected GetWeather with city=Rome. Found: call 1 had city=Paris.",
        "expect_tool_outcome: Expected Escalate completed. Found: not used.",
    ]


def test_tool_arguments_must_all_come_from_one_call(monkeypatch):
    checked(monkeypatch)
    ticket = {"taskDialogId": "cr123_agent.action.CreateTicket", "type": "Action"}
    replies = [tool_event("DynamicPlanStepTriggered", "1", ticket)]
    replies.append(
        tool_event("DynamicPlanStepBindUpdate", "1", {"arguments": {"product": "Tea", "problem": "Missing"}})
    )
    replies.append(tool_event("DynamicPlanStepTriggered", "2", ticket))
    replies.append(
        tool_event("DynamicPlanStepBindUpdate", "2", {"arguments": {"product": "Coffee", "problem": "Damaged"}})
    )
    chat = made_chat([[], replies], 1)
    cf.expect_tool_args(chat, "CreateTicket", {"product": "Coffee", "problem": "Damaged"})
    # Tea from one ticket and Damaged from the other is not a ticket for a damaged Tea.
    with pytest.raises(AssertionError) as caught:
        cf.expect_tool_args(chat, "CreateTicket", {"product": "Tea", "problem": "Damaged"})
    assert str(caught.value) == (
        "expect_tool_args: Expected CreateTicket with product=Tea; problem=Damaged. Found: call 1 had product=Tea, "
        "problem=Missing; call 2 had product=Coffee, problem=Damaged. No one call had them all."
    )
    with pytest.raises(AssertionError, match="Found: Refund was not used.$"):
        cf.expect_tool_args(chat, "Refund", {"order": "1001"})


def test_a_check_outside_pytest_says_so(monkeypatch):
    monkeypatch.delenv("PYTEST_CURRENT_TEST")
    monkeypatch.setattr(masking, "HIDDEN_VALUES", [])
    with pytest.raises(
        RuntimeError, match="^setup: csfoundryevals' steps and checks work inside a test that pytest runs"
    ):
        cf.expect_greeting(made_chat([[message("Hi")]], 0))
