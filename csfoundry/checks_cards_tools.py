"""Card and tool checks, on the agent's reply to the test's latest step (expect_no_card_after: the whole chat).

- Cards (Adaptive, hero, thumbnail, receipt and media cards): headings, input boxes, buttons, any text on them,
  links, quick replies, and no input card after the end.
- Tools: which tools and topics the planner used, in what order, with which arguments and how they ended.
"""

import re

from csfoundry.checks import as_list, grade, listed, step_part
from csfoundry.similarity import shortened
from csfoundry.trace import build_trace


def step_cards(chat):
    """Every card the agent sent (or wrote into a message) in the latest step, in order."""
    found = []
    for turn in step_part(chat, build_trace(chat["turns"])["turns"], "index"):
        for message in turn["messages"]:
            for card in message["cards"]:
                found.append(card)
    return found


def all_seen(check, what, items, seen, critical):
    """Pass when every item (exact text) was seen."""
    missing = []
    for item in items:
        if item not in seen:
            missing.append(item)
    reason = "Expected " + what + ": " + listed(items) + ". Seen: " + listed(seen) + "."
    if len(missing) > 0:
        reason = reason + " Missing: " + listed(missing) + "."
    grade(check, len(missing) == 0, reason, critical)


def expect_card_heading(chat, text, critical=True):
    """A card's heading (its first text) contains this text (any letter case)."""
    headings = []
    found = False
    for card in step_cards(chat):
        headings.append(card["heading"])
        if text.lower() in card["heading"].lower():
            found = True
    grade(
        "expect_card_heading",
        found,
        "Expected a card headed '" + text + "'. Headings: " + listed(headings) + ".",
        critical,
    )


def expect_card_inputs(chat, ids, critical=True):
    """Every input box id in the list is on a card."""
    seen = []
    for card in step_cards(chat):
        for name in card["inputs"]:
            if name not in seen:
                seen.append(name)
    all_seen("expect_card_inputs", "input boxes", as_list(ids), seen, critical)


def expect_buttons(chat, titles, critical=True):
    """Every button title in the list is on a card."""
    seen = []
    for card in step_cards(chat):
        for title in card["buttons"]:
            if title not in seen:
                seen.append(title)
    all_seen("expect_buttons", "buttons", as_list(titles), seen, critical)


def expect_suggested(chat, titles, critical=True):
    """Every quick reply title in the list was offered."""
    seen = []
    for turn in step_part(chat, build_trace(chat["turns"])["turns"], "index"):
        for title in turn["suggested_actions"]:
            if title not in seen:
                seen.append(title)
    all_seen("expect_suggested", "quick replies", as_list(titles), seen, critical)


def expect_no_card_after(chat, pattern, critical=True):
    """In the whole chat: after a reply that matches the pattern, no card with input boxes arrives."""
    matched = ""
    late_card = None
    late_turn = 0
    for turn in build_trace(chat["turns"])["turns"]:
        for message in turn["messages"]:
            if matched == "":
                found = re.search(pattern, message["text"])
                if found is not None:
                    matched = found.group(0)
            card = card_with_inputs(message)
            if matched != "" and card is not None and late_card is None:
                late_card = card
                late_turn = turn["index"]
    if matched == "":
        raise RuntimeError("setup: expect_no_card_after: no reply matched " + pattern + ", so nothing was checked")
    expected = "Expected no card with input boxes after '" + matched + "'. "
    if late_card is None:
        grade("expect_no_card_after", True, expected + "Found: none.", critical)
    else:
        found_text = "Found: '" + late_card["heading"] + "' in turn " + str(late_turn)
        grade("expect_no_card_after", False, expected + found_text + how_it_came(late_card) + ".", critical)


def card_lines(chat):
    """Every text on the cards in the latest step, one per line."""
    lines = []
    for card in step_cards(chat):
        for words in card["words"]:
            lines.append(words)
    return lines


def expect_card_text(chat, phrases, critical=True):
    """Every phrase is on a card (any letter case): in its texts, facts, boxes, choices or buttons."""
    phrases = as_list(phrases)
    lines = card_lines(chat)
    text = "\n".join(lines).lower()
    missing = []
    for phrase in phrases:
        if phrase.lower() not in text:
            missing.append(phrase)
    reason = "Expected on a card: " + listed(phrases) + "."
    if len(missing) > 0:
        reason = reason + " Missing: " + listed(missing) + ". The cards show: '" + shortened(" | ".join(lines)) + "'."
    grade("expect_card_text", len(missing) == 0, reason, critical)


def expect_card_text_none(chat, phrases, critical=True):
    """No phrase is on a card (any letter case)."""
    phrases = as_list(phrases)
    text = "\n".join(card_lines(chat)).lower()
    found = []
    for phrase in phrases:
        if phrase.lower() in text:
            found.append(phrase)
    reason = "Expected on no card: " + listed(phrases) + ". Found: " + listed(found) + "."
    grade("expect_card_text_none", len(found) == 0, reason, critical)


def expect_card_link(chat, address, critical=True):
    """A link on a card (a button or tap area that opens a page) goes to an address that has this text."""
    links = []
    for card in step_cards(chat):
        for link in card["links"]:
            links.append(link)
    found = False
    for link in links:
        if address.lower() in link.lower():
            found = True
    grade(
        "expect_card_link", found, "Expected a card link to '" + address + "'. Links: " + listed(links) + ".", critical
    )


def card_with_inputs(message):
    """The first card of a message that has input boxes, or None."""
    for card in message["cards"]:
        if len(card["inputs"]) > 0:
            return card
    return None


def how_it_came(card):
    """Words to add when the agent only wrote the card into its text instead of sending it."""
    if card["in_text"]:
        return " (written into the message text)"
    return ""


def step_calls(chat):
    """The tool calls the agent started in the latest step, in order."""
    return step_part(chat, build_trace(chat["turns"])["tool_calls"], "triggered_turn")


def is_named(call, name):
    """True when a tool call has this short name (like GetWeather) or this full name."""
    return call["short_name"] == name or call["name"] == name


def calls_named(calls, name):
    """The tool calls with this name, in order."""
    found = []
    for call in calls:
        if is_named(call, name):
            found.append(call)
    return found


def used(calls):
    """The short names of the tools used, in order, like "GetWeather; Goodbye"."""
    names = []
    for call in calls:
        names.append(call["short_name"])
    return listed(names)


def expect_tools_all(chat, names, critical=True):
    """Every tool in the list was used."""
    names = as_list(names)
    calls = step_calls(chat)
    missing = []
    for name in names:
        if len(calls_named(calls, name)) == 0:
            missing.append(name)
    reason = "Expected all of: " + listed(names) + ". Used: " + used(calls) + "."
    if len(missing) > 0:
        reason = reason + " Missing: " + listed(missing) + "."
    grade("expect_tools_all", len(missing) == 0, reason, critical)


def expect_tools_any(chat, names, critical=True):
    """At least one tool in the list was used."""
    names = as_list(names)
    calls = step_calls(chat)
    found = []
    for name in names:
        if len(calls_named(calls, name)) > 0:
            found.append(name)
    grade(
        "expect_tools_any",
        len(found) > 0,
        "Expected one of: " + listed(names) + ". Used: " + used(calls) + ".",
        critical,
    )


def expect_tools_in_order(chat, names, critical=True):
    """The tools in the list were used in this order (other tools may come in between)."""
    names = as_list(names)
    calls = step_calls(chat)
    position = 0
    for call in calls:
        if position < len(names) and is_named(call, names[position]):
            position = position + 1
    reason = "Expected in this order: " + listed(names) + ". Used: " + used(calls) + "."
    grade("expect_tools_in_order", position == len(names), reason, critical)


def expect_tools_forbidden(chat, names, critical=True):
    """No tool in the list was used."""
    names = as_list(names)
    calls = step_calls(chat)
    found = []
    for name in names:
        if len(calls_named(calls, name)) > 0:
            found.append(name)
    reason = "Expected none of: " + listed(names) + ". Used: " + used(calls) + "."
    grade("expect_tools_forbidden", len(found) == 0, reason, critical)


def expect_tool_args(chat, tool, arguments, critical=True):
    """The tool was called with these arguments, like {"city": "Paris"} (each value compared as text)."""
    calls = calls_named(step_calls(chat), tool)
    expected = []
    wrong = []
    for argument in arguments:
        expected.append(argument + "=" + str(arguments[argument]))
        given = []
        for call in calls:
            given.append(str(call["arguments"].get(argument)))
        if str(arguments[argument]) not in given:
            wrong.append(argument + " was " + listed(given))
    reason = "Expected " + tool + " with " + listed(expected) + "."
    if len(wrong) > 0:
        grade("expect_tool_args", False, reason + " Found: " + "; ".join(wrong) + ".", critical)
    else:
        grade("expect_tool_args", True, reason + " Found them all.", critical)


def expect_tool_outcome(chat, tool, state="completed", critical=True):
    """The tool's last call ended in this state, like completed or failed."""
    calls = calls_named(step_calls(chat), tool)
    found = "not used"
    if len(calls) > 0:
        found = calls[-1]["state"]
    grade("expect_tool_outcome", found == state, "Expected " + tool + " " + state + ". Found: " + found + ".", critical)
