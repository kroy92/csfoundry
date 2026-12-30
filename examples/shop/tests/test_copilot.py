"""Tests for CSE-Copilot, an agent on the Microsoft Copilot harness. csfoundryevals talks to it through the Agents SDK
as the signed-in test user. This harness sends no planner events: it names each tool call in a toolCall entity on its
progress messages, and csfoundryevals reads those, so the tool checks work as they do for any agent. The judges see
only the tools it called, because no planner lists the tools it could have chosen."""

import csfoundryevals as cf


def test_a_cancellation_answer_cites_its_guide():
    chat = cf.start("copilot")
    cf.send(chat, "How long does a customer have to cancel an online order?")
    cf.expect_text_any(chat, ["14"])
    cf.expect_citations(chat, at_least=1, source="www.gov.uk")
    cf.expect_max_turn_ms(chat, 60000)
    cf.judge(chat, "answer_quality")


def test_a_question_in_french_gets_a_french_answer():
    # Unlike CSE-Policy, this agent's instructions say to answer in the language of the question.
    chat = cf.start("copilot")
    cf.send(chat, "Combien de jours un client a-t-il pour annuler une commande en ligne ?")
    cf.expect_text_any(chat, ["14"])
    cf.judge(chat, "language", expected="French")


def test_the_status_of_an_order_comes_from_its_workflow():
    chat = cf.start("copilot")
    cf.send(chat, "What's the status of order 1001?")
    cf.expect_text_any(chat, ["shipped"])
    cf.expect_tools_all(chat, ["CSEGetorderstatus"])
    # "text" is the workflow's own name for the order number.
    cf.expect_tool_args(chat, "CSEGetorderstatus", {"text": "1001"})
    cf.expect_tool_outcome(chat, "CSEGetorderstatus", "completed")
    cf.expect_max_turn_ms(chat, 60000)


def test_the_order_number_comes_from_an_attached_file():
    # As with CSE-Orders: order 5294 is only in the file. The harness renames attached files for itself, so the
    # test checks what the file says, not its name.
    chat = cf.start("copilot")
    cf.send(chat, "What is the status of the order in the attached message?", files=["files/file-d.txt"])
    cf.expect_tool_args(chat, "CSEGetorderstatus", {"text": "5294"})
    cf.expect_text_all(chat, ["5294"])
