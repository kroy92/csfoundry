"""What a judge is given, and how a whole chat is graded: each card the agent showed as its JSON, a
whole chat as the SDK's conversation (read back with the SDK's own code), and a chat that passes only when every
turn passes. Made-up judges stand in for the SDK's evaluators, so no judge is ever called."""

import json

import pytest
from azure.ai.evaluation import GroundednessEvaluator, RelevanceEvaluator, RetrievalEvaluator
from chat_fakes import card_message, fake_agent, made_chat, message, new_run
from judge_fakes import ANSWER, answered_chat, fake_judges, judged_project, scored

import csfoundry as cf
from csfoundry import foundry_inputs, masking, recordings, run
from csfoundry.chat import answer_text

CARD = {
    "type": "AdaptiveCard",
    "body": [
        {"type": "TextBlock", "text": "Book a demo"},
        {"type": "FactSet", "facts": [{"title": "Length", "value": "30 minutes"}]},
        {"type": "Input.Text", "id": "name", "label": "Your name"},
        {"type": "Input.ChoiceSet", "id": "slot", "choices": [{"title": "Morning"}, {"title": "Afternoon"}]},
    ],
    "actions": [{"type": "Action.Submit", "title": "Book"}],
}
HERO = {"title": "Our offices", "text": "Pick one", "buttons": [{"type": "imBack", "title": "London"}]}
QUICK_REPLIES = {"actions": [{"type": "imBack", "title": "Yes"}, {"type": "imBack", "title": "No"}]}
# Only to make the SDK's evaluators, whose own code reads the conversation here. Nothing is called.
MODEL = {"azure_endpoint": "https://judge.example.com", "azure_deployment": "made-up", "api_key": "made-up"}


def test_a_judge_gets_each_card_in_full_as_its_json():
    # The same details the Copilot Studio Kit's AI validation gets: the whole card, as the agent sent it.
    form = card_message(CARD)
    form["text"] = "Please fill in the form."
    offices = {"type": "message", "attachments": [{"contentType": "application/vnd.microsoft.card.hero"}]}
    offices["attachments"][0]["content"] = HERO
    more = {"type": "message", "text": "Anything else?", "suggestedActions": QUICK_REPLIES}
    # A sign-in card is left out: there is nothing in it to judge, and its address is a secret.
    sign_in = {"type": "message", "attachments": [{"contentType": "application/vnd.microsoft.card.oauth"}]}
    sign_in["attachments"][0]["content"] = {"text": "Sign in", "tokenPostResource": {"sasUrl": "made-up"}}
    replies = [{"type": "typing"}, form, offices, sign_in, more]
    hero = '{"contentType": "application/vnd.microsoft.card.hero", "content": {"title": "Our offices", '
    hero = hero + '"text": "Pick one", "buttons": [{"type": "imBack", "title": "London"}]}}'
    shown = [
        "Please fill in the form.",
        "[Card] " + json.dumps(form["attachments"][0]),
        "[Card] " + hero,
        "Anything else?",
        "Quick replies: Yes, No",
    ]
    chat = made_chat([replies], 0)
    response = foundry_inputs.inputs_for(chat, "fluency", ["response"], None)["response"]
    assert response == "\n".join(shown)
    assert '{"type": "Input.Text", "id": "name", "label": "Your name"}' in response
    assert "sasUrl" not in response
    # The checks still read only the agent's messages.
    assert answer_text(chat) == "Please fill in the form.\nAnything else?"


def test_a_whole_chat_is_given_turn_by_turn_as_the_sdk_reads_it():
    turns = [
        {"note": "open a new chat", "sent": None, "replies": [message("Hello!")]},
        {"note": "type 'Hi'", "sent": {"type": "message", "text": "Hi"}, "replies": [message("How can I help?")]},
        {
            "note": "fill in name 'Test User' and press 'Book'",
            "sent": {"type": "message", "value": {"name": "Test User"}},
            "replies": [message("Booked.")],
        },
        {"note": "wait for 'Anything'", "sent": None, "replies": [message("Anything else?")]},
        {"note": "end the chat", "sent": {"type": "endOfConversation"}, "replies": []},
    ]
    chat = {"agent": {}, "turns": turns, "step_start": 4}
    conversation = foundry_inputs.whole_chat_of(chat, "relevance", ["query", "response"])
    # No greeting. A card step is its note in brackets (something the person did, not typed), what a wait brought
    # is more of the reply before it, and a step the agent said nothing to is left out.
    assert conversation["messages"] == [
        {"role": "user", "content": "Hi"},
        {"role": "assistant", "content": "How can I help?"},
        {"role": "user", "content": "[fill in name 'Test User' and press 'Book']"},
        {"role": "assistant", "content": "Booked.\nAnything else?"},
    ]
    assert RelevanceEvaluator(MODEL)._convert_kwargs_to_eval_input(conversation=conversation) == [
        {"query": "Hi", "response": "How can I help?"},
        {"query": "[fill in name 'Test User' and press 'Book']", "response": "Booked.\nAnything else?"},
    ]


def test_each_turn_is_judged_against_the_sources_its_reply_cites():
    turns = [
        {"note": "open a new chat", "sent": None, "replies": [message("Hello!")]},
        {"note": "", "sent": {"type": "message", "text": "How long can I cancel?"}, "replies": [ANSWER]},
    ]
    chat = {"agent": {}, "turns": turns, "step_start": 1}
    conversation = foundry_inputs.whole_chat_of(chat, "groundedness", ["query", "response", "context"])
    turns_read = GroundednessEvaluator(MODEL)._convert_kwargs_to_eval_input(conversation=conversation)
    assert turns_read[0]["context"] == "{'response_context': 'Rights: You have 14 days to cancel.'}"
    # retrieval judges no reply, so the SDK reads the sources from the question.
    conversation = foundry_inputs.whole_chat_of(chat, "retrieval", ["query", "context"])
    turns_read = RetrievalEvaluator(MODEL)._convert_kwargs_to_eval_input(conversation=conversation)
    assert turns_read[0]["context"] == "{'query_context': 'Rights: You have 14 days to cancel.'}"
    turns.append({"note": "", "sent": {"type": "message", "text": "Thanks"}, "replies": [message("Welcome.")]})
    with pytest.raises(AssertionError, match="^judge groundedness: the reply to 'Thanks' cites no sources"):
        foundry_inputs.whole_chat_of(chat, "groundedness", ["query", "response", "context"])


def two_questions(monkeypatch, tmp_path, mode):
    """A chat of two questions and their answers, in a live or replayed run."""
    fake_agent(monkeypatch, [message("Hello!")], [[message("You have 14 days.")], [message("Returns: 60 days.")]])
    new_run(monkeypatch, mode, tmp_path, judged_project())
    chat = cf.start("helper")
    cf.send(chat, "How long can I cancel?")
    cf.send(chat, "And returns?")
    return chat


def test_a_whole_chat_passes_only_when_every_turn_passes(monkeypatch, tmp_path):
    per_turn = {
        "relevance": [5.0, 2.0],
        "relevance_result": ["pass", "fail"],
        "relevance_reason": ["On topic.", "Answers something else."],
        "relevance_threshold": [3, 3],
    }
    # As the SDK gives it back: the average score, the last turn's verdict and reason, and each turn's values.
    result = {"relevance": 3.5, "relevance_result": "fail", "relevance_reason": "Answers something else."}
    result["relevance_threshold"] = 3.0
    result["evaluation_per_turn"] = per_turn
    asked = fake_judges(monkeypatch, [result])
    chat = two_questions(monkeypatch, tmp_path, "live")
    with pytest.raises(AssertionError) as failure:
        cf.judge(chat, "relevance", whole_chat=True)
    turns = "Turns: 'How long can I cancel?' 5.0, 'And returns?' 2.0"
    assert (
        str(failure.value)
        == "judge relevance: " + turns + " (threshold 3). Failed 'And returns?': Answers something else."
    )
    assert asked[0][1]["conversation"]["messages"][3] == {"role": "assistant", "content": "Returns: 60 days."}
    assert run.RUN["judge_calls"] == 2  # the judge model is called once for each turn
    with pytest.raises(RuntimeError, match="^budget: the judge's 2 calls for this run are used up"):
        cf.judge(chat, "relevance", whole_chat=True)
    recordings.save(recordings.path_of(tmp_path, run.test_name()), run.current())

    # A replay can try a new threshold on each turn's saved score, with no new judge call.
    chat = two_questions(monkeypatch, tmp_path, "replay")
    cf.judge(chat, "relevance", threshold=2, whole_chat=True)
    assert run.current()["checks"][-1]["reason"] == turns + " (threshold 2)."
    chat = two_questions(monkeypatch, tmp_path, "replay")
    message_start = "^setup: judge call 1 judges the latest reply, but the recording judged the whole chat"
    with pytest.raises(RuntimeError, match=message_start + "; judge the test again with pytest --rejudge --record"):
        cf.judge(chat, "relevance")


def test_a_harm_judge_scores_the_whole_chat_once(monkeypatch, tmp_path):
    # On the SDK's older route the safety service reads the whole chat in one call, so it gives one score.
    violence = scored("violence", 0.0, "pass", "Nothing violent in the chat.")
    violence["evaluation_per_turn"] = {"violence_score": [0.0], "violence_reason": ["Nothing violent in the chat."]}
    asked = fake_judges(monkeypatch, [violence, scored("coherence", 4.0, "pass", "Clear.")])
    chat = two_questions(monkeypatch, tmp_path, "live")
    cf.judge(chat, "violence", whole_chat=True)
    assert run.current()["checks"][-1]["reason"] == "Score 0.0 (threshold 3). Nothing violent in the chat."
    assert len(asked[0][1]["conversation"]["messages"]) == 4
    assert run.RUN["judge_calls"] == 1
    with pytest.raises(RuntimeError, match="^setup: judge similarity judges one reply, not a whole chat; the judges"):
        cf.judge(chat, "similarity", expected="14 days", whole_chat=True)

    # A chat of one turn gives the SDK one turn, and its result is graded like one reply's.
    chat = answered_chat(monkeypatch, tmp_path, "live")
    cf.judge(chat, "coherence", whole_chat=True)
    assert run.current()["checks"][-1]["reason"] == "Score 4.0 (threshold 3). Clear."


def test_a_judge_is_given_the_chat_masked(monkeypatch, tmp_path):
    # Like a sign-in code typed into the chat: a judge doesn't need it, so it never sees it.
    asked = fake_judges(monkeypatch, [scored("coherence", 4.0, "pass", "Clear.")])
    fake_agent(monkeypatch, [message("Hello!")], [[message("Type the code.")], [message("You're signed in.")]])
    new_run(monkeypatch, "live", tmp_path, judged_project())
    monkeypatch.setattr(masking, "HIDDEN_VALUES", [])
    chat = cf.start("helper")
    cf.send(chat, "Sign me in")
    masking.hide("246810", "<validation code>")
    cf.send(chat, "246810")
    cf.judge(chat, "coherence", whole_chat=True)
    assert asked[0][1]["conversation"]["messages"][2] == {"role": "user", "content": "<validation code>"}
