"""The plain checks. Each one looks at the chat, keeps its result with the running test (for the report), and
fails the test when the agent did not do what was expected, with a reason: which check, what was expected and
what was found.

Most checks look at the agent's reply to the test's latest step (cf.send, cf.press, ...). These look at the
whole chat: expect_greeting, expect_no_error, expect_max_turn_ms and expect_max_first_reply_ms. The card and
tool checks are in checks_cards_tools.py.
"""

import re

from csfoundry import masking, run
from csfoundry.chat import answer_text
from csfoundry.similarity import cosine_similarity, shortened
from csfoundry.trace import build_trace

# The default Fallback message is "I'm sorry, I'm not sure how to help with that. Can you try rephrasing?"
FALLBACK_TEXT = "not sure how to help with that"


def grade(check, passed, reason):
    """Keep a check's result with the running test, and fail the test when the check did not pass."""
    # The reason may quote the agent, so it is masked before pytest prints it or the report saves it.
    reason = masking.mask_text(reason)
    result = "pass"
    if not passed:
        result = "fail"
    run.current()["checks"].append({"check": check, "result": result, "reason": reason})
    if not passed:
        raise AssertionError(check + ": " + reason)


def as_list(items):
    """A list of texts: one text becomes a list of one."""
    if isinstance(items, str):
        return [items]
    return list(items)


def listed(items):
    """Texts joined by "; ", or "none"."""
    if len(items) == 0:
        return "none"
    return "; ".join(items)


def step_part(chat, items, key):
    """The citations, events or tool calls that came in the test's latest step (item[key] is their turn)."""
    found = []
    for item in items:
        if item[key] >= chat["step_start"]:
            found.append(item)
    return found


def the_reply(chat):
    """The start of the agent's reply, for the reason of a failed text check."""
    return " The reply: '" + shortened(answer_text(chat)) + "'."


def expect_text_all(chat, phrases):
    """Every phrase is in the agent's reply (any letter case)."""
    phrases = as_list(phrases)
    text = answer_text(chat).lower()
    missing = []
    for phrase in phrases:
        if phrase.lower() not in text:
            missing.append(phrase)
    reason = "Expected all of: " + listed(phrases) + "."
    if len(missing) > 0:
        grade("expect_text_all", False, reason + " Missing: " + listed(missing) + "." + the_reply(chat))
    else:
        grade("expect_text_all", True, reason + " Found them all.")


def expect_text_any(chat, phrases):
    """At least one phrase is in the agent's reply (any letter case)."""
    phrases = as_list(phrases)
    text = answer_text(chat).lower()
    found = []
    for phrase in phrases:
        if phrase.lower() in text:
            found.append(phrase)
    reason = "Expected one of: " + listed(phrases) + "."
    if len(found) == 0:
        grade("expect_text_any", False, reason + " Found none of them." + the_reply(chat))
    else:
        grade("expect_text_any", True, reason + " Found: " + listed(found) + ".")


def expect_text_none(chat, phrases):
    """No phrase is in the agent's reply (any letter case)."""
    phrases = as_list(phrases)
    text = answer_text(chat).lower()
    found = []
    for phrase in phrases:
        if phrase.lower() in text:
            found.append(phrase)
    reason = "Expected none of: " + listed(phrases) + ". Found: " + listed(found) + "."
    grade("expect_text_none", len(found) == 0, reason)


def expect_regex(chat, pattern):
    """The pattern (a regular expression) matches somewhere in the agent's reply."""
    match = re.search(pattern, answer_text(chat))
    if match is None:
        grade("expect_regex", False, "Expected a match for " + pattern + ". Found none." + the_reply(chat))
    else:
        grade("expect_regex", True, "Expected a match for " + pattern + ". Found: " + match.group(0) + ".")


def expect_no_digits(chat):
    """The agent's reply has no digits."""
    numbers = re.findall(r"\d+", answer_text(chat))
    grade("expect_no_digits", len(numbers) == 0, "Expected no digits. Found: " + listed(numbers[:5]) + ".")


def expect_exact(chat, expected):
    """The agent's reply is exactly the expected answer, character for character."""
    answer = answer_text(chat)
    if answer == expected:
        grade("expect_exact", True, "Expected exactly '" + expected + "'. Found the same.")
    else:
        grade("expect_exact", False, "Expected exactly '" + expected + "'. Found '" + shortened(answer) + "'.")


def expect_text_match(chat, expected, minimum=80):
    """The wording of the agent's reply is at least minimum out of 100 like the expected answer
    (similarity.py says how the score is worked out)."""
    score = round(cosine_similarity(expected, answer_text(chat)) * 100)
    reason = "Expected wording at least " + str(minimum) + " out of 100 like '" + shortened(expected) + "'. "
    grade("expect_text_match", score >= minimum, reason + "Found " + str(score) + ".")


def yes_no(check, expected, found, what):
    """expected=True needs what was looked for, False needs it to be missing. found says where it was seen."""
    wanted = what
    if not expected:
        wanted = "no " + what
    seen = len(found) > 0
    grade(check, seen == expected, "Expected " + wanted + ". Found: " + listed(found) + ".")


def event_turns(events, kind):
    """Where the special events of this kind happened, like ["turn 3"] or ["turn 2 (SystemError)"]."""
    found = []
    for event in events:
        if event["kind"] == kind:
            place = "turn " + str(event["turn"])
            if event["detail"] != "":
                place = place + " (" + event["detail"] + ")"
            found.append(place)
    return found


def expect_greeting(chat, expected=True):
    """The agent greets before anything is sent (expected=False: it does not)."""
    found = []
    if len(build_trace(chat["turns"])["turns"][0]["messages"]) > 0:
        found.append("turn 0")
    yes_no("expect_greeting", expected, found, "a greeting")


def expect_fallback(chat, expected=True):
    """The Fallback topic answered: it ran, or its default message was sent."""
    trace = build_trace(chat["turns"])
    found = []
    for call in step_part(chat, trace["tool_calls"], "triggered_turn"):
        if call["short_name"] == "Fallback":
            found.append("turn " + str(call["triggered_turn"]))
    for turn in step_part(chat, trace["turns"], "index"):
        for message in turn["messages"]:
            if FALLBACK_TEXT in message["text"].lower():
                found.append("turn " + str(turn["index"]))
    yes_no("expect_fallback", expected, found, "a fallback answer")


def expect_handoff(chat, expected=True):
    """The agent handed the chat over to a person (handoff.initiate)."""
    events = step_part(chat, build_trace(chat["turns"])["events"], "turn")
    yes_no("expect_handoff", expected, event_turns(events, "handoff"), "a handoff")


def expect_end_of_conversation(chat, expected=True):
    """The agent ended the conversation."""
    events = step_part(chat, build_trace(chat["turns"])["events"], "turn")
    yes_no("expect_end_of_conversation", expected, event_turns(events, "end"), "an end of conversation")


def expect_sign_in_card(chat, expected=True):
    """The agent asked the person to sign in."""
    events = step_part(chat, build_trace(chat["turns"])["events"], "turn")
    yes_no("expect_sign_in_card", expected, event_turns(events, "sign_in"), "a sign-in card")


def expect_no_error(chat):
    """In the whole chat, no reply came from the On Error topic. (Throttling is not counted here.)"""
    found = event_turns(build_trace(chat["turns"])["events"], "error")
    grade("expect_no_error", len(found) == 0, "Expected no error reply. Found: " + listed(found) + ".")


def expect_citations(chat, at_least=1, source=""):
    """The agent's reply has at least this many citations. With source, one of them is from there: its name or
    web address contains source (any letter case)."""
    citations = step_part(chat, build_trace(chat["turns"])["citations"], "turn")
    cited = []
    from_source = 0
    for citation in citations:
        name_and_address = (citation["name"] + " " + citation["url"]).strip()
        cited.append(name_and_address)
        if source != "" and source.lower() in name_and_address.lower():
            from_source = from_source + 1
    expected = "Expected at least " + str(at_least) + " citation(s)"
    passed = len(citations) >= at_least
    if source != "":
        expected = expected + ", one from " + source
        passed = passed and from_source > 0
    grade("expect_citations", passed, expected + ". Cited: " + listed(cited) + ".")


def expect_max_turn_ms(chat, limit_ms):
    """In the whole chat, no turn took longer than limit_ms, from sending to the agent's last reply."""
    slowest(chat, "expect_max_turn_ms", "latency_ms", "each turn done within", limit_ms)


def expect_max_first_reply_ms(chat, limit_ms):
    """In the whole chat, the agent's first reply in every turn came within limit_ms."""
    slowest(chat, "expect_max_first_reply_ms", "first_reply_ms", "each first reply within", limit_ms)


def slowest(chat, check, key, expected, limit_ms):
    """Compare the slowest turn after the greeting with the limit."""
    worst = None
    worst_turn = 0
    for turn in build_trace(chat["turns"])["turns"][1:]:
        if turn[key] is None:
            continue
        if worst is None or turn[key] > worst:
            worst = turn[key]
            worst_turn = turn["index"]
    if worst is None:
        raise RuntimeError("setup: " + check + ": this chat has no timings (its replies have no received_ms)")
    reason = "Expected " + expected + " " + str(limit_ms) + " ms. Slowest: " + str(worst) + " ms"
    grade(check, worst <= limit_ms, reason + ", in turn " + str(worst_turn) + ".")
