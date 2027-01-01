"""What a judge is given, and how a whole chat is graded: each card the agent showed as its JSON, a
whole chat as the SDK's conversation (read back with the SDK's own code), and a chat that passes only when every
turn passes. The chats are made up in the shapes any agent can give: a reply that comes in a later wait, a step
with no reply to judge, turns that can't be judged. Made-up judges stand in for the SDK's evaluators, so no judge
is ever called."""

import json

import pytest
from azure.ai.evaluation import GroundednessEvaluator, RelevanceEvaluator, RetrievalEvaluator
from chat_fakes import card_message, fake_agent, made_chat, message, new_run
from judge_fakes import ANSWER, answered_chat, fake_judges, judged_project, scored

import csfoundryevals as cf
from csfoundryevals import foundry_inputs, masking, recordings, run, verdicts, whole_chats
from csfoundryevals.chat import answer_text
from csfoundryevals.trace import SIGN_IN_NOTES, build_trace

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


def test_empty_card_steps_leave_the_transcript_but_no_step_reply(monkeypatch, tmp_path):
    from csfoundryevals import judge_records

    chat = answered_chat(monkeypatch, tmp_path, "live")
    assert "14 days" in answer_text(chat)
    cf.answer_cards(chat, stop_when_text="14 days")
    assert answer_text(chat) == ""
    assert judge_records.position_of(chat, True, None)["first_turn"] == 1
    for rubric in [{"kind": "steps", "reads": ["chat"]}, {"kind": "content_safety"}]:
        assert judge_records.position_of(chat, False, rubric)["first_turn"] == 0
    assert cf.judge(chat, "relevance") is None
    assert run.current()["checks"][-1]["result"] == "n/a"
    assert not run.current()["judged"]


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
    conversation = whole_chats.whole_chat_of(chat, "relevance", ["query", "response"])
    # No greeting. A card step is its note in brackets (something the person did, not typed), what a wait brought
    # is more of the reply before it, and ending the chat, which nothing answers, is left out without a word.
    assert whole_chats.unanswered_in(chat) == []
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
    conversation = whole_chats.whole_chat_of(chat, "groundedness", ["query", "response", "context"])
    turns_read = GroundednessEvaluator(MODEL)._convert_kwargs_to_eval_input(conversation=conversation)
    assert turns_read[0]["context"] == "{'response_context': 'Rights: You have 14 days to cancel.'}"
    # retrieval judges no reply, so the SDK reads the sources from the question.
    conversation = whole_chats.whole_chat_of(chat, "retrieval", ["query", "context"])
    turns_read = RetrievalEvaluator(MODEL)._convert_kwargs_to_eval_input(conversation=conversation)
    assert turns_read[0]["context"] == "{'query_context': 'Rights: You have 14 days to cancel.'}"
    turns.append({"note": "", "sent": {"type": "message", "text": "Thanks"}, "replies": [message("Welcome.")]})
    with pytest.raises(RuntimeError, match="^n/a: the reply to 'Thanks' cites no sources"):
        whole_chats.whole_chat_of(chat, "groundedness", ["query", "response", "context"])


def test_a_reply_that_comes_in_a_later_wait_belongs_to_what_was_sent_before_it():
    turns = [
        {"note": "open a new chat", "sent": None, "replies": [message("Hello!")]},
        {"note": "type 'Hi'", "sent": {"type": "message", "text": "Hi"}, "replies": [message("How can I help?")]},
        # A slow agent: only an event came in time, and its answer came in the wait after it.
        {
            "note": "type 'How long can I cancel?'",
            "sent": {"type": "message", "text": "How long can I cancel?"},
            "replies": [{"type": "event", "name": "Thinking"}],
        },
        {"note": "wait for '14 days'", "sent": None, "replies": [ANSWER]},
    ]
    chat = {"agent": {}, "turns": turns, "step_start": 3}
    conversation = whole_chats.whole_chat_of(chat, "relevance", ["query", "response"])
    assert conversation["messages"] == [
        {"role": "user", "content": "Hi"},
        {"role": "assistant", "content": "How can I help?"},
        {"role": "user", "content": "How long can I cancel?"},
        {"role": "assistant", "content": "You can cancel within 14 days [1]."},
    ]
    # The sources it cites in the wait are that reply's sources, and nothing went unanswered.
    exchange = whole_chats.exchanges_of(chat)[1]
    assert exchange["turns"] == [2, 3]
    citations = build_trace(turns)["citations"]
    assert whole_chats.exchange_context(citations, exchange) == "Rights: You have 14 days to cancel."
    assert whole_chats.unanswered_in(chat) == []


def test_one_reply_and_the_whole_chat_agree_after_sign_in_and_a_wait():
    turns = [
        {"note": "open a new chat", "sent": None, "replies": []},
        {"note": "", "sent": {"text": "Can I cancel?"}, "replies": [SIGN_IN_CARD]},
        {"note": SIGN_IN_NOTES["sso"], "sent": {"type": "invoke"}, "replies": [message("Checking.")]},
        {"note": "wait for '14 days'", "sent": None, "replies": [ANSWER]},
    ]
    chat = {"agent": {}, "turns": turns, "step_start": 3}
    exchange = whole_chats.exchanges_of(chat)[0]
    assert exchange["turns"] == [1, 2, 3]
    assert foundry_inputs.question_of(chat, "relevance") == exchange["said"] == "Can I cancel?"
    assert foundry_inputs.step_reply(chat) == exchange["reply"] == "Checking.\n" + ANSWER["text"]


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


SIGN_IN_CARD = {"type": "message", "attachments": [{"contentType": "application/vnd.microsoft.card.oauth"}]}
ON_TOPIC = {"relevance": [5.0], "relevance_result": ["pass"], "relevance_reason": ["On topic."]}
ON_TOPIC["relevance_threshold"] = [3]


def test_a_message_with_no_reply_to_judge_is_left_out_and_named(monkeypatch, tmp_path):
    result = {"relevance": 5.0, "relevance_result": "pass", "relevance_reason": "On topic.", "relevance_threshold": 3}
    result["evaluation_per_turn"] = ON_TOPIC
    asked = fake_judges(monkeypatch, [result])
    fake_agent(monkeypatch, [message("Hello!")], [[message("You have 14 days.")], [], [SIGN_IN_CARD], []])
    new_run(monkeypatch, "live", tmp_path, judged_project())
    chat = cf.start("helper")
    cf.send(chat, "How long can I cancel?")
    cf.send(chat, "And returns?")  # the agent says nothing
    cf.send(chat, "Show my orders")  # only a sign-in card, which is never judged
    cf.end(chat)  # nothing answers the end of a chat
    graded = cf.judge(chat, "relevance", whole_chat=True)
    # The SDK pairs each message with the next reply, so only whole pairs are sent; the reason names the rest.
    assert len(asked[0][1]["conversation"]["messages"]) == 2
    turns = "Turns: 'How long can I cancel?' 5.0 (threshold 3)."
    assert run.current()["checks"][-1]["reason"] == turns + " No reply to judge for: 'And returns?', 'Show my orders'."
    assert graded["relevance_result"] == "pass"


def test_a_judge_of_one_reply_fails_when_there_is_no_reply_to_judge(monkeypatch, tmp_path):
    asked = fake_judges(monkeypatch, [scored("similarity", 1.0, "fail", "Nothing like the expected answer.")])
    fake_agent(monkeypatch, [message("Hello!")], [[SIGN_IN_CARD]])
    new_run(monkeypatch, "live", tmp_path, judged_project())
    run.RUN["keep_going"] = True
    chat = cf.start("helper")
    cf.send(chat, "Show my orders")
    # The SDK refuses an empty reply for these judges, so a rule fails them, calling nothing.
    for name in ["relevance", "coherence", "fluency"]:
        assert cf.judge(chat, name) is None
        failed = {"check": "judge " + name, "result": "fail", "reason": "The agent sent no reply to judge."}
        failed["critical"] = True
        assert run.current()["checks"][-1] == failed
    assert asked == []
    assert run.RUN["judge_calls"] == 0
    # groundedness needs the sources the reply cites, so it can't apply; similarity judges a missing reply itself.
    assert cf.judge(chat, "groundedness") is None
    assert run.current()["checks"][-1]["result"] == "n/a"
    cf.judge(chat, "similarity", expected="Your orders are on their way.")
    assert len(asked) == 1


def test_a_whole_chat_where_no_turn_could_be_judged_is_not_applicable(monkeypatch, tmp_path):
    # As the SDK gives back a turn it skips: no score, the verdict not_applicable, and no tokens.
    skipped = "Not applicable: Intermediate response."
    per_turn = {"relevance": [None, None], "relevance_result": ["not_applicable", "not_applicable"]}
    per_turn["relevance_reason"] = [skipped, skipped]
    per_turn["relevance_threshold"] = [3, 3]
    per_turn["relevance_properties"] = [None, None]
    result = {"relevance_result": "not_applicable", "relevance_reason": skipped, "evaluation_per_turn": per_turn}
    fake_judges(monkeypatch, [result])
    chat = two_questions(monkeypatch, tmp_path, "live")
    assert cf.judge(chat, "relevance", whole_chat=True)["relevance_result"] == "not_applicable"
    turns = "Turns: 'How long can I cancel?' n/a, 'And returns?' n/a (threshold 3). No turn could be judged."
    reasons = " Not judged 'How long can I cancel?': " + skipped + " Not judged 'And returns?': " + skipped
    assert run.current()["checks"][-1] == {
        "check": "judge relevance",
        "result": "n/a",
        "reason": turns + reasons,
        "critical": False,
    }
    assert run.RUN["judge_tokens"] == 0


def test_the_chat_verdict_is_given_back_and_every_turn_counts(monkeypatch, tmp_path):
    per_turn = {"relevance": [2.0, 5.0], "relevance_result": ["fail", "pass"], "relevance_threshold": [3, 3]}
    per_turn["relevance_reason"] = ["Answers something else.", "On topic."]
    per_turn["relevance_properties"] = [{"total_tokens": 1943}, {"total_tokens": 1945}]
    # As the SDK gives it back: the last turn's verdict and properties at the top, each turn's in evaluation_per_turn.
    result = {"relevance": 3.5, "relevance_result": "pass", "relevance_reason": "On topic.", "relevance_threshold": 3}
    result["relevance_properties"] = {"total_tokens": 1945}
    result["evaluation_per_turn"] = per_turn
    fake_judges(monkeypatch, [result])
    chat = two_questions(monkeypatch, tmp_path, "live")
    run.RUN["keep_going"] = True
    assert cf.judge(chat, "relevance", whole_chat=True)["relevance_result"] == "fail"
    assert run.current()["checks"][-1]["result"] == "fail"
    assert result["relevance_result"] == "pass"  # the judge's own result, which the recording keeps, stays as it was
    assert run.RUN["judge_tokens"] == 1943 + 1945
    # A safety judge's turns keep their totals, and at the top is their average.
    harm = {"violence_total_tokens": 300, "evaluation_per_turn": {"violence_total_tokens": [200, 400]}}
    assert verdicts.tokens_of("violence", harm) == 600

    # Verdicts for another number of turns than were sent (another SDK version, or an old recording) would grade
    # the wrong turns, so they stop the test.
    fake_judges(monkeypatch, [{"relevance_result": "pass", "evaluation_per_turn": ON_TOPIC}])
    chat = two_questions(monkeypatch, tmp_path, "live")
    problem = "^judge: relevance's turn verdicts don't match the chat's turns \\(verdicts: 1, turns: 2\\)"
    with pytest.raises(RuntimeError, match=problem + "; judge the test again with pytest --rejudge --record$"):
        cf.judge(chat, "relevance", whole_chat=True)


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
