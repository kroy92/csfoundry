"""Read the cards and buttons in an agent's reply, and build what to send back when one is used: Adaptive
Cards, and quick replies and hero-card buttons.

Activities and cards are plain dictionaries, in the shape the agent sends them.
"""

from datetime import date

ADAPTIVE_CARD = "application/vnd.microsoft.card.adaptive"
HERO_CARDS = ["application/vnd.microsoft.card.hero", "application/vnd.microsoft.card.thumbnail"]


def last_card(replies):
    """The last Adaptive Card in a reply, or None if there is none."""
    card = None
    for activity in replies:
        # attachments can be missing or null, so "or []" makes that an empty list
        for attachment in activity.get("attachments") or []:
            if attachment.get("contentType") == ADAPTIVE_CARD:
                card = attachment["content"]
    return card


def parts_of(item, found):
    """Collect every part of a card that has a "type", however deeply it is nested."""
    if isinstance(item, dict):
        if "type" in item:
            found.append(item)
        for key in item:
            parts_of(item[key], found)
    if isinstance(item, list):
        for element in item:
            parts_of(element, found)
    return found


def inputs_of(card):
    """Every input box in a card: choice lists, text boxes, numbers, dates, times and toggles."""
    boxes = []
    for part in parts_of(card, []):
        if str(part["type"]).startswith("Input."):
            boxes.append(part)
    return boxes


def buttons_of(card):
    """Every button in a card: Action.Submit, Action.Execute, Action.ShowCard and Action.OpenUrl."""
    buttons = []
    for part in parts_of(card, []):
        if str(part["type"]).startswith("Action."):
            buttons.append(part)
    return buttons


def card_text(card):
    """A card's words as plain text, for a judge: its texts and facts, its input boxes (with their choices) and
    its buttons, one line each."""
    lines = []
    for part in parts_of(card, []):
        kind = str(part["type"])
        if kind == "TextBlock" or kind == "TextRun":
            lines.append(str(part.get("text", "")))
        elif kind == "FactSet":
            for fact in part.get("facts") or []:
                lines.append(str(fact.get("title", "")) + ": " + str(fact.get("value", "")))
        elif kind.startswith("Input."):
            lines.append(input_line(part))
    titles = []
    for button in buttons_of(card):
        titles.append(str(button.get("title")))
    if len(titles) > 0:
        lines.append("Buttons: " + ", ".join(titles))
    return "\n".join(lines)


def hero_text(card):
    """A hero or thumbnail card's words, for a judge: its title, subtitle and text, then its buttons."""
    lines = []
    for key in ["title", "subtitle", "text"]:
        if card.get(key):
            lines.append(str(card[key]))
    titles = []
    for button in card.get("buttons") or []:
        titles.append(str(button.get("title")))
    if len(titles) > 0:
        lines.append("Buttons: " + ", ".join(titles))
    return "\n".join(lines)


def input_line(box):
    """One line for an input box: what it asks for, and for a choice box, its choices."""
    asks = box.get("label") or box.get("placeholder") or box.get("title") or box.get("id") or "a box"
    if box["type"] == "Input.ChoiceSet":
        titles = []
        for choice in box.get("choices") or []:
            titles.append(str(choice.get("title")))
        return str(asks) + " (choices: " + ", ".join(titles) + ")"
    return str(asks) + " (a box to fill in)"


def find_choice(card, title):
    """The choice with exactly this title. Gives back (its input box, the choice), or (None, None)."""
    for box in inputs_of(card):
        if box["type"] == "Input.ChoiceSet":
            for choice in box.get("choices") or []:
                # an exact match, so "Session 1" never picks "Session 10"
                if choice.get("title") == title:
                    return box, choice
    return None, None


def find_button(card, title):
    """The card's button with this title. With title "" a card's only button is used. None if not found."""
    buttons = buttons_of(card)
    if title == "" and len(buttons) == 1:
        return buttons[0]
    for button in buttons:
        if button.get("title") == title:
            return button
    return None


def submit_value(button, answers):
    """What a button sends: its own data, plus the answers by input id."""
    value = {}
    if isinstance(button.get("data"), dict):
        for key in button["data"]:
            value[key] = button["data"][key]
    for input_id in answers:
        value[input_id] = answers[input_id]
    return value


def press_activity(button, answers):
    """The activity to send when a card button is pressed with these answers filled in."""
    if button["type"] == "Action.Submit":
        return {"type": "message", "value": submit_value(button, answers)}

    if button["type"] == "Action.Execute":
        # Universal Actions: an "adaptiveCard/action" invoke, in the shape the Agents SDK expects.
        action = {"type": "Action.Execute", "data": submit_value(button, answers)}
        if button.get("id"):
            action["id"] = button["id"]
        if button.get("verb"):
            action["verb"] = button["verb"]
        return {"type": "invoke", "name": "adaptiveCard/action", "value": {"action": action}}

    message = "The button '" + str(button.get("title")) + "' is " + button["type"]
    raise AssertionError(message + "; only Submit and Execute buttons send anything to the agent.")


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
        value = "true"
        if box.get("valueOn"):
            value = box["valueOn"]
        return str(box.get("title", value)), value

    if kind in ["Input.Number", "Input.Date", "Input.Time"]:
        value = simple_value(box)
        return value, value

    raise AssertionError("csfoundry can't answer an input box of type " + kind)


def quick_replies(replies):
    """The quick-reply buttons (suggested actions) of the last message in a reply that has any."""
    buttons = []
    for activity in replies:
        suggested = activity.get("suggestedActions")
        if suggested and suggested.get("actions"):
            buttons = suggested["actions"]
    return buttons


def hero_buttons(replies):
    """The buttons on hero and thumbnail cards in a reply."""
    buttons = []
    for activity in replies:
        for attachment in activity.get("attachments") or []:
            if attachment.get("contentType") in HERO_CARDS:
                for button in attachment["content"].get("buttons") or []:
                    buttons.append(button)
    return buttons


def find_click(replies, title):
    """The quick reply or hero-card button with exactly this title, or None."""
    for button in quick_replies(replies) + hero_buttons(replies):
        if button.get("title") == title:
            return button
    return None


def click_activity(button):
    """The activity to send when a quick reply or hero-card button is clicked."""
    kind = button.get("type")
    # imBack and postBack buttons send their value as the message text
    if kind == "imBack" or kind == "postBack":
        text = button.get("value")
        if text is None:
            text = button.get("title")
        return {"type": "message", "text": str(text)}
    if kind == "messageBack":
        activity = {"type": "message", "text": button.get("text") or ""}
        if button.get("value") is not None:
            activity["value"] = button["value"]
        return activity

    message = "The button '" + str(button.get("title")) + "' is " + str(kind)
    raise AssertionError(message + "; clicking it sends nothing to the agent.")
