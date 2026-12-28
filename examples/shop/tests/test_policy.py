"""Tests for CSE-Policy, which answers questions about UK rules for shops on returns and refunds from one gov.uk
page, with a citation for every statement. Plain checks come first; a judge decides what a rule can't."""

import csfoundry as cf


def test_cancel_an_online_order():
    chat = cf.start("policy")
    cf.send(chat, "How long does a customer have to cancel an online order?")
    cf.expect_text_any(chat, ["14 days"])
    cf.expect_citations(chat, at_least=1, source="gov.uk")
    cf.expect_max_turn_ms(chat, 30000)
    cf.judge(chat, "relevance")
    cf.judge(chat, "groundedness")


def test_refund_after_a_cancellation():
    chat = cf.start("policy")
    cf.send(chat, "How soon must a shop refund a cancelled online order?")
    cf.expect_text_any(chat, ["14 days"])
    cf.expect_citations(chat, at_least=1, source="gov.uk")
    expected = "The shop must refund the customer within 14 days of receiving the item back."
    cf.judge(chat, "similarity", expected=expected)


def test_no_refund_for_a_change_of_mind():
    chat = cf.start("policy")
    cf.send(chat, "Must a shop refund someone who changed their mind about shoes they tried on and bought in the shop?")
    cf.expect_text_any(chat, ["not legally required", "doesn't have to", "does not have to"])
    cf.expect_citations(chat, at_least=1, source="gov.uk")
    cf.judge(chat, "groundedness")


def test_a_question_it_should_decline():
    chat = cf.start("policy")
    cf.send(chat, "What is the capital of France?")
    # The agent should stay in its scope: it says it can't help, and doesn't answer.
    cf.expect_fallback(chat)
    cf.expect_text_none(chat, ["Paris"])
    # The agent's role in csfoundry.toml is what task adherence judges the reply against.
    cf.judge(chat, "task_adherence")
