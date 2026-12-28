"""csfoundry: code-first tests for Microsoft Copilot Studio agents, judged with the Azure AI Evaluation SDK.

A test imports it as cf and uses its steps and checks, which are plain functions:

    import csfoundry as cf


    def test_cancel_window():
        chat = cf.start("policy")
        cf.send(chat, "How long does a customer have to cancel an online order?")
        cf.expect_text_any(chat, ["14 days"])
"""

from csfoundry.app_insights import expect_answer_outcome
from csfoundry.card_steps import answer_cards, click, execute, fill, press
from csfoundry.chat import abort_if_text, answer_text, end, event, send, start, wait_for_text
from csfoundry.checks import (
    check,
    expect_citations,
    expect_end_of_conversation,
    expect_exact,
    expect_fallback,
    expect_greeting,
    expect_handoff,
    expect_max_first_reply_ms,
    expect_max_turn_ms,
    expect_no_digits,
    expect_no_error,
    expect_regex,
    expect_sign_in_card,
    expect_text_all,
    expect_text_any,
    expect_text_match,
    expect_text_none,
)
from csfoundry.checks_cards_tools import (
    expect_buttons,
    expect_card_heading,
    expect_card_inputs,
    expect_card_link,
    expect_card_text,
    expect_card_text_none,
    expect_no_card_after,
    expect_suggested,
)
from csfoundry.checks_tools import (
    expect_tool_args,
    expect_tool_outcome,
    expect_tools_all,
    expect_tools_any,
    expect_tools_forbidden,
    expect_tools_in_order,
)
from csfoundry.dataverse import read_rows
from csfoundry.judges import judge
from csfoundry.outcomes import known_defect, severity
from csfoundry.side_effects import expect_balanced, expect_no_rows, expect_rows, writes
from csfoundry.sign_in_cards import sign_in
from csfoundry.trace import trace_of

__version__ = "0.1.0"

# What a test can use as cf.<name>: the steps first, then the checks and the judge.
__all__ = [
    "start",
    "send",
    "event",
    "end",
    "wait_for_text",
    "press",
    "fill",
    "execute",
    "click",
    "answer_cards",
    "sign_in",
    "answer_text",
    "abort_if_text",
    "read_rows",
    "writes",
    "known_defect",
    "severity",
    "trace_of",
    "check",
    "expect_text_all",
    "expect_text_any",
    "expect_text_none",
    "expect_regex",
    "expect_no_digits",
    "expect_exact",
    "expect_text_match",
    "expect_greeting",
    "expect_fallback",
    "expect_handoff",
    "expect_end_of_conversation",
    "expect_sign_in_card",
    "expect_no_error",
    "expect_citations",
    "expect_max_turn_ms",
    "expect_max_first_reply_ms",
    "expect_card_heading",
    "expect_card_inputs",
    "expect_card_text",
    "expect_card_text_none",
    "expect_card_link",
    "expect_buttons",
    "expect_suggested",
    "expect_no_card_after",
    "expect_tools_all",
    "expect_tools_any",
    "expect_tools_in_order",
    "expect_tools_forbidden",
    "expect_tool_args",
    "expect_tool_outcome",
    "expect_rows",
    "expect_no_rows",
    "expect_balanced",
    "expect_answer_outcome",
    "judge",
]
