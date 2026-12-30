"""What a chat window sends when a person uses a card, as Bot Framework Web Chat and Teams do:
- a Submit or Execute button sends its own data and the value of each box on its card: what the box shows if the
  person left it alone (its own value, or a toggle's "off" value), else what they typed or picked. A box rule the
  value breaks (required, a pattern, a length, a smallest or biggest value, a choice the box doesn't have) stops
  the press, as the chat window would;
- a button whose data is plain text sends that text as a message, and none of the boxes; a button with
  associatedInputs "none" sends its data, and none of the boxes;
- a button with Teams data (data.msteams) sends what Teams sends: imBack a message, messageBack a message with
  a value;
- a button that only works in the chat window (it shows a card, shows or hides parts of one, or opens a link)
  sends nothing;
- a quick reply or a rich card's button sends its text or value; one that opens a link, a picture, a sound, a
  video or a file, or starts a call, sends nothing.
An answer a press can't send is a mistake in the test (RuntimeError, "setup: ...").
"""

import re
from datetime import date

from csfoundryevals import cards

LOCAL_BUTTONS = ["Action.ShowCard", "Action.ToggleVisibility", "Action.OpenUrl"]
LOCAL_CARD_ACTIONS = ["openUrl", "showImage", "playAudio", "playVideo", "downloadFile", "call"]


def press_activity(card, button, answers):
    """The activity a chat window sends when this button on this card is pressed after the person typed in the
    answers (by box id), or None when the button sends nothing to the agent."""
    kind = button.get("type")
    if kind in LOCAL_BUTTONS:
        return None
    if kind != "Action.Submit" and kind != "Action.Execute":
        raise RuntimeError(
            "setup: csfoundryevals can't press the button '" + str(button.get("title")) + "' (" + str(kind) + ")"
        )
    data = button.get("data")
    if kind == "Action.Submit" and isinstance(data, str):
        no_answers(button, answers, "sends its own text")
        return {"type": "message", "text": data}
    values = {}
    if button.get("associatedInputs") == "none":
        no_answers(button, answers, "sends none of the card's boxes")
    else:
        values = box_values(card, button, answers)
    if kind == "Action.Execute":
        return execute_activity(button, values)
    if isinstance(data, dict) and isinstance(data.get("msteams"), dict):
        return teams_activity(data["msteams"], values)
    return {"type": "message", "value": submit_value(data, values)}


def no_answers(button, answers, what):
    """Stop when the test typed answers for a button that sends none of the card's boxes."""
    if len(answers) > 0:
        message = "setup: the button '" + str(button.get("title")) + "' " + what
        raise RuntimeError(message + ", so the answers typed in would not reach the agent")


def boxes_sent(card, button):
    """The input boxes a button sends. A button on the card itself sends the card's own boxes; a button on a card
    that another button shows (Action.ShowCard) sends that card's boxes too."""
    boxes = []
    on_card = False
    for part in cards.parts_of(card, [], shown_cards=False):
        if str(part["type"]).startswith("Input."):
            boxes.append(part)
        if str(part["type"]).startswith("Action.") and part.get("title") == button.get("title"):
            on_card = True
    if on_card:
        return boxes
    return cards.inputs_of(card)


def box_values(card, button, answers):
    """The value of each box the button sends: what the box shows if the person left it alone, else their answer.
    A box rule that a value breaks stops the press."""
    values = {}
    boxes = boxes_sent(card, button)
    for box in boxes:
        if shown_value(box) != "":
            values[box["id"]] = shown_value(box)
    for box_id in answers:
        values[box_id] = answers[box_id]
    for box in boxes:
        problem = broken_rule(box, values.get(box["id"], ""))
        if problem != "":
            raise RuntimeError("setup: the card can't be sent: " + problem)
    return values


def shown_value(box):
    """What a box sends if the person leaves it alone: its own value, or for a toggle its "off" value."""
    if box.get("value") is not None and str(box["value"]) != "":
        return str(box["value"])
    if box["type"] == "Input.Toggle":
        return str(box.get("valueOff", "false"))
    return ""


def broken_rule(box, value):
    """Why a chat window won't send this value for this box, or "" when it will: a required box left empty, a
    text too long or not matching the box's pattern, a number, date or time outside its range, or a choice the
    box doesn't have. The card's own error message comes along when it has one."""
    text = str(value)
    problem = ""
    if text == "" and box.get("isRequired"):
        problem = "is required, but has no value"
    elif text == "":
        return ""
    elif box["type"] == "Input.Text":
        problem = text_problem(box, text)
    elif box["type"] == "Input.Number" or box["type"] == "Input.Rating":
        problem = number_problem(box, text)
    elif box["type"] == "Input.Date" or box["type"] == "Input.Time":
        problem = range_problem(box, text)
    elif box["type"] == "Input.ChoiceSet":
        problem = choice_problem(box, text)
    if problem == "":
        return ""
    problem = "the box '" + str(box.get("id")) + "' " + problem
    if box.get("errorMessage"):
        problem = problem + " (the card says: " + str(box["errorMessage"]) + ")"
    return problem


def text_problem(box, text):
    """A text box's rules: its longest length, and its pattern (found anywhere in the text, as the chat window
    checks it)."""
    if box.get("maxLength") and len(text) > box["maxLength"]:
        return "takes at most " + str(box["maxLength"]) + " characters, but got " + str(len(text))
    if box.get("regex") and re.search(box["regex"], text) is None:
        return "needs text that matches " + box["regex"] + ", but got '" + text + "'"
    return ""


def number_problem(box, text):
    """A number or rating box's rules: a number, from its smallest to its biggest value."""
    try:
        number = float(text)
    except ValueError:
        return "needs a number, but got '" + text + "'"
    if box.get("min") is not None and number < float(box["min"]):
        return "needs at least " + str(box["min"]) + ", but got " + text
    if box.get("max") is not None and number > float(box["max"]):
        return "needs at most " + str(box["max"]) + ", but got " + text
    return ""


def range_problem(box, text):
    """A date or time box's rules: from its earliest to its latest. Dates (2026-12-31) and times (13:30) are
    written so that their order as text is their order in time."""
    if box.get("min") and text < str(box["min"]):
        return "needs " + str(box["min"]) + " or later, but got " + text
    if box.get("max") and text > str(box["max"]):
        return "needs " + str(box["max"]) + " or earlier, but got " + text
    return ""


def choice_problem(box, text):
    """A choice box takes only its choices' values (a multi-select box takes several, joined by commas). A box
    whose choices come from the agent while the person types (choices.data) takes any value."""
    if "choices.data" in box:
        return ""
    values = []
    for choice in box.get("choices") or []:
        values.append(str(choice.get("value")))
    picked = [text]
    if box.get("isMultiSelect"):
        picked = text.split(",")
    for each in picked:
        if each not in values:
            return "has no choice with the value '" + each + "' (its values: " + ", ".join(values) + ")"
    return ""


def execute_activity(button, values):
    """Universal Actions: an "adaptiveCard/action" invoke, in the shape the Agents SDK expects."""
    action = {"type": "Action.Execute", "data": submit_value(button.get("data"), values)}
    if button.get("id"):
        action["id"] = button["id"]
    if button.get("verb"):
        action["verb"] = button["verb"]
    return {"type": "invoke", "name": "adaptiveCard/action", "value": {"action": action}}


def teams_activity(teams, values):
    """What Teams sends for a button with Teams data: imBack sends its value as a message; messageBack sends its
    text, with its value and the boxes as the message's value."""
    if teams.get("type") == "imBack":
        return {"type": "message", "text": str(teams.get("value", ""))}
    if teams.get("type") == "messageBack":
        value = submit_value(teams.get("value"), values)
        return {"type": "message", "text": str(teams.get("text") or ""), "value": value}
    message = "setup: csfoundryevals can't send a Teams '" + str(teams.get("type")) + "' button"
    raise RuntimeError(message + ", only imBack and messageBack")


def submit_value(data, values):
    """What a button sends as its value: its own data (when it is a dictionary), with the boxes' values."""
    value = {}
    if isinstance(data, dict):
        for key in data:
            value[key] = data[key]
    for box_id in values:
        value[box_id] = values[box_id]
    return value


def click_activity(button):
    """The activity to send when a quick reply or a rich card's button is clicked, or None when it sends nothing
    to the agent (it opens a link, a picture, a sound, a video or a file, or starts a call)."""
    kind = button.get("type")
    if kind in LOCAL_CARD_ACTIONS:
        return None
    if kind == "imBack" or kind == "postBack":
        # The value is sent as the message's text; a postBack's value can be a dictionary, sent as it is.
        value = button.get("value")
        if value is None:
            value = button.get("title")
        if isinstance(value, dict):
            return {"type": "message", "value": value}
        return {"type": "message", "text": str(value)}
    if kind == "messageBack":
        activity = {"type": "message", "text": button.get("text") or ""}
        if button.get("value") is not None:
            activity["value"] = button["value"]
        return activity
    message = "setup: csfoundryevals can't click the button '" + str(button.get("title")) + "' (" + str(kind) + ")"
    raise RuntimeError(message + "; cf.sign_in answers a sign-in button")


def pick_choice(box, how, rng):
    """Pick the first or a random option of a choice box. Gives back (its title, its value)."""
    choices = box.get("choices") or []
    if len(choices) == 0:
        raise AssertionError("The choice box '" + str(box.get("id")) + "' has no options to pick.")
    choice = choices[0]
    if how == "random":
        # rng is a random.Random with a seed, so a rerun with the same seed picks the same answers
        choice = rng.choice(choices)
    return choice.get("title", ""), choice["value"]


def simple_value(box):
    """A value for a number, date or time box: its own default, else its minimum, else a plain value."""
    plain_values = {"Input.Number": "1", "Input.Date": date.today().isoformat(), "Input.Time": "12:00"}
    value = plain_values[box["type"]]
    if box.get("min") is not None:
        value = str(box["min"])
    if box.get("value") is not None:
        value = str(box["value"])
    return value


def rating(box, how, rng):
    """A rating box's answer: its top rating, or with how="random" a random one."""
    top = int(box.get("max", 5))
    value = top
    if how == "random":
        value = rng.randint(1, top)
    return str(value) + " stars", str(value)


def pick_answer(box, how, text_answer, rng):
    """Choose an answer for one input box. Gives back (what a person would see, the value to send)."""
    kind = box["type"]
    if kind == "Input.ChoiceSet":
        return pick_choice(box, how, rng)
    if kind == "Input.Text":
        text = text_answer
        if box.get("maxLength"):
            text = text[: box["maxLength"]]
        return text, text
    if kind == "Input.Toggle":
        value = str(box.get("valueOn", "true"))
        return str(box.get("title", value)), value
    if kind in ["Input.Number", "Input.Date", "Input.Time"]:
        value = simple_value(box)
        return value, value
    if kind == "Input.Rating":
        return rating(box, how, rng)
    # A box of a newer kind: keep what it shows, as a person who can't use it would.
    if shown_value(box) != "":
        return shown_value(box), shown_value(box)
    message = "setup: answer_cards can't choose an answer for the " + kind + " box '" + str(box.get("id")) + "'"
    raise RuntimeError(message + '; give its answers with how="scripted"')
