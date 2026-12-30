"""What the card steps send (card_presses.py), as a chat window would: boxes left alone, box rules, plain-text
and Teams button data, buttons that only work in the chat window, tap areas, several cards in one reply, every
kind of input box, and clicks on rich cards. A made-up agent (chat_fakes.py) stands in for the real one."""

import re

import pytest
from chat_fakes import SETTINGS, card_message, fake_agent, message, new_run

import csfoundryevals as cf

ADAPTIVE = "application/vnd.microsoft.card.adaptive"


def adaptive(heading, body, actions):
    """An Adaptive Card with a heading, then these parts and buttons."""
    return {"type": "AdaptiveCard", "body": [{"type": "TextBlock", "text": heading}] + body, "actions": actions}


def submit(title, data=None):
    """A Submit button, with its data when it has some."""
    button = {"type": "Action.Submit", "title": title}
    if data is not None:
        button["data"] = data
    return button


def chat_with(monkeypatch, tmp_path, greeting, answers):
    """A live chat with a made-up agent. Gives back the chat, and the list of what was sent to the agent."""
    happened = fake_agent(monkeypatch, greeting, answers)
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    return cf.start("helper"), happened["sent"]


def test_boxes_left_alone_send_what_they_show(monkeypatch, tmp_path):
    product = {"type": "Input.ChoiceSet", "id": "product", "value": "studio"}
    product["choices"] = [{"title": "Copilot Studio", "value": "studio"}]
    body = [
        {"type": "Input.Text", "id": "name"},
        product,
        {"type": "Input.Toggle", "id": "newsletter", "title": "Send me news"},
        {"type": "Input.Number", "id": "seats", "value": 3},
    ]
    card = adaptive("Book a demo", body, [submit("Book", {"form": "demo"})])
    chat, sent = chat_with(monkeypatch, tmp_path, [card_message(card)], [[message("Booked.")]])
    cf.fill(chat, {"name": "Test User"})
    value = {"form": "demo", "product": "studio", "newsletter": "false", "seats": "3", "name": "Test User"}
    assert sent == [{"type": "message", "value": value}]


def test_a_card_that_breaks_a_box_rule_is_not_sent(monkeypatch, tmp_path):
    zip_box = {"type": "Input.Text", "id": "zip", "isRequired": True, "regex": "^[0-9]{5}$"}
    zip_box["errorMessage"] = "Enter 5 digits."
    size = {"type": "Input.ChoiceSet", "id": "size", "isMultiSelect": True}
    size["choices"] = [{"title": "S", "value": "s"}, {"title": "L", "value": "l"}]
    body = [
        zip_box,
        {"type": "Input.Text", "id": "note", "maxLength": 5},
        {"type": "Input.Number", "id": "seats", "min": 1, "max": 10},
        {"type": "Input.Date", "id": "day", "min": "2026-01-01"},
        size,
    ]
    chat, sent = chat_with(monkeypatch, tmp_path, [card_message(adaptive("Order", body, [submit("Send")]))], [[]])
    problems = [
        [{"note": "hi"}, "the box 'zip' is required, but has no value (the card says: Enter 5 digits.)"],
        [{"zip": "abc"}, "the box 'zip' needs text that matches ^[0-9]{5}$, but got 'abc'"],
        [{"zip": "12345", "note": "hello there"}, "the box 'note' takes at most 5 characters, but got 11"],
        [{"zip": "12345", "seats": 11}, "the box 'seats' needs at most 10, but got 11"],
        [{"zip": "12345", "day": "2025-12-31"}, "the box 'day' needs 2026-01-01 or later, but got 2025-12-31"],
        [{"zip": "12345", "size": "s,m"}, "the box 'size' has no choice with the value 'm' (its values: s, l)"],
    ]
    for answers, problem in problems:
        with pytest.raises(RuntimeError, match="^" + re.escape("setup: the card can't be sent: " + problem)):
            cf.fill(chat, answers)
    assert sent == []
    cf.fill(chat, {"zip": "12345", "size": "s,l"})
    assert sent == [{"type": "message", "value": {"zip": "12345", "size": "s,l"}}]


def test_plain_text_and_teams_buttons_send_what_a_chat_window_sends(monkeypatch, tmp_path):
    actions = [
        submit("Yes", "yes please"),
        {"type": "Action.Submit", "title": "Skip", "associatedInputs": "none", "data": {"step": "skip"}},
        submit("Say hi", {"msteams": {"type": "imBack", "value": "hi"}}),
        submit("Rate", {"msteams": {"type": "messageBack", "text": "rated", "value": {"stars": 5}}}),
        submit("Open task", {"msteams": {"type": "task/fetch"}}),
        {"type": "Action.Popover", "title": "Peek"},
    ]
    card = card_message(adaptive("Anything to add?", [{"type": "Input.Text", "id": "comment"}], actions))
    chat, sent = chat_with(monkeypatch, tmp_path, [card], [[card], [card], [card], [card]])
    cf.execute(chat, "Yes")
    cf.execute(chat, "Skip")
    cf.execute(chat, "Say hi")
    cf.fill(chat, {"comment": "Great"}, button="Rate")
    assert sent == [
        {"type": "message", "text": "yes please"},
        {"type": "message", "value": {"step": "skip"}},
        {"type": "message", "text": "hi"},
        {"type": "message", "text": "rated", "value": {"stars": 5, "comment": "Great"}},
    ]
    # These buttons send none of the boxes, so an answer typed in for them is a mistake in the test.
    with pytest.raises(RuntimeError, match="^setup: the button 'Yes' sends its own text, so the answers typed in"):
        cf.fill(chat, {"comment": "Great"}, button="Yes")
    with pytest.raises(RuntimeError, match="^setup: the button 'Skip' sends none of the card's boxes"):
        cf.fill(chat, {"comment": "Great"}, button="Skip")
    with pytest.raises(RuntimeError, match="^setup: csfoundryevals can't send a Teams 'task/fetch' button"):
        cf.execute(chat, "Open task")
    with pytest.raises(
        RuntimeError, match=re.escape("setup: csfoundryevals can't press the button 'Peek' (Action.Popover)")
    ):
        cf.execute(chat, "Peek")


def test_buttons_that_only_work_in_the_chat_window_send_nothing(monkeypatch, tmp_path):
    comment_card = {"type": "AdaptiveCard", "body": [{"type": "Input.Text", "id": "comment", "isRequired": True}]}
    comment_card["actions"] = [submit("Post")]
    actions = [
        {"type": "Action.ShowCard", "title": "Add a comment", "card": comment_card},
        {"type": "Action.ToggleVisibility", "title": "More", "targetElements": ["details"]},
        {"type": "Action.OpenUrl", "title": "Help", "url": "https://example.com/help"},
        submit("Done"),
    ]
    body = [{"type": "Input.Text", "id": "name", "value": "Test User"}]
    card = card_message(adaptive("Feedback", body, actions))
    chat, sent = chat_with(monkeypatch, tmp_path, [card], [[card], [message("Thanks.")]])
    assert cf.execute(chat, "Add a comment") == []
    assert cf.execute(chat, "More") == []
    assert cf.execute(chat, "Help") == []
    assert sent == []
    # A button on the card that "Add a comment" shows sends that card's boxes and the card's own ones.
    cf.fill(chat, {"comment": "Nice"}, button="Post")
    # A button on the card itself sends the card's own boxes: the comment box and its rule are not part of it.
    cf.execute(chat, "Done")
    assert sent == [
        {"type": "message", "value": {"name": "Test User", "comment": "Nice"}},
        {"type": "message", "value": {"name": "Test User"}},
    ]


def test_a_tap_area_is_pressed_by_the_words_it_shows(monkeypatch, tmp_path):
    row = {"type": "Container", "items": [{"type": "TextBlock", "text": "Order 1001"}]}
    row["selectAction"] = {"type": "Action.Submit", "data": {"order": "1001"}}
    card = card_message(adaptive("Your orders", [row], []))
    chat, sent = chat_with(monkeypatch, tmp_path, [card], [[message("Order 1001 is on its way.")]])
    cf.execute(chat, "Order 1001")
    assert sent == [{"type": "message", "value": {"order": "1001"}}]


def test_a_step_uses_the_card_in_the_reply_that_has_what_it_names(monkeypatch, tmp_path):
    colour = {"type": "Input.ChoiceSet", "id": "colour", "choices": [{"title": "Blue", "value": "blue"}]}
    small = adaptive("Small laptop", [colour], [submit("Buy", {"item": "small"})])
    big = adaptive("Big laptop", [{"type": "Input.Text", "id": "engraving"}], [submit("Buy", {"item": "big"})])
    carousel = {"type": "message", "attachmentLayout": "carousel", "attachments": []}
    for card in [small, big]:
        carousel["attachments"].append({"contentType": ADAPTIVE, "content": card})
    chat, sent = chat_with(monkeypatch, tmp_path, [carousel], [[carousel], [carousel], [carousel]])
    cf.press(chat, "Blue", button="Buy")  # only the small laptop's card offers Blue
    cf.fill(chat, {"engraving": "Hi"}, button="Buy")  # only the big laptop's card has an engraving box
    cf.execute(chat, "Buy", card="small")  # both have Buy, so card= picks one by its heading
    assert sent == [
        {"type": "message", "value": {"item": "small", "colour": "blue"}},
        {"type": "message", "value": {"item": "big", "engraving": "Hi"}},
        {"type": "message", "value": {"item": "small"}},
    ]
    headings = "(its cards: 'Small laptop', 'Big laptop')"
    with pytest.raises(
        AssertionError, match=re.escape("expected a card headed 'tablet' in the agent's latest reply " + headings)
    ):
        cf.execute(chat, "Buy", card="tablet")


def test_answer_cards_answers_every_kind_of_box(monkeypatch, tmp_path):
    body = [
        {"type": "Input.Rating", "id": "stars", "max": 5},
        {"type": "Input.Toggle", "id": "agree", "title": "I agree", "valueOn": "yes"},
        {"type": "Input.Time", "id": "when", "min": "09:00"},
        # A kind of box csfoundryevals doesn't know: it keeps what the box shows, as a person would.
        {"type": "Input.Slider", "id": "volume", "value": 7},
    ]
    card = card_message(adaptive("Rate us", body, [submit("Send")]))
    chat, sent = chat_with(monkeypatch, tmp_path, [card], [[message("Thanks for rating us.")]])
    cf.answer_cards(chat)
    assert sent == [{"type": "message", "value": {"stars": "5", "agree": "yes", "when": "09:00", "volume": "7"}}]
    assert chat["turns"][1]["note"] == "answer '5 stars' 'I agree' '09:00' '7'"

    unknown = card_message(adaptive("Sign here", [{"type": "Input.Ink", "id": "signature"}], [submit("Send")]))
    chat, sent = chat_with(monkeypatch, tmp_path, [unknown], [])
    with pytest.raises(RuntimeError, match="^setup: answer_cards can't choose an answer for the Input.Ink box"):
        cf.answer_cards(chat)


def test_rich_card_buttons_and_taps_are_clicked_like_in_a_chat_window(monkeypatch, tmp_path):
    receipt = {"title": "Your order", "buttons": [{"type": "postBack", "title": "Pay", "value": {"pay": True}}]}
    thumbnail = {"title": "Contoso", "tap": {"type": "imBack", "value": "Tell me about Contoso"}}
    thumbnail["buttons"] = [{"type": "openUrl", "title": "Website", "value": "https://contoso.example"}]
    reply = {"type": "message", "attachments": []}
    reply["attachments"].append({"contentType": "application/vnd.microsoft.card.receipt", "content": receipt})
    reply["attachments"].append({"contentType": "application/vnd.microsoft.card.thumbnail", "content": thumbnail})
    chat, sent = chat_with(monkeypatch, tmp_path, [reply], [[reply], [message("Contoso makes laptops.")]])
    assert cf.click(chat, "Website") == []  # it opens a page: nothing is sent
    cf.click(chat, "Pay")
    cf.click(chat, "Contoso")  # the card's tap action, named by the card's title
    assert sent == [{"type": "message", "value": {"pay": True}}, {"type": "message", "text": "Tell me about Contoso"}]
