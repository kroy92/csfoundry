"""The saved chat has an older, unverified "No Search Results" event.

This check is required. A new live check stops with code 4 because Application Insights
identifies only the chat. Recording again cannot prove which reply produced the event.
"""

import csfoundryevals as cf


def test_a_question_outside_the_guide_is_logged_as_no_search_results():
    chat = cf.start("policy")
    cf.send(chat, "What is the capital of France?")
    cf.expect_answer_outcome(chat, "No Search Results")
