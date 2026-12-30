"""A whole chat as the SDK's conversation, for the judges that judge every turn (cf.judge(chat, name,
whole_chat=True)).

The SDK pairs each message of the person with the agent's next one, so the chat is first split into exchanges:
each thing the person sent, with the agent's whole reply to it. A wait sends nothing, and a sign-in only answers the
sign-in card, so what comes then is more of the reply to what was sent before it, even when nothing had come
before. A message the agent gave no reply to judge for (it said nothing, or sent only a sign-in card that was never
answered) can't be paired or judged, so it is left out, and the check's reason names it (unanswered_in).
"""

from csfoundryevals import foundry_inputs
from csfoundryevals.trace import build_trace


def exchanges_of(chat):
    """Each thing the person sent, after the greeting, as {"sent", "said", "reply", "turns"}: what was sent, what
    it says for a judge, the agent's whole reply to it, and the numbers of the turns that brought that reply."""
    exchanges = []
    for number in range(1, len(chat["turns"])):
        turn = chat["turns"][number]
        reply = foundry_inputs.reply_for_judges(turn["replies"])
        if (turn.get("sent") is None or foundry_inputs.is_sign_in(turn)) and len(exchanges) > 0:
            # A wait sends nothing, and a sign-in only answers the sign-in card: what came is more of the reply to
            # what was sent before it.
            last = exchanges[-1]
            last["turns"].append(number)
            if last["reply"] == "":
                last["reply"] = reply
            elif reply != "":
                last["reply"] = last["reply"] + "\n" + reply
            continue
        said = foundry_inputs.said_in(turn)
        exchanges.append({"sent": turn.get("sent"), "said": said, "reply": reply, "turns": [number]})
    return exchanges


def unanswered_in(chat):
    """What the person sent that the agent gave no reply to judge for (it said nothing, or sent only a sign-in
    card), in order. Ending the chat is left out: nothing answers that."""
    unanswered = []
    for exchange in exchanges_of(chat):
        sent = exchange["sent"]
        if exchange["reply"] == "" and sent is not None and sent.get("type") != "endOfConversation":
            unanswered.append(exchange["said"])
    return unanswered


def whole_chat_of(chat, name, needs):
    """The whole chat as the SDK's conversation, for a judge that scores every turn: each thing sent and the
    agent's reply to it, with the text that reply cites as its context when the judge needs one. The greeting is
    left out: the SDK wants each turn to start with the person."""
    citations = build_trace(chat["turns"])["citations"]
    messages = []
    for exchange in exchanges_of(chat):
        if exchange["reply"] == "":
            continue  # no reply to judge: unanswered_in names it
        question = {"role": "user", "content": exchange["said"]}
        answer = {"role": "assistant", "content": exchange["reply"]}
        if "context" in needs:
            context = exchange_context(citations, exchange)
            # The SDK reads the sources from the reply, but retrieval judges no reply, so it reads them from the
            # question.
            if "response" in needs:
                answer["context"] = context
            else:
                question["context"] = context
        messages.append(question)
        messages.append(answer)
    if len(messages) == 0:
        message = foundry_inputs.NOT_APPLICABLE + "the agent said nothing after its greeting"
        raise RuntimeError(message + ", so there is no chat to judge")
    return {"messages": messages}


def said_by_person(inputs):
    """What the person said in each turn of a whole chat's inputs, in order."""
    said = []
    for message in inputs["conversation"]["messages"]:
        if message["role"] == "user":
            said.append(message["content"])
    return said


def exchange_context(citations, exchange):
    """The text of the sources cited in an exchange's reply (a wait's reply too), one source a paragraph."""
    parts = []
    for citation in citations:
        if citation["turn"] in exchange["turns"]:
            parts.append(foundry_inputs.citation_text(citation))
    if len(parts) == 0:
        message = foundry_inputs.NOT_APPLICABLE + "the reply to '" + exchange["said"] + "' cites no sources"
        raise RuntimeError(message + ", so there is nothing to judge it against")
    return "\n\n".join(parts)
