"""What Copilot Studio logs in Application Insights for CSE-Policy's generative answers: the outcome a chat can't
show by itself, like the Copilot Studio Kit's Generative answers outcome. Telemetry comes a few minutes late, so
the check reads again until the chat's event has come.

CSE-Policy uses generative orchestration. An answer the orchestrator gives from its knowledge logs no
GenerativeAnswers event (seen live); a question its knowledge can't answer goes to Conversational boosting, whose
generative answers node logs one, with the Result "No Search Results"."""

import csfoundryevals as cf


def test_a_question_outside_the_guide_is_logged_as_no_search_results():
    chat = cf.start("policy")
    cf.send(chat, "What is the capital of France?")
    cf.expect_answer_outcome(chat, "No Search Results")
