"""Turn a chat into what a judge (an Azure AI Evaluation SDK evaluator) is given:
- query: what the test sent in its latest step; response: the agent's reply to it: its messages, each card as its
  JSON and the quick replies it offered (the checks read the messages only);
- context: the text of the sources the agent cited in that reply (for groundedness and retrieval);
- ground_truth: the expected answer the test gives;
- for the agent judges (messages): the chat as OpenAI-style messages. query is the agent's role and the
  conversation so far (without the greeting), ending with the latest question; response is the agent's tool
  calls, their results and its answer;
- tool_definitions: the tools the agent could use, from its planner, and any other tool it called;
- for document_retrieval: the documents the agent cited, in order, and the test's relevance label for each;
- for a whole chat: the SDK's conversation, each thing sent and the reply to it (whole_chat_of).
"""

import json

from csfoundry import attached_files, cards
from csfoundry.trace import SIGN_IN_CARDS, build_trace, with_line_breaks
from csfoundry.trace_tools import available_tools_of

# What a judge's inputs say when the reply lacks what the judge needs: the judge is then not applicable
# (judges.py notes it), which neither passes nor fails the test.
NOT_APPLICABLE = "n/a: "


def inputs_for(chat, name, needs, expected):
    """The inputs the judge called name needs (like ["query", "response"]), taken from the chat."""
    inputs = {}
    for need in needs:
        if need == "query":
            inputs["query"] = question_of(chat, name)
        elif need == "response":
            inputs["response"] = step_reply(chat)
        elif need == "context":
            inputs["context"] = context_of(chat, name)
        elif need == "ground_truth":
            inputs["ground_truth"] = expected
        elif need == "messages":
            inputs["query"] = conversation_of(chat, name)
            inputs["response"] = response_messages(chat, name)
        elif need == "tool_definitions":
            inputs["tool_definitions"] = tool_definitions_of(chat)
        elif need == "retrieval":
            inputs["retrieved_documents"] = retrieved_documents_of(chat, name)
            inputs["retrieval_ground_truth"] = labelled_documents(expected)
    return inputs


def said_in(turn):
    """What a turn sent: the message's text, or for a card, an event or a wait, the turn's note in brackets, so a
    judge reads it as something the person did, not something they typed. Attached files are named in brackets
    after the text."""
    sent = turn.get("sent") or {}
    if sent.get("text"):
        if sent.get("attachments"):
            return sent["text"] + " [attached " + attached_files.names_of(sent["attachments"]) + "]"
        return sent["text"]
    return "[" + turn["note"] + "]"


def question_of(chat, name):
    """What the test sent in its latest step."""
    if chat["step_start"] == 0:
        raise RuntimeError("setup: judge " + name + " needs something sent first; this chat has only its greeting")
    return said_in(chat["turns"][chat["step_start"]])


def reply_for_judges(replies):
    """What the agent showed in some replies, for a judge: its messages, each card in full as its JSON (the same
    details the Copilot Studio Kit's AI validation gets), and the quick replies it offered. Sign-in cards are left
    out: there is nothing in them to judge, and their address is a secret."""
    parts = []
    for activity in replies:
        if activity.get("type") != "message":
            continue
        if activity.get("text"):
            parts.append(with_line_breaks(activity["text"]).strip())
        for attachment in activity.get("attachments") or []:
            if attachment.get("contentType") not in SIGN_IN_CARDS:
                parts.append("[Card] " + json.dumps(attachment, ensure_ascii=False))
    titles = []
    for button in cards.quick_replies(replies):
        titles.append(str(button.get("title")))
    if len(titles) > 0:
        parts.append("Quick replies: " + ", ".join(titles))
    return "\n".join(parts)


def step_reply(chat):
    """What the agent showed in reply to the test's latest step, as plain text for a judge."""
    replies = []
    for turn in chat["turns"][chat["step_start"] :]:
        for activity in turn["replies"]:
            replies.append(activity)
    return reply_for_judges(replies)


def whole_chat_of(chat, name, needs):
    """The whole chat as the SDK's conversation, for a judge that scores every turn: each thing sent and the
    agent's reply to it, with the text that reply cites as its context when the judge needs one. The greeting is
    left out: the SDK wants each turn to start with the person."""
    citations = build_trace(chat["turns"])["citations"]
    messages = []
    for number in range(1, len(chat["turns"])):
        turn = chat["turns"][number]
        reply = reply_for_judges(turn["replies"])
        if reply == "":
            continue  # the agent said nothing, like after the chat's end
        if turn.get("sent") is None and len(messages) > 0:
            # A wait sends nothing: what came is more of the reply before it.
            messages[-1]["content"] = messages[-1]["content"] + "\n" + reply
            continue
        question = {"role": "user", "content": said_in(turn)}
        answer = {"role": "assistant", "content": reply}
        if "context" in needs:
            context = turn_context(citations, number, name, said_in(turn))
            # The SDK reads the sources from the reply, but retrieval judges no reply, so it reads them from the
            # question.
            if "response" in needs:
                answer["context"] = context
            else:
                question["context"] = context
        messages.append(question)
        messages.append(answer)
    if len(messages) == 0:
        raise RuntimeError(NOT_APPLICABLE + "the agent said nothing after its greeting, so there is no chat to judge")
    return {"messages": messages}


def said_by_person(inputs):
    """What the person said in each turn of a whole chat's inputs, in order."""
    said = []
    for message in inputs["conversation"]["messages"]:
        if message["role"] == "user":
            said.append(message["content"])
    return said


def turn_context(citations, number, name, question):
    """The text of the sources cited in one turn's reply, one source a paragraph."""
    parts = []
    for citation in citations:
        if citation["turn"] == number:
            parts.append(citation_text(citation))
    if len(parts) == 0:
        message = NOT_APPLICABLE + "the reply to '" + question + "' cites no sources"
        raise RuntimeError(message + ", so there is nothing to judge it against")
    return "\n\n".join(parts)


def citation_text(citation):
    """One cited source's name and text (its abstract when there is no text)."""
    text = citation["text"]
    if text == "":
        text = citation["abstract"]
    return (citation["name"] + ": " + text).strip(": ")


def step_citations(chat, name):
    """The citations in the agent's reply to the latest step. A reply without any fails the judge's test."""
    found = []
    for citation in build_trace(chat["turns"])["citations"]:
        if citation["turn"] >= chat["step_start"]:
            found.append(citation)
    if len(found) == 0:
        raise RuntimeError(
            NOT_APPLICABLE + "the agent's reply cites no sources, so there is nothing to judge it against"
        )
    return found


def context_of(chat, name):
    """The text of the sources the agent cited in its reply, one source a paragraph."""
    parts = []
    for citation in step_citations(chat, name):
        parts.append(citation_text(citation))
    return "\n\n".join(parts)


def retrieved_documents_of(chat, name):
    """The documents the agent cited, each once, in the order it cited them. Copilot Studio gives no retrieval
    scores, so the first document cited gets the highest score."""
    citations = step_citations(chat, name)
    documents = []
    names = []
    score = len(citations)
    for citation in citations:
        document_id = citation["name"]
        if document_id == "":
            document_id = citation["url"]
        if document_id not in names:
            documents.append({"document_id": document_id, "relevance_score": float(score)})
            names.append(document_id)
            score = score - 1
    return documents


def labelled_documents(expected):
    """The test's relevance labels, like {"Refund policy": 4}, as the retrieval judge wants them."""
    documents = []
    for document_id in expected:
        documents.append({"document_id": document_id, "query_relevance_label": expected[document_id]})
    return documents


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
    calls = build_trace(chat["turns"])["tool_calls"]
    for number in range(1, chat["step_start"]):
        turn = chat["turns"][number]
        messages.append(user_message(said_in(turn)))
        # The tools the agent used in an earlier turn come before its reply there, so the judge sees them too.
        for message in tool_messages(calls_in_turn(calls, number)):
            messages.append(message)
        reply = reply_for_judges(turn["replies"])
        if reply != "":
            messages.append(agent_message([{"type": "text", "text": reply}]))
    messages.append(user_message(question_of(chat, name)))
    return messages


def calls_in_turn(calls, number):
    """The tool calls the agent started in one turn, in order."""
    found = []
    for call in calls:
        if call["triggered_turn"] == number:
            found.append(call)
    return found


def tool_messages(calls):
    """Tool calls as messages in the OpenAI style: each call the agent made, then its result."""
    messages = []
    for call in calls:
        call_id = "call_" + str(call["order"])
        tool_call = {"type": "tool_call", "tool_call_id": call_id, "name": call["name"], "arguments": call["arguments"]}
        messages.append(agent_message([tool_call]))
        if call["observation"] is not None:
            result = {"type": "tool_result", "tool_result": call["observation"]}
            messages.append({"role": "tool", "tool_call_id": call_id, "content": [result]})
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
    messages = tool_messages(step_tool_calls(chat))
    if name == "tool_call_accuracy" and len(messages) == 0:
        raise RuntimeError(NOT_APPLICABLE + "the agent called no tool in its reply, so there is nothing to judge")
    messages.append(agent_message([{"type": "text", "text": step_reply(chat)}]))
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
