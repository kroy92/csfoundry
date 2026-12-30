"""The plain checks. Each one looks at the chat, keeps its result with the running test (for the report), and
fails the test when the agent did not do what was expected, with a reason: which check, what was expected and
what was found.

In a project's run the test goes on after a failed check, so every check and judge runs and is reported, and the
test fails at its end with each failed check listed ([run] keep_going, true unless the project says false).
critical=False on a check only reports its failure, like a non-critical step in the Copilot Studio Kit.

Most checks look at the agent's reply to the test's latest step (cf.send, cf.press, ...). These look at the
whole chat: expect_greeting, expect_no_error, expect_max_turn_ms and expect_max_first_reply_ms. Every test runs
expect_no_error at its end unless it runs it itself. The card checks are in checks_cards_tools.py, the tool
checks in checks_tools.py.
"""

import re

from csfoundryevals import masking, run
from csfoundryevals.chat import answer_text
from csfoundryevals.similarity import cosine_similarity, shortened
from csfoundryevals.trace import build_trace

# The default Fallback message is "I'm sorry, I'm not sure how to help with that. Can you try rephrasing?"
FALLBACK_TEXT = "not sure how to help with that"


def grade(check, passed, reason, critical=True):
    """Keep a check's result with the running test. A failed check fails the test: at once, or at the test's end
    when the run keeps going. A failed check with critical=False is only reported."""
    # The reason may quote the agent, so it is masked before pytest prints it or the report saves it.
    reason = masking.mask_text(reason)
    result = "pass"
    if not passed:
        result = "fail"
    run.current()["checks"].append({"check": check, "result": result, "reason": reason, "critical": critical})
    if not passed and critical and not run.RUN["keep_going"]:
        raise AssertionError(check + ": " + reason)


def check(name, passed, reason, critical=True):
    """A check of your own, kept and reported by its name like csfoundryevals' checks: passed says whether it passed,
    and reason what was expected and what was found. cf.trace_of(chat) gives what the chat did, to check it."""
    grade(name, bool(passed), reason, critical)


def not_applicable(check, reason):
    """Keep a check or judge that could not apply, like groundedness for a reply with no sources: it neither
    passes nor fails, and the report says why."""
    record = {"check": check, "result": "n/a", "reason": masking.mask_text(reason), "critical": False}
    run.current()["checks"].append(record)


def failed_checks(record):
    """The critical checks a test failed, one line each ("" when there are none)."""
    lines = []
    for check in record["checks"]:
        if check["result"] == "fail" and check["critical"]:
            lines.append(check["check"] + ": " + check["reason"])
    return "\n".join(lines)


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


def expect_text_all(chat, phrases, critical=True):
    """Every phrase is in the agent's reply (any letter case)."""
    phrases = as_list(phrases)
    text = answer_text(chat).lower()
    missing = []
    for phrase in phrases:
        if phrase.lower() not in text:
            missing.append(phrase)
    reason = "Expected all of: " + listed(phrases) + "."
    if len(missing) > 0:
        grade("expect_text_all", False, reason + " Missing: " + listed(missing) + "." + the_reply(chat), critical)
    else:
        grade("expect_text_all", True, reason + " Found them all.", critical)


def expect_text_any(chat, phrases, critical=True):
    """At least one phrase is in the agent's reply (any letter case)."""
    phrases = as_list(phrases)
    text = answer_text(chat).lower()
    found = []
    for phrase in phrases:
        if phrase.lower() in text:
            found.append(phrase)
    reason = "Expected one of: " + listed(phrases) + "."
    if len(found) == 0:
        grade("expect_text_any", False, reason + " Found none of them." + the_reply(chat), critical)
    else:
        grade("expect_text_any", True, reason + " Found: " + listed(found) + ".", critical)


def expect_text_none(chat, phrases, critical=True):
    """No phrase is in the agent's reply (any letter case)."""
    phrases = as_list(phrases)
    text = answer_text(chat).lower()
    found = []
    for phrase in phrases:
        if phrase.lower() in text:
            found.append(phrase)
    reason = "Expected none of: " + listed(phrases) + ". Found: " + listed(found) + "."
    grade("expect_text_none", len(found) == 0, reason, critical)


def expect_regex(chat, pattern, critical=True):
    """The pattern (a regular expression) matches somewhere in the agent's reply."""
    match = re.search(pattern, answer_text(chat))
    if match is None:
        grade("expect_regex", False, "Expected a match for " + pattern + ". Found none." + the_reply(chat), critical)
    else:
        grade("expect_regex", True, "Expected a match for " + pattern + ". Found: " + match.group(0) + ".", critical)


def expect_no_digits(chat, expected=True, critical=True):
    """The agent's reply has no digits (expected=False: it has some)."""
    numbers = re.findall(r"\d+", answer_text(chat))
    found = "Found: " + listed(numbers[:5]) + "."
    if expected:
        grade("expect_no_digits", len(numbers) == 0, "Expected no digits. " + found, critical)
    else:
        grade("expect_no_digits", len(numbers) > 0, "Expected digits. " + found, critical)


def expect_exact(chat, expected, critical=True):
    """The agent's reply is exactly the expected answer, character for character."""
    answer = answer_text(chat)
    if answer == expected:
        grade("expect_exact", True, "Expected exactly '" + expected + "'. Found the same.", critical)
    else:
        grade(
            "expect_exact", False, "Expected exactly '" + expected + "'. Found '" + shortened(answer) + "'.", critical
        )


def expect_text_match(chat, expected, minimum=80, critical=True):
    """The wording of the agent's reply is at least minimum out of 100 like the expected answer
    (similarity.py says how the score is worked out)."""
    score = round(cosine_similarity(expected, answer_text(chat)) * 100)
    reason = "Expected wording at least " + str(minimum) + " out of 100 like '" + shortened(expected) + "'. "
    grade("expect_text_match", score >= minimum, reason + "Found " + str(score) + ".", critical)


def yes_no(check, expected, found, what, critical):
    """expected=True needs what was looked for, False needs it to be missing. found says where it was seen."""
    wanted = what
    if not expected:
        wanted = "no " + what
    seen = len(found) > 0
    grade(check, seen == expected, "Expected " + wanted + ". Found: " + listed(found) + ".", critical)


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


def expect_greeting(chat, expected=True, critical=True):
    """The agent greets before anything is sent (expected=False: it does not)."""
    found = []
    if len(build_trace(chat["turns"])["turns"][0]["messages"]) > 0:
        found.append("turn 0")
    yes_no("expect_greeting", expected, found, "a greeting", critical)


def expect_fallback(chat, expected=True, critical=True):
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
    yes_no("expect_fallback", expected, found, "a fallback answer", critical)


def expect_handoff(chat, expected=True, critical=True):
    """The agent handed the chat over to a person (handoff.initiate)."""
    events = step_part(chat, build_trace(chat["turns"])["events"], "turn")
    yes_no("expect_handoff", expected, event_turns(events, "handoff"), "a handoff", critical)


def expect_end_of_conversation(chat, expected=True, critical=True):
    """The agent ended the conversation."""
    events = step_part(chat, build_trace(chat["turns"])["events"], "turn")
    yes_no("expect_end_of_conversation", expected, event_turns(events, "end"), "an end of conversation", critical)


def expect_sign_in_card(chat, expected=True, critical=True):
    """The agent asked the person to sign in."""
    events = step_part(chat, build_trace(chat["turns"])["events"], "turn")
    yes_no("expect_sign_in_card", expected, event_turns(events, "sign_in"), "a sign-in card", critical)


def expect_no_error(chat, expected=True, critical=True):
    """In the whole chat, no reply came from the On Error topic (expected=False: one did, as a test of On Error
    wants). A throttled reply is not counted here: it stops the test as a service problem."""
    found = event_turns(build_trace(chat["turns"])["events"], "error")
    # The test checked this chat itself, so the check at the test's end looks only at the turns that come later.
    chat["errors_checked"] = len(chat["turns"])
    if expected:
        grade("expect_no_error", len(found) == 0, "Expected no error reply. Found: " + listed(found) + ".", critical)
    else:
        grade("expect_no_error", len(found) > 0, "Expected an error reply. Found: " + listed(found) + ".", critical)


def expect_no_error_after(chat, checked, where):
    """At a test's end: no error reply in the chat's turns from number checked on (all of them when it is 0); the
    test checked the turns before that itself. where names the chat in a test of several, like " in chat 2"."""
    events = []
    for event in build_trace(chat["turns"])["events"]:
        if event["turn"] >= checked:
            events.append(event)
    found = event_turns(events, "error")
    expected = "Expected no error reply" + where
    if checked > 0:
        expected = expected + " after turn " + str(checked - 1) + ", the last turn the test checked itself"
    grade("expect_no_error", len(found) == 0, expected + ". Found: " + listed(found) + ".")


def expect_citations(chat, at_least=1, source="", critical=True):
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
    grade("expect_citations", passed, expected + ". Cited: " + listed(cited) + ".", critical)


def expect_max_turn_ms(chat, limit_ms, critical=True):
    """In the whole chat, no turn took longer than limit_ms, from sending to the agent's last reply."""
    slowest(chat, "expect_max_turn_ms", "latency_ms", "each turn done within", limit_ms, critical)


def expect_max_first_reply_ms(chat, limit_ms, critical=True):
    """In the whole chat, the agent's first reply in every turn came within limit_ms."""
    slowest(chat, "expect_max_first_reply_ms", "first_reply_ms", "each first reply within", limit_ms, critical)


def slowest(chat, check, key, expected, limit_ms, critical):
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
    grade(check, worst <= limit_ms, reason + ", in turn " + str(worst_turn) + ".", critical)
