"""Tests for CSE-Secure, a test agent that signs people in with Microsoft Entra ID before it helps them. Its greeting
is a sign-in card. csfoundryevals answers it by single sign-on: it sends the test user's token for the agent's Token
exchange URL (sso_scope), from the sign-in that csfoundryevals signin saved. No password is ever typed."""

import csfoundryevals as cf


def test_single_sign_on_answers_the_sign_in_card():
    chat = cf.start("secure")
    cf.expect_sign_in_card(chat)
    cf.sign_in(chat)
    cf.expect_text_any(chat, ["How can I help?"])
    cf.send(chat, "Am I signed in?")
    cf.expect_exact(chat, "Signed in: yes")
