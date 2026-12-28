"""Read the cards in an agent's reply: Adaptive Cards (their parts, input boxes, buttons, tap areas, words and
links), rich cards (hero, thumbnail, receipt and media cards) and quick replies. card_presses.py builds what a chat
window sends when one of them is used.

Activities and cards are plain dictionaries, in the shape the agent sends them.
"""

ADAPTIVE_CARD = "application/vnd.microsoft.card.adaptive"
# Rich cards: a title, some text and buttons (card actions), in the Bot Framework's shapes. Sign-in cards are
# rich cards too, but sign_in_cards.py answers those.
RICH_CARDS = [
    "application/vnd.microsoft.card.hero",
    "application/vnd.microsoft.card.thumbnail",
    "application/vnd.microsoft.card.receipt",
    "application/vnd.microsoft.card.animation",
    "application/vnd.microsoft.card.audio",
    "application/vnd.microsoft.card.video",
]


def adaptive_cards(replies):
    """Every Adaptive Card in a reply, in order: a reply can show several, like a carousel."""
    found = []
    for activity in replies:
        # attachments can be missing or null, so "or []" makes that an empty list
        for attachment in activity.get("attachments") or []:
            if attachment.get("contentType") == ADAPTIVE_CARD:
                found.append(attachment.get("content") or {})
    return found


def parts_of(item, found, shown_cards=True):
    """Collect every part of a card that has a "type", however deeply it is nested. With shown_cards=False the
    parts of a card that a button shows (Action.ShowCard) are left out."""
    if isinstance(item, dict):
        if "type" in item:
            found.append(item)
        for key in item:
            if key == "card" and item.get("type") == "Action.ShowCard" and not shown_cards:
                continue
            parts_of(item[key], found, shown_cards)
    if isinstance(item, list):
        for element in item:
            parts_of(element, found, shown_cards)
    return found


def inputs_of(card):
    """Every input box in a card: choice lists, text boxes, numbers, dates, times, toggles and ratings."""
    boxes = []
    for part in parts_of(card, []):
        if str(part["type"]).startswith("Input."):
            boxes.append(part)
    return boxes


def buttons_of(card):
    """Every button on a card, by the title it is pressed by: Action.Submit, Action.Execute, Action.ShowCard,
    Action.ToggleVisibility and Action.OpenUrl, also on a card that a button shows. A tap area (a part's
    selectAction) with no title of its own is named by the first words the part shows."""
    buttons = []
    for part in parts_of(card, []):
        if str(part["type"]).startswith("Action.") and part.get("title"):
            buttons.append(part)
        tap = part.get("selectAction")
        if isinstance(tap, dict) and not tap.get("title"):
            named = dict(tap)
            named["title"] = first_words(part)
            buttons.append(named)
    return buttons


def first_words(part):
    """The first words a part of a card shows: its first text, or an image's alternative text."""
    for each in parts_of(part, []):
        if each["type"] in ["TextBlock", "TextRun"] and each.get("text"):
            return str(each["text"])
        if each["type"] == "Image" and each.get("altText"):
            return str(each["altText"])
    return ""


def card_heading(card):
    """A card's heading: the first text it shows."""
    for part in parts_of(card, []):
        if part["type"] in ["TextBlock", "TextRun"] and part.get("text"):
            return str(part["text"])
    return ""


def card_words(card):
    """Every text a card shows, one per line: texts, facts, box labels and choices, pictures' alternative text,
    table cells and button titles, also on a card that a button shows."""
    lines = []
    for part in parts_of(card, []):
        for words in part_words(part):
            if words != "":
                lines.append(words)
    return lines


def part_words(part):
    """The words one part of a card shows (the parts inside it have their own)."""
    kind = str(part["type"])
    if kind == "TextBlock" or kind == "TextRun":
        return [str(part.get("text", ""))]
    if kind == "RichTextBlock":
        return plain_inlines(part)
    if kind == "FactSet":
        return fact_lines(part.get("facts"))
    if kind == "Image" or kind == "Media":
        return [str(part.get("altText", ""))]
    if kind.startswith("Input."):
        return box_words(part)
    if kind.startswith("Action."):
        return [str(part.get("title") or "")]
    return []


def plain_inlines(block):
    """The plain-text pieces of a rich text block. Its TextRun pieces are parts of their own."""
    found = []
    for inline in block.get("inlines") or []:
        if isinstance(inline, str):
            found.append(inline)
    return found


def fact_lines(facts):
    """Each fact as "title: value"."""
    lines = []
    for fact in facts or []:
        lines.append(str(fact.get("title", "")) + ": " + str(fact.get("value", "")))
    return lines


def box_words(box):
    """What an input box shows: its label, placeholder and title, and a choice box's choices."""
    words = []
    for key in ["label", "placeholder", "title"]:
        if box.get(key):
            words.append(str(box[key]))
    for choice in box.get("choices") or []:
        words.append(str(choice.get("title", "")))
    return words


def links_of(card):
    """The addresses an Adaptive Card's links open: its Action.OpenUrl buttons and tap areas."""
    links = []
    for button in buttons_of(card):
        if button.get("type") == "Action.OpenUrl" and button.get("url"):
            links.append(str(button["url"]))
    return links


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


def rich_cards(replies):
    """Every rich card in a reply (hero, thumbnail, receipt or media card), in order."""
    found = []
    for activity in replies:
        for attachment in activity.get("attachments") or []:
            if attachment.get("contentType") in RICH_CARDS:
                found.append(attachment.get("content") or {})
    return found


def rich_buttons(card):
    """A rich card's buttons, and its tap action (named by the card's title when it has no title of its own)."""
    buttons = []
    for button in card.get("buttons") or []:
        buttons.append(button)
    if isinstance(card.get("tap"), dict):
        tap = dict(card["tap"])
        if not tap.get("title"):
            tap["title"] = card.get("title", "")
        buttons.append(tap)
    return buttons


def rich_words(card):
    """Every text a rich card shows, one per line: its title, subtitle and text, a receipt's facts, items and
    totals, and its button titles."""
    lines = []
    for key in ["title", "subtitle", "text", "total", "tax", "vat"]:
        if card.get(key):
            lines.append(str(card[key]))
    for line in fact_lines(card.get("facts")):
        lines.append(line)
    for item in card.get("items") or []:
        for key in ["title", "subtitle", "text", "price"]:
            if item.get(key):
                lines.append(str(item[key]))
    for button in card.get("buttons") or []:
        lines.append(str(button.get("title", "")))
    return lines


def rich_links(card):
    """The addresses a rich card's buttons and tap action open."""
    links = []
    for button in rich_buttons(card):
        if button.get("type") == "openUrl" and button.get("value"):
            links.append(str(button["value"]))
    return links


def quick_replies(replies):
    """The quick-reply buttons (suggested actions) of the last message in a reply that has any."""
    buttons = []
    for activity in replies:
        suggested = activity.get("suggestedActions")
        if suggested and suggested.get("actions"):
            buttons = suggested["actions"]
    return buttons


def find_click(replies, title):
    """The quick reply or rich-card button with exactly this title, or None."""
    clickable = list(quick_replies(replies))
    for card in rich_cards(replies):
        for button in rich_buttons(card):
            clickable.append(button)
    for button in clickable:
        if button.get("title") == title:
            return button
    return None
