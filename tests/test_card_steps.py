"""The card steps (card_steps.py) with a made-up agent (chat_fakes.py): what each step sends, and the reasons
when the card is not as the test expects."""

import pytest
from chat_fakes import SETTINGS, card_message, fake_agent, message, new_run, texts

import csfoundryevals as cf
from csfoundryevals import recordings, run

ORDER_CARD = {
    "type": "AdaptiveCard",
    "body": [
        {"type": "TextBlock", "text": "Pick a size"},
        {"type": "Input.ChoiceSet", "id": "size", "choices": [{"title": "Small", "value": "S"}]},
    ],
    "actions": [{"type": "Action.Submit", "title": "Order", "data": {"action": "order"}}],
}
ORDER_CARD["body"][1]["choices"].append({"title": "Large", "value": "L"})
BOOKING_CARD = {
    "type": "AdaptiveCard",
    "body": [{"type": "Input.Text", "id": "name"}, {"type": "Input.Date", "id": "date"}],
    "actions": [{"type": "Action.Submit", "title": "Book"}, {"type": "Action.Submit", "title": "Cancel"}],
}
APPROVAL_CARD = {
    "type": "AdaptiveCard",
    "body": [{"type": "TextBlock", "text": "Approve the leave?"}],
    "actions": [{"type": "Action.Execute", "title": "Approve", "verb": "approve", "data": {"request": 7}}],
}


def question(number, choices):
    """A quiz card that asks question number, with these choices (each title is its value too)."""
    options = []
    for title in choices:
        options.append({"title": title, "value": title.lower()})
    body = [{"type": "TextBlock", "text": "Question " + str(number)}]
    body.append({"type": "Input.ChoiceSet", "id": "answer", "choices": options})
    return card_message({"type": "AdaptiveCard", "body": body, "actions": [{"type": "Action.Submit", "title": "Next"}]})


def test_press_picks_a_choice_and_presses_the_only_button(monkeypatch, tmp_path):
    happened = fake_agent(monkeypatch, [card_message(ORDER_CARD)], [[message("One large coming up.")]])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper")
    with pytest.raises(AssertionError, match="^press: 'Huge' is not a choice on the latest card$"):
        cf.press(chat, "Huge")
    cf.press(chat, "Large")
    assert happened["sent"] == [{"type": "message", "value": {"action": "order", "size": "L"}}]
    assert chat["turns"][1]["note"] == "pick 'Large'"


def test_fill_types_into_the_boxes_and_presses_the_named_button(monkeypatch, tmp_path):
    happened = fake_agent(monkeypatch, [card_message(BOOKING_CARD)], [[message("Demo booked.")]])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper")
    with pytest.raises(AssertionError, match=r"so say which one with button= \(the card's buttons: Book, Cancel\)$"):
        cf.fill(chat, {"name": "Test User"})
    with pytest.raises(
        AssertionError, match=r"^fill: the latest card has no input box 'phone' \(its boxes: name, date\)"
    ):
        cf.fill(chat, {"phone": "123"}, button="Book")
    cf.fill(chat, {"name": "Test User", "date": "2026-12-31"}, button="Book")
    assert happened["sent"] == [{"type": "message", "value": {"name": "Test User", "date": "2026-12-31"}}]
    # The note says what was filled in, for the report and for a judge of the whole chat.
    assert chat["turns"][1]["note"] == "fill in name 'Test User', date '2026-12-31' and press 'Book'"


def test_execute_sends_an_adaptive_card_action_invoke(monkeypatch, tmp_path):
    happened = fake_agent(monkeypatch, [card_message(APPROVAL_CARD)], [[message("Approved.")]])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper")
    cf.execute(chat, "Approve")
    action = {"type": "Action.Execute", "data": {"request": 7}, "verb": "approve"}
    assert happened["sent"] == [{"type": "invoke", "name": "adaptiveCard/action", "value": {"action": action}}]
    with pytest.raises(AssertionError, match="^expected an Adaptive Card in the agent's latest reply"):
        cf.execute(chat, "Approve")  # the reply to the press has no card


def test_click_sends_a_quick_replys_value(monkeypatch, tmp_path):
    quick = {"type": "message", "text": "Shall I go on?"}
    quick["suggestedActions"] = {"actions": [{"type": "imBack", "title": "Yes please", "value": "Yes"}]}
    happened = fake_agent(monkeypatch, [quick], [[message("Going on.")]])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper")
    with pytest.raises(AssertionError, match="^click: the agent's latest reply has no quick reply or button 'No'$"):
        cf.click(chat, "No")
    cf.click(chat, "Yes please")
    assert happened["sent"] == [{"type": "message", "text": "Yes"}]


def test_answer_cards_answers_until_the_end_text(monkeypatch, tmp_path):
    answers = [[question(2, ["C", "D"])], [message("Quiz complete. You scored 2 out of 2.")]]
    happened = fake_agent(monkeypatch, [question(1, ["A", "B"])], answers)
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper")
    cf.answer_cards(chat, how="scripted", answers=["B", "D"], stop_when_text="Quiz complete")

    assert happened["sent"] == [
        {"type": "message", "value": {"answer": "b"}},
        {"type": "message", "value": {"answer": "d"}},
    ]
    assert chat["turns"][2]["note"] == "answer 'D'"
    # The checks look at the replies to the whole step: both answers.
    assert cf.answer_text(chat) == "Quiz complete. You scored 2 out of 2."
    assert chat["step_start"] == 1


def test_answer_cards_stops_before_the_first_card(monkeypatch, tmp_path):
    greeting = [message("Quiz complete"), question(1, ["A"])]
    happened = fake_agent(monkeypatch, greeting, [[message("Quiz complete")]])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper")
    cf.answer_cards(chat, stop_when_text="Quiz complete")
    assert happened["sent"] == []
    assert cf.answer_text(chat) == ""


def test_answer_cards_matches_only_the_latest_reply(monkeypatch, tmp_path):
    replies = [[message("Good start"), question(2, ["B"])], [message("Quiz complete")]]
    happened = fake_agent(monkeypatch, [question(1, ["A"])], replies)
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper")
    cf.answer_cards(chat, stop_when_text="^Quiz complete$")
    assert len(happened["sent"]) == 2
    assert cf.answer_text(chat) == "Good start\nQuiz complete"


def test_answer_cards_says_why_it_stopped(monkeypatch, tmp_path):
    fake_agent(monkeypatch, [question(1, ["A", "B"])], [[message("Thanks for playing.")]])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper")
    with pytest.raises(AssertionError, match="^answer_cards: the cards stopped, but no reply matched 'Quiz complete'$"):
        cf.answer_cards(chat, stop_when_text="Quiz complete")

    fake_agent(monkeypatch, [question(1, ["A", "B"])], [[question(2, ["C"])], [question(3, ["E"])]])
    chat = cf.start("helper")
    with pytest.raises(AssertionError, match="^answer_cards: did not finish within 2 cards$"):
        cf.answer_cards(chat, max_cards=2)
    chat = cf.start("helper")
    with pytest.raises(AssertionError, match="^answer_cards: 'Z' is not a choice on the card$"):
        cf.answer_cards(chat, how="scripted", answers=["Z"])
    with pytest.raises(RuntimeError, match="^setup: answer_cards: how must be one of first, random, scripted"):
        cf.answer_cards(chat, how="any")


def test_answer_cards_fails_when_there_is_no_card_to_answer(monkeypatch, tmp_path):
    # A test that answers cards expects one: no card, or a card that asks nothing, is the agent's failure.
    for greeting in [message("Hello!"), card_message(APPROVAL_CARD)]:
        happened = fake_agent(monkeypatch, [greeting], [])
        new_run(monkeypatch, "live", tmp_path, SETTINGS)
        chat = cf.start("helper")
        with pytest.raises(AssertionError, match="^answer_cards: the agent's latest reply has no card that asks"):
            cf.answer_cards(chat)
        assert happened["sent"] == []


def test_answer_cards_checks_the_greeting_even_without_a_card(monkeypatch, tmp_path):
    happened = fake_agent(monkeypatch, [message("Hello!")], [])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper")
    with pytest.raises(AssertionError, match="no reply matched"):
        cf.answer_cards(chat, stop_when_text="^$")
    cf.answer_cards(chat, stop_when_text="Hello!")
    assert happened["sent"] == []

    happened = fake_agent(monkeypatch, [card_message(APPROVAL_CARD)], [])
    chat = cf.start("helper")
    cf.answer_cards(chat, stop_when_text="^$")
    assert happened["sent"] == []


def test_random_answers_are_the_same_in_a_replay(monkeypatch, tmp_path):
    choices = []
    for number in range(20):
        choices.append("Choice " + str(number))
    answers = [[question(2, choices)], [message("Done.")]]
    happened = fake_agent(monkeypatch, [question(1, choices)], answers)
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    live_chat = cf.start("helper")
    cf.answer_cards(live_chat, how="random")
    recordings.save(recordings.path_of(tmp_path, run.test_name()), run.current())

    # The recording keeps the chat's seed, so the replay picks the same random answers.
    new_run(monkeypatch, "replay", tmp_path, SETTINGS)
    replayed = cf.start("helper")
    cf.answer_cards(replayed, how="random")
    assert replayed["seed"] == live_chat["seed"]
    notes = []
    for turn in replayed["turns"]:
        notes.append(turn["note"])
    live_notes = []
    for turn in live_chat["turns"]:
        live_notes.append(turn["note"])
    assert notes == live_notes
    assert len(happened["sent"]) == 2
    assert texts(replayed["turns"][-1]["replies"]) == ["Done."]
