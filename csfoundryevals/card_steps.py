"""The card steps: use what the agent shows, like a person in a chat window (card_presses.py says what is sent).

- press picks a choice on a card and presses its button;
- fill types into a card's input boxes and presses its button;
- execute presses a card's button without filling anything in;
- click clicks a quick reply, or a button on a hero, thumbnail, receipt or media card;
- answer_cards answers card after card (a quiz, a survey) until the cards stop. It fails when there was no card
  to answer, unless its stop_when_text already matches.
A reply can show several cards: a step uses the last card that has what it names (the choice, the boxes or the
button), and card= picks one by a text in its heading. A button that only works in the chat window (it shows a
card, shows or hides parts of one, or opens a link) sends nothing, so its step gives back no replies.
A card, choice, box or button that is missing is the agent's failure (AssertionError).
"""

import re

from csfoundryevals import card_presses, cards
from csfoundryevals.chat import answer_text, begin_step, latest_replies, send_turn

# The answer typed into text boxes, and the most cards answer_cards answers in one go.
TEXT_ANSWER = "Test response."
MAX_CARDS = 30
HOW = ["first", "random", "scripted"]


def reply_cards(chat, card):
    """The Adaptive Cards in the agent's latest reply, in order. With card="..." only those whose heading has
    that text (any letter case)."""
    found = []
    headings = []
    for each in cards.adaptive_cards(latest_replies(chat)):
        headings.append("'" + cards.card_heading(each) + "'")
        if card.lower() in cards.card_heading(each).lower():
            found.append(each)
    if len(headings) == 0:
        raise AssertionError("expected an Adaptive Card in the agent's latest reply, but there was none")
    if len(found) == 0:
        message = "expected a card headed '" + card + "' in the agent's latest reply"
        raise AssertionError(message + " (its cards: " + ", ".join(headings) + ")")
    return found


def button_on(card, title):
    """The card's button with this title ("" for its only button). The error lists the card's buttons."""
    button = cards.find_button(card, title)
    if button is None:
        titles = []
        for each in cards.buttons_of(card):
            titles.append(str(each.get("title")))
        message = "the card has no button '" + title + "'"
        if title == "":
            message = "the card has more than one button, so say which one with button="
        raise AssertionError(message + " (the card's buttons: " + ", ".join(titles) + ")")
    return button


def press_button(chat, card, title, answers, note, timeout_s):
    """Press the card's button with this title after typing in the answers, as a chat window would. A button
    that only works in the chat window sends nothing, and gives back no replies."""
    activity = card_presses.press_activity(card, button_on(card, title), answers)
    begin_step(chat, local_button=activity is None)
    if activity is None:
        return []
    return send_turn(chat, note, activity, timeout_s)


def press(chat, choice, button="", card="", timeout_s=None):
    """Pick the choice with exactly this title on a card, and press the card's button. Gives back the agent's
    replies."""
    chosen = None
    answers = {}
    for each in reply_cards(chat, card):
        box, picked = cards.find_choice(each, choice)
        if box is not None:
            chosen = each
            answers = {box["id"]: picked["value"]}
    if chosen is None:
        raise AssertionError("press: '" + choice + "' is not a choice on the latest card")
    return press_button(chat, chosen, button, answers, "pick '" + choice + "'", timeout_s)


def box_ids(card):
    """The ids of a card's input boxes."""
    ids = []
    for box in cards.inputs_of(card):
        ids.append(str(box.get("id")))
    return ids


def missing_box(card, answers):
    """The first box id in answers that the card doesn't have, or "" when it has them all."""
    ids = box_ids(card)
    for box_id in answers:
        if box_id not in ids:
            return box_id
    return ""


def fill(chat, answers, button="", card="", timeout_s=None):
    """Type answers into a card's input boxes, by their ids, like {"name": "Test User"}, and press the card's
    button. Boxes not in answers send what they show. Gives back the agent's replies."""
    chosen = None
    for each in reply_cards(chat, card):
        if missing_box(each, answers) == "":
            chosen = each
    if chosen is None:
        last = reply_cards(chat, card)[-1]
        message = "fill: the latest card has no input box '" + missing_box(last, answers) + "'"
        raise AssertionError(message + " (its boxes: " + ", ".join(box_ids(last)) + ")")
    # The note says what was filled in and pressed, so the report and a judge of the whole chat can see it.
    filled = []
    for box_id in answers:
        filled.append(box_id + " '" + str(answers[box_id]) + "'")
    pressed = button_on(chosen, button)
    note = "fill in " + ", ".join(filled) + " and press '" + str(pressed.get("title")) + "'"
    return press_button(chat, chosen, button, answers, note, timeout_s)


def execute(chat, button, card="", timeout_s=None):
    """Press a card's button without filling anything in: its boxes send what they show. Gives back the agent's
    replies."""
    chosen = None
    for each in reply_cards(chat, card):
        if cards.find_button(each, button) is not None:
            chosen = each
    if chosen is None:
        chosen = reply_cards(chat, card)[-1]  # button_on then says which buttons it has
    return press_button(chat, chosen, button, {}, "press '" + button + "'", timeout_s)


def click(chat, title, timeout_s=None):
    """Click a quick reply, or a button on a hero, thumbnail, receipt or media card, in the agent's latest reply.
    Gives back the agent's replies (none for a button that only opens something in the chat window)."""
    button = cards.find_click(latest_replies(chat), title)
    if button is None:
        raise AssertionError("click: the agent's latest reply has no quick reply or button '" + title + "'")
    activity = card_presses.click_activity(button)
    begin_step(chat, local_button=activity is None)
    if activity is None:
        return []
    return send_turn(chat, "click '" + title + "'", activity, timeout_s)


def latest_reply_text(chat):
    """Read just the latest reply while keeping the whole step for later checks."""
    latest = dict(chat)
    latest["step_start"] = len(chat["turns"]) - 1
    return answer_text(latest)


def answer_cards(
    chat,
    how="first",
    answers=None,
    stop_when_text="",
    button="",
    max_cards=MAX_CARDS,
    text_answer=TEXT_ANSWER,
    inputs=None,
):
    """Answer each card that asks something, until a reply matches stop_when_text (a pattern) or the cards stop.
    how: "first" picks each list's first choice, "random" a random one (from the chat's seed, so a replay picks
    the same), "scripted" uses answers in order (a choice by its exact title, text as it is written). inputs
    answers the boxes it names, by id, on every card, like {"comment": "Fine."}; how answers the rest."""
    if inputs is None:
        inputs = {}
    if how not in HOW:
        raise RuntimeError("setup: answer_cards: how must be one of " + ", ".join(HOW) + ", not '" + how + "'")
    scripted = []
    if answers is not None:
        scripted = list(answers)
    begin_step(chat)
    count = 0
    while True:
        if stop_when_text != "" and re.search(stop_when_text, latest_reply_text(chat)) is not None:
            return
        found = cards.adaptive_cards(latest_replies(chat))
        if len(found) == 0 or len(cards.inputs_of(found[-1])) == 0:
            # No more questions. If the test said how the end looks, the end must have said it.
            if stop_when_text != "":
                raise AssertionError("answer_cards: the cards stopped, but no reply matched '" + stop_when_text + "'")
            # A test that answers cards expects at least one: a card that never came is the agent's failure.
            if count == 0:
                raise AssertionError("answer_cards: the agent's latest reply has no card that asks something")
            return
        if count == max_cards:
            raise AssertionError("answer_cards: did not finish within " + str(max_cards) + " cards")
        answer_card(chat, found[-1], how, scripted, button, text_answer, inputs)
        count = count + 1


def answer_card(chat, card, how, scripted, button, text_answer, inputs):
    """Answer every box on one card, and press its button."""
    values = {}
    note = "answer"
    for box in cards.inputs_of(card):
        if box["id"] in inputs:
            shown = str(inputs[box["id"]])
            value = inputs[box["id"]]
        else:
            shown, value = answer_for(box, how, text_answer, chat["rng"], scripted)
        values[box["id"]] = value
        note = note + " '" + shown + "'"
    pressed = button_on(card, button)
    activity = card_presses.press_activity(card, pressed, values)
    if activity is None:
        raise RuntimeError("setup: answer_cards: the button '" + str(pressed.get("title")) + "' sends nothing")
    send_turn(chat, note, activity, None)


def answer_for(box, how, text_answer, rng, scripted):
    """The answer for one input box: (what a person would see, the value to send)."""
    if how != "scripted":
        return card_presses.pick_answer(box, how, text_answer, rng)
    # Scripted answers are used up in order: a choice is picked by its exact title, text is typed as written.
    if len(scripted) == 0:
        raise AssertionError("answer_cards: the answers ran out before the cards did")
    answer = scripted.pop(0)
    if box["type"] != "Input.ChoiceSet":
        return answer, answer
    for choice in box.get("choices") or []:
        if choice.get("title") == answer:
            return answer, choice["value"]
    raise AssertionError("answer_cards: '" + answer + "' is not a choice on the card")
