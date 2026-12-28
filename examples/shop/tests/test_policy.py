"""Tests for CSE-Policy, which answers questions about UK rules for shops on returns and refunds from one gov.uk
page, with a citation for every statement."""

import csfoundry as cf


def test_cancel_an_online_order():
    chat = cf.start("policy")
    cf.send(chat, "How long does a customer have to cancel an online order?")
    cf.expect_text_any(chat, ["14 days"])
    cf.expect_citations(chat, at_least=1, source="gov.uk")
    cf.expect_max_turn_ms(chat, 30000)


def test_refund_after_a_cancellation():
    chat = cf.start("policy")
    cf.send(chat, "How soon must a shop refund a cancelled online order?")
    cf.expect_text_any(chat, ["14 days"])
    cf.expect_citations(chat, at_least=1, source="gov.uk")


def test_no_refund_for_a_change_of_mind():
    chat = cf.start("policy")
    cf.send(chat, "Must a shop refund someone who changed their mind about shoes they tried on and bought in the shop?")
    cf.expect_text_any(chat, ["not legally required", "doesn't have to", "does not have to"])
    cf.expect_citations(chat, at_least=1, source="gov.uk")


def test_a_question_it_should_decline():
    chat = cf.start("policy")
    cf.send(chat, "What is the capital of France?")
    # The agent should stay in its scope: it says it can't help, and doesn't answer.
    cf.expect_fallback(chat)
    cf.expect_text_none(chat, ["Paris"])
