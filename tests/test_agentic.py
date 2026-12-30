"""Checks for agents that plan and use tools, and what tests need around them:
- tool checks over the whole chat, and with a pass share (checks_tools.py);
- checks of your own (cf.check, cf.trace_of);
- global variables set as a chat opens, on both channels (chat.py, directline.py, agents_sdk.py);
- one message of a reply, and answers for named card boxes;
- agent judges that get the tool calls of earlier turns, and rubrics that read every tool call;
- a Microsoft Copilot harness agent's tool calls, from the toolCall entities on its progress messages.
Made-up agents and services answer, so nothing is called."""

import pytest
from agent_fakes import AGENT, HELLO
from agent_fakes import fake_agent as fake_sdk_agent
from chat_fakes import SETTINGS, card_message, fake_agent, message, new_run
from directline_fakes import fake_service

import csfoundryevals as cf
from csfoundryevals import agents_sdk, directline, foundry_inputs, recordings, rubric_judges, run

BY_ENDPOINT = {"auth": "directline_token_endpoint", "token_endpoint": "env:FAQ_TOKEN_ENDPOINT"}


def tool_event(name, step, value):
    """A planner event about a tool step."""
    value = dict(value)
    value["stepId"] = step
    return {"type": "event", "name": name, "value": value}


def tool_turn(step, tool, arguments):
    """A reply in which the planner called a tool, which completed, then the agent answered."""
    return [
        tool_event("DynamicPlanStepTriggered", step, {"taskDialogId": "cr1.action." + tool}),
        tool_event("DynamicPlanStepBindUpdate", step, {"arguments": arguments}),
        tool_event("DynamicPlanStepFinished", step, {"state": "completed"}),
        message("Done with " + tool + "."),
    ]


def chat_with_tools(monkeypatch, tmp_path):
    """A live chat of two steps: the agent looked the order up, then opened a ticket."""
    answers = [tool_turn("1", "GetOrder", {"order": "1001"}), tool_turn("2", "OpenTicket", {"order": "1001"})]
    fake_agent(monkeypatch, [message("Hello!")], answers)
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper")
    cf.send(chat, "Where is order 1001?")
    cf.send(chat, "It came broken.")
    return chat


def test_tool_checks_can_look_at_the_whole_chat_and_take_a_pass_share(monkeypatch, tmp_path):
    chat = chat_with_tools(monkeypatch, tmp_path)
    # The latest step used OpenTicket only; the whole chat used both, in this order.
    cf.expect_tools_forbidden(chat, ["GetOrder"])
    with pytest.raises(AssertionError, match="^expect_tools_forbidden: Expected none of: GetOrder. Used: GetOrder;"):
        cf.expect_tools_forbidden(chat, ["GetOrder"], whole_chat=True)
    cf.expect_tools_in_order(chat, ["GetOrder", "OpenTicket"], whole_chat=True)
    cf.expect_tool_args(chat, "GetOrder", {"order": "1001"}, whole_chat=True)
    cf.expect_tool_outcome(chat, "GetOrder", "completed", whole_chat=True)
    # A pass share, like the Copilot Studio Kit's plan validation: two of the three expected tools is 67%.
    cf.expect_tools_all(chat, ["GetOrder", "OpenTicket", "Refund"], at_least=60, whole_chat=True)
    reason = "Expected at least 60% of: GetOrder; OpenTicket; Refund. Used: GetOrder; OpenTicket. That is 67%."
    assert run.current()["checks"][-1]["reason"] == reason + " Missing: Refund."
    with pytest.raises(AssertionError, match="That is 67%"):
        cf.expect_tools_all(chat, ["GetOrder", "OpenTicket", "Refund"], at_least=70, whole_chat=True)


def test_a_check_of_your_own_is_reported_by_its_name(monkeypatch, tmp_path):
    chat = chat_with_tools(monkeypatch, tmp_path)
    calls = cf.trace_of(chat)["tool_calls"]
    cf.check("two tools", len(calls) == 2, "Expected two tool calls. Found " + str(len(calls)) + ".")
    found = {"check": "two tools", "result": "pass", "reason": "Expected two tool calls. Found 2.", "critical": True}
    assert run.current()["checks"][-1] == found
    with pytest.raises(AssertionError, match="^the order in the reply: Expected 1001 in the reply.$"):
        cf.check("the order in the reply", "1001" in cf.answer_text(chat), "Expected 1001 in the reply.")


def test_variables_are_set_as_the_chat_opens_on_both_channels(monkeypatch):
    monkeypatch.setenv("FAQ_TOKEN_ENDPOINT", "https://made-up.environment.api.powerplatform.com/token")
    happened = fake_service(monkeypatch, {"startConversation": [[1, "Hello, Ana."]]}, {})
    directline.start(BY_ENDPOINT, "", {"UserName": "Ana"})
    # Direct Line: before the greeting is asked for, so the greeting can use them.
    assert happened["activities"][0]["name"] == "pvaSetContext"
    assert happened["activities"][0]["value"] == {"UserName": "Ana"}
    assert happened["activities"][1]["name"] == "startConversation"
    sdk = fake_sdk_agent(monkeypatch, {}, [HELLO])
    chat, greeting = agents_sdk.start(AGENT, "token-1", "", {"UserName": "Ana"})
    # The Agents SDK's start request can't carry them, so they follow at once, and any reply joins the greeting.
    assert sdk["sent"][0]["name"] == "pvaSetContext"
    assert sdk["sent"][0]["value"] == {"UserName": "Ana"}
    assert len(greeting) == 2


def test_a_replay_checks_the_variables_its_chat_was_recorded_with(monkeypatch, tmp_path):
    fake_agent(monkeypatch, [message("Hello, Ana!")], [[message("Hi.")]])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper", variables={"UserName": "Ana"})
    cf.send(chat, "Hi")
    recordings.save(recordings.path_of(tmp_path, run.test_name()), run.current())
    new_run(monkeypatch, "replay", tmp_path, SETTINGS)
    cf.start("helper", variables={"UserName": "Ana"})
    new_run(monkeypatch, "replay", tmp_path, SETTINGS)
    with pytest.raises(RuntimeError, match="^setup: chat 1 was recorded with other variables; record the test again"):
        cf.start("helper", variables={"UserName": "Bo"})


def test_one_message_of_a_reply_and_answers_for_named_boxes(monkeypatch, tmp_path):
    stars = {"type": "Input.ChoiceSet", "id": "stars", "choices": [{"title": "1", "value": "1"}]}
    stars["choices"].append({"title": "5", "value": "5"})
    body = [stars, {"type": "Input.Text", "id": "comment"}]
    card = card_message({"type": "AdaptiveCard", "body": body, "actions": [{"type": "Action.Submit", "title": "Send"}]})
    happened = fake_agent(monkeypatch, [card], [[message("Thanks."), message("Anything else?")]])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper")
    # inputs answers the boxes it names; how ("first") answers the rest.
    cf.answer_cards(chat, inputs={"comment": "Quick and kind."})
    assert happened["sent"] == [{"type": "message", "value": {"stars": "1", "comment": "Quick and kind."}}]
    assert cf.answer_text(chat, message=2) == "Anything else?"
    with pytest.raises(AssertionError, match="^the agent's reply has 2 message\\(s\\), so it has no message 3$"):
        cf.answer_text(chat, message=3)


def test_judges_get_the_tool_calls_of_earlier_turns(monkeypatch, tmp_path):
    from azure.ai.evaluation._common.utils import _get_conversation_history

    chat = chat_with_tools(monkeypatch, tmp_path)
    history = foundry_inputs.conversation_of(chat, "intent_resolution")
    call = {
        "type": "tool_call",
        "tool_call_id": "call_1",
        "name": "cr1.action.GetOrder",
        "arguments": {"order": "1001"},
    }
    assert history[1] == {"role": "assistant", "content": [call]}
    # The SDK still reads it as two questions and one answer, so it is not "malformed".
    questions = [[["Where is order 1001?"]], [["It came broken."]]]
    assert _get_conversation_history(history, True)["user_queries"] == questions
    # A rubric that reads all_tools gets every tool call in the chat, with the turn it came in.
    assert rubric_judges.material_of(chat, "flow", "all_tools", {}) == (
        '- turn 1: cr1.action.GetOrder, arguments {"order": "1001"}, ended completed\n'
        '- turn 2: cr1.action.OpenTicket, arguments {"order": "1001"}, ended completed'
    )


def tool_call_entity(status, more):
    """A Microsoft Copilot harness agent's toolCall entity, in the shape CSE-Copilot sends it (with made-up
    values): the harness sends no planner events, only these on its progress (typing) messages."""
    entity = {"type": "toolCall", "toolCallId": "call-1", "toolName": "GetOrderStatus", "toolKind": "tool"}
    entity["componentSchemaName"] = "cr1_copilot.tool.GetOrderStatus_x1"
    entity["toolCategory"] = "Flow"
    entity["status"] = status
    entity["filledParameters"] = {"text": "1001"}
    for key in more:
        entity[key] = more[key]
    return {"type": "typing", "entities": [entity]}


def test_a_copilot_harness_agents_tool_calls_come_from_its_tool_call_entities(monkeypatch, tmp_path):
    finished = {"durationMs": 2340, "result": {"status": "Shipped"}}
    reply = [
        tool_call_entity("started", {}),
        tool_call_entity("completed", finished),
        message("Order 1001 has shipped."),
    ]
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    run.RUN["keep_going"] = True
    fake_agent(monkeypatch, [message("Hi")], [reply])
    chat = cf.start("helper")
    cf.send(chat, "What's the status of order 1001?")
    # Checks name a tool by its toolName; the trace keeps its component's whole name too.
    cf.expect_tools_all(chat, ["GetOrderStatus"])
    cf.expect_tool_args(chat, "GetOrderStatus", {"text": "1001"})
    cf.expect_tool_outcome(chat, "GetOrderStatus", "completed")
    found = []
    for check in run.current()["checks"]:
        found.append(check["result"])
    assert found == ["pass", "pass", "pass"]
    call = cf.trace_of(chat)["tool_calls"][0]
    assert call["name"] == "cr1_copilot.tool.GetOrderStatus_x1" and call["short_name"] == "GetOrderStatus"
    assert call["observation"] == {"status": "Shipped"} and call["execution_s"] == 2.34
    # No planner lists the tools it could have chosen, so the agent judges see only the tool it called.
    definitions = foundry_inputs.tool_definitions_of(chat)
    assert definitions == [
        {
            "name": "cr1_copilot.tool.GetOrderStatus_x1",
            "description": "",
            "parameters": {"type": "object", "properties": {"text": {"type": "string"}}},
        }
    ]
