"""Card checks, on the agent's reply to the test's latest step (expect_no_card_after: the whole chat): the
headings, input boxes, buttons, any text and links of its cards (Adaptive, hero, thumbnail, receipt and media
cards), its quick replies, and no input card after the end. The tool checks are in checks_tools.py.
"""

import re

from csfoundryevals.checks import as_list, grade, listed, step_part
from csfoundryevals.similarity import shortened
from csfoundryevals.trace import build_trace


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
