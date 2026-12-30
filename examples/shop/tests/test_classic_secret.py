"""CSE-Classic reached with its Direct Line secret instead of its token endpoint: what an agent with "Require
secured access" on needs. csfoundryevals swaps the secret for a token, and hides both from everything printed or
saved."""

import csfoundryevals as cf


def test_the_direct_line_secret_opens_a_chat():
    chat = cf.start("classic_secret")
    cf.expect_greeting(chat)
    cf.send(chat, "When are you open?")
    cf.expect_exact(chat, "We are open 9 to 5, Monday to Friday.\nClosed on public holidays.")
