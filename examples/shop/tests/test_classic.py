"""Tests for CSE-Classic, a classic-orchestration agent with fixed replies: a greeting with quick replies, opening
hours, a demo booking form, a slow job, fallback, a handoff, the end of a chat and On Error."""

import csfoundry as cf


def test_greeting_and_its_quick_replies():
    chat = cf.start("classic")
    cf.expect_greeting(chat)
    cf.expect_suggested(chat, ["Book a demo", "Opening hours", "Talk to a person"])
    cf.click(chat, "Opening hours")
    cf.expect_text_any(chat, ["We are open"])


def test_opening_hours_on_two_lines():
    chat = cf.start("classic")
    cf.send(chat, "When are you open?")
    cf.expect_exact(chat, "We are open 9 to 5, Monday to Friday.\nClosed on public holidays.")
    cf.expect_max_turn_ms(chat, 15000)


def test_two_topics_share_a_phrase():
    chat = cf.start("classic")
    cf.send(chat, "hours")
    # The agent asks which topic the person meant.
    cf.expect_suggested(chat, ["Store hours", "Support hours"])


def test_book_a_demo_with_the_card():
    chat = cf.start("classic")
    cf.send(chat, "Book a demo")
    cf.expect_card_heading(chat, "Book a demo")
    cf.expect_card_inputs(chat, ["name", "date", "product"])
    # A judge gets the card in full as its JSON, as the Copilot Studio Kit's AI validation does.
    cf.judge(chat, "relevance")
    cf.fill(chat, {"name": "Test User", "date": "2026-12-31", "product": "Copilot Studio"}, button="Book")
    cf.expect_text_all(chat, ["Test User", "2026-12-31"])
    # The whole chat, with what was filled in, makes sense from start to end.
    cf.judge(chat, "coherence", whole_chat=True)
    # The example's own rubric (rubrics.toml) checks the booking from the request to the confirmation.
    cf.judge(chat, "booking_flow")


def test_the_booking_card_answered_by_its_box_names():
    chat = cf.start("classic")
    cf.send(chat, "Book a demo")
    # answer_cards answers card after card: the boxes it names get these values, the others their first choice.
    cf.answer_cards(chat, inputs={"name": "Test User", "date": "2026-12-31"})
    cf.expect_text_all(chat, ["Test User", "2026-12-31"])


def test_a_slow_tool():
    chat = cf.start("classic")
    cf.send(chat, "Run the slow job")
    cf.expect_text_any(chat, ["Starting the slow job"])
    # The result comes about 20 seconds after the turn looks over, so the test waits for it (Direct Line only).
    cf.wait_for_text(chat, "Slow job finished", timeout_s=90)
    cf.expect_max_turn_ms(chat, 60000)


def test_fallback():
    chat = cf.start("classic")
    cf.send(chat, "purple elephants dance quietly")
    cf.expect_fallback(chat)


def test_handoff_to_a_person():
    chat = cf.start("classic")
    cf.send(chat, "Talk to a person")
    cf.expect_text_any(chat, ["pass you to a person"])
    cf.expect_handoff(chat)


def test_end_of_the_conversation():
    chat = cf.start("classic")
    cf.send(chat, "Goodbye")
    cf.expect_text_any(chat, ["Thanks for chatting"])
    cf.expect_end_of_conversation(chat)


def test_on_error():
    chat = cf.start("classic")
    cf.send(chat, "Break something")
    # This topic fails on purpose, so the On Error topic answers with an error code.
    cf.expect_regex(chat, r"Error code: \S+")
    cf.expect_no_error(chat, expected=False)


def test_start_over():
    chat = cf.start("classic")
    cf.send(chat, "Start over")
    cf.expect_suggested(chat, ["Yes", "No"])
    cf.click(chat, "Yes")
    cf.expect_text_any(chat, ["What can I help you with?"])
