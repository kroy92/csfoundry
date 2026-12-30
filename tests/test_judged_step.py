"""Which step a judge looks at (foundry_inputs.judged_start): the test's latest step, or, when that step answered a
sign-in card (cf.sign_in), the step that asked for the sign-in, since the agent's answer after a sign-in answers
what was sent before the card. Made-up chats in each of the three ways csfoundryevals signs in, so nothing is called."""

from chat_fakes import message

from csfoundryevals import foundry_inputs, rubric_judges, whole_chats
from csfoundryevals.trace import SIGN_IN_NOTES

SIGN_IN_CARD = {"type": "message", "attachments": [{"contentType": "application/vnd.microsoft.card.oauth"}]}
CITATION = {"type": "https://schema.org/Message", "@type": "Message", "@context": "https://schema.org"}
CITATION["citation"] = [{"position": 1, "appearance": {"name": "Orders", "abstract": "Order 1001 was sent."}}]
ANSWER = {"type": "message", "text": "Order 1001 was sent [1].", "entities": [CITATION]}


def signed_in_chat(how):
    """A chat whose agent asked for a sign-in before it answered, signed in the way how says (sso, token_post or
    manual, as an agent's sign_in setting says). Its latest step is the sign-in."""
    sent = {"type": "invoke", "name": "signin/tokenExchange", "value": {}}
    if how == "token_post":
        sent = None  # the token goes to the card's own address, and the answer is read without sending
    if how == "manual":
        sent = {"type": "message", "text": "<validation code>"}
    question = {"type": "message", "text": "Where is my order?"}
    turns = [
        {"note": "open a new chat", "sent": None, "replies": [message("Hello!")]},
        {"note": "type 'Hi'", "sent": {"type": "message", "text": "Hi"}, "replies": [message("How can I help?")]},
        {"note": "type 'Where is my order?'", "sent": question, "replies": [message("Please sign in."), SIGN_IN_CARD]},
        {"note": SIGN_IN_NOTES[how], "sent": sent, "replies": [ANSWER]},
    ]
    return {"agent": {}, "turns": turns, "step_start": 3}


def test_after_a_sign_in_a_judge_looks_at_the_step_that_asked_for_it():
    for how in ["sso", "token_post", "manual"]:
        chat = signed_in_chat(how)
        assert foundry_inputs.judged_start(chat) == 2
        assert foundry_inputs.question_of(chat, "relevance") == "Where is my order?"
        # The sign-in card is never judged; the answer and the sources it cites are.
        assert foundry_inputs.step_reply(chat) == "Please sign in.\nOrder 1001 was sent [1]."
        assert foundry_inputs.context_of(chat, "groundedness") == "Orders: Order 1001 was sent."
        assert rubric_judges.sources_text(chat) == "[1] Orders: Order 1001 was sent."
        # The agent judges get the chat before that step, then its question.
        history = foundry_inputs.conversation_of(chat, "intent_resolution")
        assert len(history) == 3
        assert history[-1] == foundry_inputs.user_message("Where is my order?")
        # A whole chat pairs the answer with the question, and nothing is left unanswered.
        conversation = whole_chats.whole_chat_of(chat, "relevance", ["query", "response"])
        assert conversation["messages"][2:] == [
            {"role": "user", "content": "Where is my order?"},
            {"role": "assistant", "content": "Please sign in.\nOrder 1001 was sent [1]."},
        ]
        assert whole_chats.unanswered_in(chat) == []


def test_a_sign_in_the_greeting_asked_for_is_judged_as_its_own_step():
    # Like CSE-Secure, whose greeting is a sign-in card: nothing was sent before it, so the step stays the sign-in.
    sso = {"type": "invoke", "name": "signin/tokenExchange", "value": {}}
    turns = [
        {"note": "open a new chat", "sent": None, "replies": [SIGN_IN_CARD]},
        {"note": SIGN_IN_NOTES["sso"], "sent": sso, "replies": [message("How can I help?")]},
    ]
    chat = {"agent": {}, "turns": turns, "step_start": 1}
    assert foundry_inputs.judged_start(chat) == 1
    assert foundry_inputs.question_of(chat, "relevance") == "[sign in with SSO]"
    assert foundry_inputs.step_reply(chat) == "How can I help?"
    # Any other step is judged as it is.
    turns.append({"note": "type 'Thanks'", "sent": {"type": "message", "text": "Thanks"}, "replies": [message("Bye.")]})
    chat["step_start"] = 2
    assert foundry_inputs.judged_start(chat) == 2
    assert foundry_inputs.question_of(chat, "relevance") == "Thanks"
