"""The card steps: use what the agent shows, like a person in a chat window.

- press picks a choice on the latest card and presses its button;
- fill types into the latest card's input boxes and presses its button;
- execute presses a button without filling anything in (for Action.Execute buttons);
- click clicks a quick reply or a hero-card button;
- answer_cards answers card after card (a quiz, a survey) until the cards stop.
A card that is missing, or a choice or button that is not on it, is the agent's failure (AssertionError).
"""

import re

from csfoundry import cards
from csfoundry.chat import answer_text, begin_step, latest_replies, send_turn

# The answer typed into text boxes, and the most cards answer_cards answers in one go.
TEXT_ANSWER = "Test response."
MAX_CARDS = 30
HOW = ["first", "random", "scripted"]


def latest_card(chat):
    """The last Adaptive Card in the agent's latest reply."""
    card = cards.last_card(latest_replies(chat))
    if card is None:
        raise AssertionError("expected an Adaptive Card in the agent's latest reply, but there was none")
    return card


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


def press(chat, choice, button="", timeout_s=None):
    """Pick the choice with exactly this title on the latest card, and press the card's button. Gives back the
    agent's replies."""
    card = latest_card(chat)
    box, picked = cards.find_choice(card, choice)
    if box is None:
        raise AssertionError("press: '" + choice + "' is not a choice on the latest card")
    activity = cards.press_activity(button_on(card, button), {box["id"]: picked["value"]})
    begin_step(chat)
    return send_turn(chat, "pick '" + choice + "'", activity, timeout_s)


def fill(chat, answers, button="", timeout_s=None):
    """Type answers into the latest card's input boxes, by their ids, like {"name": "Test User"}, and press the
    card's button. Gives back the agent's replies."""
    card = latest_card(chat)
    ids = []
    for box in cards.inputs_of(card):
        ids.append(str(box.get("id")))
    for input_id in answers:
        if input_id not in ids:
            message = "fill: the latest card has no input box '" + input_id + "'"
            raise AssertionError(message + " (its boxes: " + ", ".join(ids) + ")")
    pressed = button_on(card, button)
    activity = cards.press_activity(pressed, answers)
    # The note says what was filled in and pressed, so the report and a judge of the whole chat can see it.
    filled = []
    for input_id in answers:
        filled.append(input_id + " '" + str(answers[input_id]) + "'")
    note = "fill in " + ", ".join(filled) + " and press '" + str(pressed.get("title")) + "'"
    begin_step(chat)
    return send_turn(chat, note, activity, timeout_s)


def execute(chat, button, timeout_s=None):
    """Press a button on the latest card without filling anything in. Gives back the agent's replies."""
    activity = cards.press_activity(button_on(latest_card(chat), button), {})
    begin_step(chat)
    return send_turn(chat, "press '" + button + "'", activity, timeout_s)


def click(chat, title, timeout_s=None):
    """Click a quick reply or a hero-card button in the agent's latest reply. Gives back the agent's replies."""
    button = cards.find_click(latest_replies(chat), title)
    if button is None:
        raise AssertionError("click: the agent's latest reply has no quick reply or button '" + title + "'")
    begin_step(chat)
    return send_turn(chat, "click '" + title + "'", cards.click_activity(button), timeout_s)


def answer_cards(
    chat, how="first", answers=None, stop_when_text="", button="", max_cards=MAX_CARDS, text_answer=TEXT_ANSWER
):
    """Answer each card that asks something, until a reply matches stop_when_text (a pattern) or the cards stop.
    how: "first" picks each list's first choice, "random" a random one (from the chat's seed, so a replay picks
    the same), "scripted" uses answers in order (a choice by its exact title, text as it is written)."""
    if how not in HOW:
        raise RuntimeError("setup: answer_cards: how must be one of " + ", ".join(HOW) + ", not '" + how + "'")
    scripted = []
    if answers is not None:
        scripted = list(answers)
    begin_step(chat)
    count = 0
    while True:
        if stop_when_text != "" and re.search(stop_when_text, answer_text(chat)) is not None:
            return
        card = cards.last_card(latest_replies(chat))
        boxes = []
        if card is not None:
            boxes = cards.inputs_of(card)
        if len(boxes) == 0:
            # No more questions. If the test said how the end looks, the end must have said it.
            if stop_when_text != "":
                raise AssertionError("answer_cards: the cards stopped, but no reply matched '" + stop_when_text + "'")
            return
        if count == max_cards:
            raise AssertionError("answer_cards: did not finish within " + str(max_cards) + " cards")

        values = {}
        note = "answer"
        for box in boxes:
            shown, value = answer_for(box, how, text_answer, chat["rng"], scripted)
            values[box["id"]] = value
            note = note + " '" + shown + "'"
        send_turn(chat, note, cards.press_activity(button_on(card, button), values), None)
        count = count + 1


def answer_for(box, how, text_answer, rng, scripted):
    """The answer for one input box: (what a person would see, the value to send)."""
    if how != "scripted":
        return cards.pick_answer(box, how, text_answer, rng)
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
