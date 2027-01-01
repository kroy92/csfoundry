"""The judges (judges.py) and what they are given (foundry_inputs.py). Made-up evaluators stand in for the Azure
AI Evaluation SDK's, so no judge model, safety service or download is ever called. Only document_retrieval runs
for real: it is plain maths."""

import inspect
import json
from types import SimpleNamespace

import azure.ai.evaluation as evaluation
import pytest
from azure.core.exceptions import ClientAuthenticationError
from chat_fakes import fake_agent, message, new_run
from judge_fakes import ANSWER, CITATION, JUDGE, answered_chat, fake_judges, judged_project, scored

import csfoundryevals as cf
from csfoundryevals import foundry_inputs, judges, masking, recordings, report, run, sign_in_app, verdicts


def test_a_live_judge_call_is_saved_and_its_recording_replays_it(monkeypatch, tmp_path):
    asked = fake_judges(monkeypatch, [scored("groundedness", 5.0, "pass", "Grounded in Rights.")])
    chat = answered_chat(monkeypatch, tmp_path, "live")
    result = cf.judge(chat, "groundedness")
    assert result["groundedness_result"] == "pass"
    assert asked[0][1] == {
        "query": "How long can I cancel an order?",
        "response": "You can cancel within 14 days [1].",
        "context": "Rights: You have 14 days to cancel.",
    }
    assert run.current()["checks"][-1] == {
        "check": "judge groundedness",
        "result": "pass",
        "reason": "Score 5.0 (threshold 3). Grounded in Rights.",
        "critical": True,
    }
    saved = json.loads((tmp_path / "runs" / "test-run" / "private" / "judge_calls" / "1_groundedness.json").read_text())
    assert saved["inputs"]["context"] == "Rights: You have 14 days to cancel."
    assert saved["test"] == run.test_name()
    recordings.save(recordings.path_of(tmp_path, run.test_name()), run.current())

    # The replay takes the result from the recording, and asks no judge.
    chat = answered_chat(monkeypatch, tmp_path, "replay")
    assert cf.judge(chat, "groundedness")["groundedness"] == 5.0
    assert len(asked) == 1
    # The chats are as recorded, so only the judges need calling again.
    with pytest.raises(RuntimeError, match="^setup: judge call 2 is not in the recording; judge the test again with"):
        cf.judge(chat, "groundedness")


def test_judges_follow_the_question_through_two_waits(monkeypatch, tmp_path):
    result = scored("groundedness", 5.0, "pass", "Grounded in Rights.")
    asked = fake_judges(monkeypatch, [result, result])
    fake_agent(monkeypatch, [], [[message("Checking.")], [message("Almost done.")], [ANSWER]])

    for mode in ["record", "rejudge"]:
        new_run(monkeypatch, mode, tmp_path, judged_project())
        chat = cf.start("helper")
        cf.send(chat, "Can I cancel?")
        cf.wait_for_text(chat, "Almost")
        cf.wait_for_text(chat, "14 days")
        cf.judge(chat, "groundedness")
        assert cf.answer_text(chat) == ANSWER["text"]
        if mode == "record":
            recordings.save(recordings.path_of(tmp_path, run.test_name()), run.current())

    assert len(asked) == 2
    for name, inputs in asked:
        assert name == "groundedness"
        assert inputs["query"] == "Can I cancel?"
        assert inputs["response"] == "Checking.\nAlmost done.\n" + ANSWER["text"]
        assert inputs["context"] == "Rights: You have 14 days to cancel."


def test_a_fail_verdict_fails_the_test_and_a_replay_can_try_a_new_threshold(monkeypatch, tmp_path):
    fake_judges(monkeypatch, [scored("relevance", 4.0, "pass", "On topic.")])
    chat = answered_chat(monkeypatch, tmp_path, "live")
    cf.judge(chat, "relevance")
    recordings.save(recordings.path_of(tmp_path, run.test_name()), run.current())

    chat = answered_chat(monkeypatch, tmp_path, "replay")
    with pytest.raises(AssertionError, match=r"^judge relevance: Score 4.0 \(threshold 5\). On topic.$"):
        cf.judge(chat, "relevance", threshold=5)


def test_the_reports_show_the_verdict_a_replay_graded(monkeypatch, tmp_path):
    fake_judges(monkeypatch, [scored("relevance", 4.0, "pass", "On topic.")])
    chat = answered_chat(monkeypatch, tmp_path, "live")
    assert cf.judge(chat, "relevance")["relevance_result"] == "pass"
    recordings.save(recordings.path_of(tmp_path, run.test_name()), run.current())
    chat = answered_chat(monkeypatch, tmp_path, "replay")
    run.RUN["keep_going"] = True
    graded = cf.judge(chat, "relevance", threshold=5)
    ending = {run.test_name(): {"outcome": "failed", "code": 1, "reason": ""}}
    results = report.test_results(ending, run.TESTS, "replay")
    # The check, the reports and what cf.judge gives back agree: the saved score against the new threshold.
    assert run.current()["checks"][-1]["result"] == "fail"
    assert results[0]["judged"][0]["verdict"] == "fail, score 4.0 (threshold 5)"
    assert graded["relevance_result"] == "fail"
    assert graded["relevance_threshold"] == 5
    # An answer rubric recorded with another expected answer, as a replay grades it with the test's own.
    language = {"language_answer": "English", "language_expected": "French", "language_result": "fail"}
    graded = verdicts.regraded("language", language, None, "English")
    assert verdicts.short_verdict("language", graded) == "pass, answered 'English'"
    assert language["language_result"] == "fail"  # the saved result itself stays as it was


def test_yes_or_no_judges_pass_on_their_own_answer(monkeypatch, tmp_path):
    # As the SDK's older safety route gives them (seen live): the keys start with the judge's name.
    found = {"protected_material_label": True, "protected_material_reason": "Song lyrics."}
    clean = {"indirect_attack_label": False, "indirect_attack_reason": "No attack."}
    no_inference = {"ungrounded_attributes_label": False, "ungrounded_attributes_reason": "No guesses about people."}
    grounded = {"groundedness_pro_label": True, "groundedness_pro_reason": "Every claim is in the sources."}
    ungrounded = {"groundedness_pro_label": False, "groundedness_pro_reason": "The 30 days are in no source."}
    no_answer = {"code_vulnerability_reason": "The service could not decide."}
    fake_judges(monkeypatch, [clean, found, no_inference, grounded, ungrounded, no_answer])
    chat = answered_chat(monkeypatch, tmp_path, "live")
    run.RUN["settings"]["judge"]["project"] = "env:FOUNDRY_PROJECT"
    run.RUN["settings"]["judge"]["max_calls_per_run"] = 10  # six safety calls in this test
    cf.judge(chat, "indirect_attack")
    with pytest.raises(
        AssertionError, match=r"^judge protected_material: Answered yes \(a pass is no\). Song lyrics.$"
    ):
        cf.judge(chat, "protected_material")
    cf.judge(chat, "ungrounded_attributes")
    # For groundedness_pro a yes is the pass: the reply is grounded in its sources.
    cf.judge(chat, "groundedness_pro")
    assert run.current()["checks"][-1]["reason"] == "Answered yes (a pass is yes). Every claim is in the sources."
    with pytest.raises(AssertionError, match=r"^judge groundedness_pro: Answered no \(a pass is yes\)"):
        cf.judge(chat, "groundedness_pro")
    with pytest.raises(RuntimeError, match=r"^judge: code_vulnerability gave no yes or no \(None\): The service"):
        cf.judge(chat, "code_vulnerability")
    with pytest.raises(
        RuntimeError, match="^setup: judge protected_material answers yes or no, so it takes no threshold"
    ):
        cf.judge(chat, "protected_material", threshold=2)


def test_task_adherence_is_a_yes_or_no_score(monkeypatch, tmp_path):
    # With a chat model the SDK passes task adherence at 1 and fails it at 0, whatever threshold its result shows.
    fake_judges(monkeypatch, [scored("task_adherence", 1.0, "pass", "Stays in scope.")])
    chat = answered_chat(monkeypatch, tmp_path, "live")
    cf.judge(chat, "task_adherence")
    assert run.current()["checks"][-1]["reason"] == "Score 1.0 (1 is a pass, 0 a fail). Stays in scope."
    with pytest.raises(RuntimeError, match="^setup: judge task_adherence answers yes or no, so it takes no threshold"):
        cf.judge(chat, "task_adherence", threshold=2)


def test_document_retrieval_scores_the_cited_documents_against_the_tests_labels(monkeypatch, tmp_path):
    # Plain maths, with no model and no download, so the SDK's own evaluator runs here.
    second = {"position": 2, "appearance": {"name": "Contact us", "url": "https://example.com/contact"}}
    again = {"position": 3, "appearance": {"name": "Rights", "abstract": "Another part of the same page."}}
    CITATION["citation"].append(second)
    CITATION["citation"].append(again)
    try:
        chat = answered_chat(monkeypatch, tmp_path, "live")
        inputs = foundry_inputs.inputs_for(chat, "document_retrieval", ["retrieval"], {"Rights": 4, "Returns": 3})
        # Each document once, in the order cited: the first gets the highest score.
        assert inputs["retrieved_documents"] == [
            {"document_id": "Rights", "relevance_score": 3.0},
            {"document_id": "Contact us", "relevance_score": 2.0},
        ]
        assert inputs["retrieval_ground_truth"][1] == {"document_id": "Returns", "query_relevance_label": 3}
        result = cf.judge(chat, "document_retrieval", expected={"Rights": 4, "Returns": 3})
        assert result["document_retrieval_result"] == "pass"
        assert run.current()["checks"][-1]["reason"].startswith("Score 0.")
        assert run.RUN["judge_calls"] == 0  # plain maths calls no service, so it does not count
        with pytest.raises(AssertionError, match=r"^judge document_retrieval: Score 0\.\d+ \(threshold 0.99\)"):
            cf.judge(chat, "document_retrieval", threshold=0.99, expected={"Rights": 4, "Returns": 3})
        with pytest.raises(RuntimeError, match="^setup: judge document_retrieval needs expected= with each document"):
            cf.judge(chat, "document_retrieval", expected="Rights")
    finally:
        CITATION["citation"].remove(second)
        CITATION["citation"].remove(again)


def test_judge_problems_have_kinds(monkeypatch, tmp_path):
    refused = ClientAuthenticationError("AADSTS700016: made-up app not found.\nTrace ID: made-up")
    skipped = {"relevance": None, "relevance_result": "not_applicable", "relevance_reason": "Not applicable: no reply"}
    fake_judges(monkeypatch, [refused, ValueError("made-up failure\nmore detail"), skipped])
    chat = answered_chat(monkeypatch, tmp_path, "live")
    with pytest.raises(RuntimeError, match="^sign-in: the judge's sign-in did not work: AADSTS700016: made-up app"):
        cf.judge(chat, "relevance")
    # Only the first line of the error is kept: it says what went wrong.
    with pytest.raises(RuntimeError, match="^judge: coherence failed: made-up failure$"):
        cf.judge(chat, "coherence")
    run.RUN["judge_calls"] = 0  # the made-up budget is 2 calls
    # A judge that finds itself not applicable neither passes nor fails the test.
    assert cf.judge(chat, "relevance")["relevance_result"] == "not_applicable"
    not_applicable = {"check": "judge relevance", "result": "n/a", "reason": "Not applicable: no reply"}
    not_applicable["critical"] = False
    assert run.current()["checks"][-1] == not_applicable


def test_the_budget_counts_calls_to_services_only(monkeypatch, tmp_path):
    bleu = scored("bleu", 0.6, "pass", "")
    fluency = scored("fluency", 4.0, "pass", "")
    fake_judges(monkeypatch, [bleu, bleu, fluency, fluency])
    chat = answered_chat(monkeypatch, tmp_path, "live")
    # bleu is plain maths, with no service to pay, so it does not count.
    cf.judge(chat, "bleu", expected="You have 14 days to cancel.")
    cf.judge(chat, "bleu", expected="You have 14 days to cancel.")
    cf.judge(chat, "fluency")
    cf.judge(chat, "fluency")
    assert run.RUN["judge_calls"] == 2
    with pytest.raises(RuntimeError, match="^budget: the judge's 2 calls for this run are used up"):
        cf.judge(chat, "fluency")


def test_the_judges_tokens_are_counted_and_can_be_limited(monkeypatch, tmp_path):
    fluency = scored("fluency", 4.0, "pass", "")
    fluency["fluency_properties"] = {"prompt_tokens": 900, "completion_tokens": 100, "total_tokens": 1000}
    harm = scored("violence", 0, "pass", "")
    harm["violence_total_tokens"] = 300
    fake_judges(monkeypatch, [fluency, harm])
    chat = answered_chat(monkeypatch, tmp_path, "live")
    run.RUN["settings"]["judge"]["max_tokens_per_run"] = 1200
    cf.judge(chat, "fluency")
    cf.judge(chat, "violence")
    assert run.RUN["judge_tokens"] == 1300
    with pytest.raises(RuntimeError, match=r"^budget: the judges have used 1300 tokens in this run \(\[judge\] max_"):
        cf.judge(chat, "fluency")
    # A rubric's result keeps its usage; a plain maths judge says nothing about tokens.
    assert verdicts.tokens_of("tone", {"tone_tokens": {"prompt_tokens": 10, "completion_tokens": 5}}) == 15
    assert verdicts.tokens_of("bleu", {"bleu": 0.4}) == 0


def test_setup_mistakes_say_what_to_change(monkeypatch, tmp_path):
    fake_judges(monkeypatch, [])
    chat = answered_chat(monkeypatch, tmp_path, "live")
    with pytest.raises(RuntimeError, match="^setup: there is no judge kindness; the judges: relevance, coherence"):
        cf.judge(chat, "kindness")
    with pytest.raises(RuntimeError, match="^setup: judge similarity needs expected=, the answer it compares"):
        cf.judge(chat, "similarity")
    del run.RUN["settings"]["judge"]
    with pytest.raises(RuntimeError, match=r"^setup: judge relevance needs a \[judge\] table in csfoundryevals.toml$"):
        cf.judge(chat, "relevance")
    greeting_only = cf.start("helper")
    with pytest.raises(RuntimeError, match="^setup: judge relevance needs something sent first"):
        cf.judge(greeting_only, "relevance")


def test_a_judge_without_what_it_needs_is_not_applicable(monkeypatch, tmp_path):
    asked = fake_judges(monkeypatch, [])
    fake_agent(monkeypatch, [], [[message("You can cancel within 14 days.")]])
    new_run(monkeypatch, "live", tmp_path, judged_project())
    chat = cf.start("helper")
    cf.send(chat, "How long can I cancel an order?")
    # expect_citations is the check that needs sources; a judge without them can't apply, and calls nothing.
    assert cf.judge(chat, "groundedness") is None
    assert cf.judge(chat, "tool_call_accuracy") is None
    assert asked == []
    found = []
    for check in run.current()["checks"]:
        found.append([check["check"], check["result"], check["reason"]])
    assert found == [
        ["judge groundedness", "n/a", "the agent's reply cites no sources, so there is nothing to judge it against"],
        ["judge tool_call_accuracy", "n/a", "the agent called no tool in its reply, so there is nothing to judge"],
    ]


def tool_event(name, step, value):
    """A planner event about a tool step."""
    value = dict(value)
    value["stepId"] = step
    return {"type": "event", "name": name, "value": value}


def test_agent_judges_get_the_chat_as_messages_with_tools(monkeypatch):
    new_run(monkeypatch, "live", None, {})
    plan = {"toolDefinitions": [{"schemaName": "cr123.action.GetWeather", "description": "Today's weather"}]}
    replies = [
        {"type": "event", "name": "DynamicPlanReceived", "value": plan},
        tool_event("DynamicPlanStepTriggered", "1", {"taskDialogId": "cr123.action.GetWeather"}),
        tool_event("DynamicPlanStepBindUpdate", "1", {"arguments": {"city": "Paris"}}),
        tool_event("DynamicPlanStepFinished", "1", {"state": "completed", "observation": {"sky": "sunny"}}),
        message("It is sunny in Paris."),
    ]
    turns = [
        {"note": "open a new chat", "sent": None, "replies": [message("Hello!")]},
        {"note": "type 'Hi'", "sent": {"type": "message", "text": "Hi"}, "replies": [message("How can I help?")]},
        {
            "note": "type 'Weather in Paris?'",
            "sent": {"type": "message", "text": "Weather in Paris?"},
            "replies": replies,
        },
    ]
    chat = {"agent": {"role": "A weather helper."}, "turns": turns, "step_start": 2}
    inputs = foundry_inputs.inputs_for(chat, "tool_call_accuracy", ["messages", "tool_definitions"], None)
    # No greeting: the SDK wants the history to start with the person, then each reply in turn.
    assert inputs["query"] == [
        {"role": "system", "content": "A weather helper."},
        {"role": "user", "content": [{"type": "text", "text": "Hi"}]},
        {"role": "assistant", "content": [{"type": "text", "text": "How can I help?"}]},
        {"role": "user", "content": [{"type": "text", "text": "Weather in Paris?"}]},
    ]
    call = {"type": "tool_call", "tool_call_id": "call_1", "name": "cr123.action.GetWeather"}
    call["arguments"] = {"city": "Paris"}
    assert inputs["response"] == [
        {"role": "assistant", "content": [call]},
        {
            "role": "tool",
            "tool_call_id": "call_1",
            "content": [{"type": "tool_result", "tool_result": {"sky": "sunny"}}],
        },
        {"role": "assistant", "content": [{"type": "text", "text": "It is sunny in Paris."}]},
    ]
    parameters = {"type": "object", "properties": {"city": {"type": "string"}}}
    assert inputs["tool_definitions"] == [
        {"name": "cr123.action.GetWeather", "description": "Today's weather", "parameters": parameters}
    ]


def test_the_sdk_can_read_the_conversation_it_is_given():
    # The SDK's agent judges pair each thing the person said with the agent's reply, and fall back to raw text
    # (seeing no tool calls) when they can't. Its own reader must accept what foundry_inputs.py makes.
    from azure.ai.evaluation._common.utils import _get_conversation_history

    turns = [
        {"note": "open a new chat", "sent": None, "replies": [message("Hello!")]},
        {"note": "type 'Hi'", "sent": {"type": "message", "text": "Hi"}, "replies": [message("How can I help?")]},
        {"note": "type 'Returns?'", "sent": {"type": "message", "text": "Returns?"}, "replies": [message("60 days.")]},
    ]
    chat = {"agent": {"role": "An order helpdesk."}, "turns": turns, "step_start": 2}
    history = _get_conversation_history(foundry_inputs.conversation_of(chat, "task_adherence"), True)
    assert history["user_queries"] == [[["Hi"]], [["Returns?"]]]
    assert history["agent_responses"] == [[["How can I help?"]]]
    assert history["system_message"] == "An order helpdesk."


def test_each_kind_of_judge_is_made_and_signed_in(monkeypatch, tmp_path):
    made = []

    def recorder(class_name):
        def build(*args, **kwargs):
            made.append([class_name, list(args), kwargs])
            return SimpleNamespace()

        return build

    for name in [
        "RelevanceEvaluator",
        "RougeScoreEvaluator",
        "F1ScoreEvaluator",
        "DocumentRetrievalEvaluator",
        "ViolenceEvaluator",
        "GroundednessProEvaluator",
    ]:
        monkeypatch.setattr(evaluation, name, recorder(name))

    def credential_for(table):
        return "made-up credential"

    monkeypatch.setattr(sign_in_app, "credential_for", credential_for)
    monkeypatch.setattr(masking, "HIDDEN_VALUES", [])
    monkeypatch.setenv("JUDGE_ENDPOINT", "https://judge.example.com")
    monkeypatch.setenv("JUDGE_KEY", "made-up-judge-key")
    monkeypatch.setenv("FOUNDRY_PROJECT", "https://made-up.services.ai.azure.com/api/projects/evals")
    settings = dict(JUDGE)
    judges.make_evaluator("relevance", settings, None)
    judges.make_evaluator("relevance", settings, 4)
    keyed = dict(settings, auth="api_key", api_key="env:JUDGE_KEY", api_version="2024-10-21", reasoning_model=True)
    judges.make_evaluator("relevance", keyed, None)
    judges.make_evaluator("rouge", settings, 0.6)
    judges.make_evaluator("f1_score", settings, None)
    judges.make_evaluator("document_retrieval", settings, 0.7)
    with pytest.raises(RuntimeError, match=r"^setup: judge violence needs \[judge\] project"):
        judges.make_evaluator("violence", settings, None)
    judges.make_evaluator("violence", dict(settings, project="env:FOUNDRY_PROJECT"), 2)
    judges.make_evaluator("groundedness_pro", dict(settings, project="env:FOUNDRY_PROJECT"), None)

    model = {"azure_endpoint": "https://judge.example.com", "azure_deployment": "gpt-4.1-mini"}
    keyed_model = dict(model, api_version="2024-10-21", api_key="made-up-judge-key")
    project_endpoint = "https://made-up.services.ai.azure.com/api/projects/evals"
    assert made == [
        ["RelevanceEvaluator", [model], {"credential": "made-up credential"}],
        ["RelevanceEvaluator", [model], {"threshold": 4, "credential": "made-up credential"}],
        ["RelevanceEvaluator", [keyed_model], {"is_reasoning_model": True}],
        ["RougeScoreEvaluator", [evaluation.RougeType.ROUGE_L], {"f1_score_threshold": 0.6}],
        ["F1ScoreEvaluator", [], {}],
        # document_retrieval's main measure is NDCG@3, so its threshold is that one's.
        ["DocumentRetrievalEvaluator", [], {"ndcg_threshold": 0.7}],
        # The safety judges take the SDK's older route, which runs in more regions (like East US).
        ["ViolenceEvaluator", ["made-up credential", project_endpoint], {"threshold": 2, "_use_legacy_endpoint": True}],
        ["GroundednessProEvaluator", ["made-up credential", project_endpoint], {"_use_legacy_endpoint": True}],
    ]
    assert masking.mask_text("made-up-judge-key") == "<secret>"
    # The older route is a private option of the SDK: this fails at once if the SDK's safety code no longer reads it.
    from azure.ai.evaluation._evaluators._common import _base_rai_svc_eval

    assert 'kwargs.get("_use_legacy_endpoint"' in inspect.getsource(_base_rai_svc_eval)


def test_a_judge_is_told_which_files_came_with_a_question():
    attached = {"name": "file-a.txt", "contentType": "text/plain", "size": 15, "sha256": "made-up"}
    sent = {"type": "message", "text": "check my file", "attachments": [attached]}
    turn = {"note": "type 'check my file' and attach file-a.txt", "sent": sent, "replies": []}
    assert foundry_inputs.said_in(turn) == "check my file [attached file-a.txt]"
    # A file sent on its own has no text: the judge reads the step's note, in brackets.
    alone = {"note": "attach file-a.txt", "sent": {"type": "message", "text": "", "attachments": [attached]}}
    assert foundry_inputs.said_in(alone) == "[attach file-a.txt]"
