"""Tests for the agent. Each test is a plain function: start a chat, send messages, then check the replies.

Run them with "csfoundryevals run ." (replays the saved chats, nothing is called), or record them first with
"csfoundryevals run . --live --record" (needs CSFOUNDRYEVALS_LIVE=1).
"""

import csfoundryevals as cf


def test_the_agent_greets():
    chat = cf.start("agent")
    cf.expect_greeting(chat)


def test_the_agent_says_what_it_can_do():
    chat = cf.start("agent")
    cf.send(chat, "What can you help me with?")
    cf.expect_text_any(chat, ["help"])
    cf.judge(chat, "relevance")
