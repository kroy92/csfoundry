"""Turn a chat into what a judge (an Azure AI Evaluation SDK evaluator) is given:
- query: what the test sent in its latest step; response: the agent's reply to it;
- context: the text of the sources the agent cited in that reply (for groundedness and retrieval);
- ground_truth: the expected answer the test gives;
- for the agent judges (messages): the chat as OpenAI-style messages. query is the agent's role and the
  conversation so far (without the greeting), ending with the latest question; response is the agent's tool
  calls, their results and its answer;
- tool_definitions: the tools the agent could use, from its planner, and any other tool it called.
"""

from csfoundry.chat import answer_text
from csfoundry.trace import build_trace, with_line_breaks
from csfoundry.trace_tools import available_tools_of


def inputs_for(chat, name, needs, expected):
    """The inputs the judge called name needs (like ["query", "response"]), taken from the chat."""
    inputs = {}
    for need in needs:
        if need == "query":
            inputs["query"] = question_of(chat, name)
        elif need == "response":
            inputs["response"] = answer_text(chat)
        elif need == "context":
            inputs["context"] = context_of(chat, name)
        elif need == "ground_truth":
            inputs["ground_truth"] = expected
        elif need == "messages":
            inputs["query"] = conversation_of(chat, name)
            inputs["response"] = response_messages(chat, name)
        elif need == "tool_definitions":
            inputs["tool_definitions"] = tool_definitions_of(chat)
    return inputs


def said_in(turn):
    """What a turn sent: the message's text, or for a card, an event or a wait, the turn's note."""
    sent = turn.get("sent") or {}
    if sent.get("text"):
        return sent["text"]
    return turn["note"]


def question_of(chat, name):
    """What the test sent in its latest step."""
    if chat["step_start"] == 0:
        raise RuntimeError("setup: judge " + name + " needs something sent first; this chat has only its greeting")
    return said_in(chat["turns"][chat["step_start"]])


def replies_text(replies):
    """The text of the agent's messages in some replies, one message per line."""
    texts = []
    for activity in replies:
        if activity.get("type") == "message" and activity.get("text"):
            texts.append(with_line_breaks(activity["text"]).strip())
    return "\n".join(texts)


def context_of(chat, name):
    """The text of the sources the agent cited in its reply, one source a paragraph."""
    parts = []
    for citation in build_trace(chat["turns"])["citations"]:
        if citation["turn"] < chat["step_start"]:
            continue
        text = citation["text"]
        if text == "":
            text = citation["abstract"]
        parts.append((citation["name"] + ": " + text).strip(": "))
    if len(parts) == 0:
        raise AssertionError(
            "judge " + name + ": the agent's reply cites no sources, so there is nothing to judge it against"
        )
    return "\n\n".join(parts)


def user_message(text):
    """A message from the person, in the OpenAI style."""
    return {"role": "user", "content": [{"type": "text", "text": text}]}


def agent_message(content):
    """A message from the agent, in the OpenAI style, with a list of content items."""
    return {"role": "assistant", "content": content}


def conversation_of(chat, name):
    """The chat before the latest step as messages (the agent's role, then each thing sent and its reply),
    ending with the latest question."""
    messages = []
    # The agent's role (its settings) stands in for its instructions, which task adherence judges against.
    if chat["agent"].get("role"):
        messages.append({"role": "system", "content": chat["agent"]["role"]})
    # The greeting is left out: the SDK pairs each thing the person said with the agent's reply to it, so the
    # history must start with the person (a greeting first makes it "malformed", and the judge then sees raw text
    # and no tool calls).
    for turn in chat["turns"][1 : chat["step_start"]]:
        messages.append(user_message(said_in(turn)))
        reply = replies_text(turn["replies"])
        if reply != "":
            messages.append(agent_message([{"type": "text", "text": reply}]))
    messages.append(user_message(question_of(chat, name)))
    return messages


def step_tool_calls(chat):
    """The tool calls the agent started in the latest step, in order."""
    calls = []
    for call in build_trace(chat["turns"])["tool_calls"]:
        if call["triggered_turn"] >= chat["step_start"]:
            calls.append(call)
    return calls


def response_messages(chat, name):
    """The agent's reply to the latest step as messages: each tool call and its result, then the answer."""
    messages = []
    for call in step_tool_calls(chat):
        call_id = "call_" + str(call["order"])
        tool_call = {"type": "tool_call", "tool_call_id": call_id, "name": call["name"], "arguments": call["arguments"]}
        messages.append(agent_message([tool_call]))
        if call["observation"] is not None:
            result = {"type": "tool_result", "tool_result": call["observation"]}
            messages.append({"role": "tool", "tool_call_id": call_id, "content": [result]})
    if name == "tool_call_accuracy" and len(messages) == 0:
        raise AssertionError(
            "judge tool_call_accuracy: the agent called no tool in its reply, so there is nothing to judge"
        )
    messages.append(agent_message([{"type": "text", "text": answer_text(chat)}]))
    return messages


def tool_definitions_of(chat):
    """The tools the agent could use, and any tool it called that they leave out. Each one lists the names of
    the arguments it was called with, so the judge sees what each tool takes."""
    definitions = {}
    for tool in available_tools_of(chat["turns"]):
        definitions[tool["name"]] = {"name": tool["name"], "description": tool["description"]}
        definitions[tool["name"]]["parameters"] = {"type": "object", "properties": {}}
    for call in build_trace(chat["turns"])["tool_calls"]:
        if call["name"] not in definitions:
            definitions[call["name"]] = {"name": call["name"], "description": ""}
            definitions[call["name"]]["parameters"] = {"type": "object", "properties": {}}
        for argument in call["arguments"]:
            definitions[call["name"]]["parameters"]["properties"][argument] = {"type": "string"}
    return list(definitions.values())
