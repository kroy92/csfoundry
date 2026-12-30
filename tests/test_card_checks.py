"""The card checks on every card a reply can show: any text on a card, text that must be on none, a card's links,
and the headings and buttons of rich text, tap areas and rich cards. A made-up agent (chat_fakes.py) answers."""

import pytest
from chat_fakes import SETTINGS, fake_agent, new_run

import csfoundryevals as cf

TABLE_CELL = {"type": "TableCell", "items": [{"type": "TextBlock", "text": "2 laptops"}]}
PICTURE = {"type": "Image", "url": "https://example.com/van.png", "altText": "A delivery van"}
PICTURE["selectAction"] = {"type": "Action.OpenUrl", "url": "https://example.com/track/1001"}
SLOT = {"type": "Input.ChoiceSet", "id": "slot", "label": "Delivery slot", "choices": [{"title": "Morning"}]}
CARD = {
    "type": "AdaptiveCard",
    "body": [
        {"type": "RichTextBlock", "inlines": [{"type": "TextRun", "text": "Order 1001"}, " is on its way"]},
        {"type": "FactSet", "facts": [{"title": "Arrives", "value": "Monday"}]},
        {"type": "Table", "rows": [{"type": "TableRow", "cells": [TABLE_CELL]}]},
        PICTURE,
        SLOT,
    ],
    "actions": [{"type": "Action.OpenUrl", "title": "Track it", "url": "https://example.com/track"}],
}
HERO = {"title": "Need help?", "text": "Call us any time"}
HERO["buttons"] = [{"type": "openUrl", "title": "Contact", "value": "https://example.com/contact"}]


def reply_with_cards(monkeypatch, tmp_path):
    """A chat whose agent answered with an Adaptive Card and a hero card."""
    reply = {"type": "message", "attachments": [{"contentType": "application/vnd.microsoft.card.adaptive"}]}
    reply["attachments"][0]["content"] = CARD
    reply["attachments"].append({"contentType": "application/vnd.microsoft.card.hero", "content": HERO})
    fake_agent(monkeypatch, [], [[reply]])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper")
    cf.send(chat, "Where is my order?")
    return chat


def test_card_text_checks_read_every_text_on_every_card(monkeypatch, tmp_path):
    chat = reply_with_cards(monkeypatch, tmp_path)
    shown = ["order 1001", "is on its way", "Arrives: Monday", "2 laptops", "a delivery van", "Delivery slot"]
    cf.expect_card_text(chat, shown + ["Morning", "Track it", "Call us any time", "Contact"])
    cf.expect_card_text_none(chat, ["refund"])
    with pytest.raises(AssertionError, match="^expect_card_text: Expected on a card: Tuesday. Missing: Tuesday."):
        cf.expect_card_text(chat, "Tuesday")
    with pytest.raises(AssertionError, match="^expect_card_text_none: Expected on no card: Monday. Found: Monday.$"):
        cf.expect_card_text_none(chat, ["Monday"])


def test_card_links_headings_and_buttons_cover_tap_areas_and_rich_cards(monkeypatch, tmp_path):
    chat = reply_with_cards(monkeypatch, tmp_path)
    cf.expect_card_link(chat, "track/1001")  # the picture's tap area
    cf.expect_card_link(chat, "example.com/contact")  # the hero card's button
    cf.expect_card_heading(chat, "Order 1001")  # rich text is a heading too
    cf.expect_card_heading(chat, "Need help?")
    cf.expect_buttons(chat, ["Track it", "A delivery van", "Contact"])
    with pytest.raises(AssertionError, match="^expect_card_link: Expected a card link to 'refunds'. Links: "):
        cf.expect_card_link(chat, "refunds")
