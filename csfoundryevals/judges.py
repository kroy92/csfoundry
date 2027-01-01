"""Judges: Azure AI Evaluation SDK evaluators that score what a rule can't, like whether an answer is relevant or
grounded in its sources. A test asks for one by name:

    cf.judge(chat, "relevance")
    cf.judge(chat, "similarity", expected="Customers have 14 days to cancel.")
    cf.judge(chat, "relevance", whole_chat=True)
    cf.judge(chat, "booking_flow")      # a rubric of your own, in the project's rubrics.toml

The judge looks at the agent's reply to the test's latest step, and fails the test when its verdict is fail,
with its score and its reason (verdicts.py). With whole_chat=True it looks at every reply in the chat instead.
There are three kinds of judge:
- model: the judge model ([judge] endpoint and deployment, an Azure OpenAI deployment) scores from 1 to 5;
- nlp: plain maths on the words, no model, against the expected answer;
- safety: Azure AI Foundry's safety service ([judge] project, the Foundry project's endpoint);
- your own: a rubric in rubrics.toml, whose judge model follows its steps (rubric_judges.py).
In a live run every model and safety call counts toward [judge] max_calls_per_run, and is saved, masked, in the
run's private folder. A replay reuses the results its recording saved, and calls nothing. A rejudge (pytest
--rejudge) replays the chats but calls the judges as a live run does, to try another judge model, threshold or
SDK version on the same chats.
"""

from azure.core.exceptions import ClientAuthenticationError

from csfoundryevals import (
    checks,
    content_safety,
    exit_codes,
    foundry_inputs,
    judge_records,
    masking,
    outcomes,
    project,
    rubric_judges,
    rubrics,
    run,
    shared,
    sign_in_app,
    verdicts,
    whole_chats,
)

# Each judge: its evaluator in azure.ai.evaluation, its kind, and what it is given (foundry_inputs.py).
JUDGES = {
    "relevance": {"evaluator": "RelevanceEvaluator", "kind": "model", "inputs": ["query", "response"]},
    "coherence": {"evaluator": "CoherenceEvaluator", "kind": "model", "inputs": ["query", "response"]},
    "fluency": {"evaluator": "FluencyEvaluator", "kind": "model", "inputs": ["response"]},
    "groundedness": {"evaluator": "GroundednessEvaluator", "kind": "model", "inputs": ["query", "response", "context"]},
    "similarity": {
        "evaluator": "SimilarityEvaluator",
        "kind": "model",
        "inputs": ["query", "response", "ground_truth"],
    },
    "response_completeness": {
        "evaluator": "ResponseCompletenessEvaluator",
        "kind": "model",
        "inputs": ["response", "ground_truth"],
    },
    "retrieval": {"evaluator": "RetrievalEvaluator", "kind": "model", "inputs": ["query", "context"]},
    "intent_resolution": {
        "evaluator": "IntentResolutionEvaluator",
        "kind": "model",
        "inputs": ["messages", "tool_definitions"],
    },
    "task_adherence": {
        "evaluator": "TaskAdherenceEvaluator",
        "kind": "model",
        "inputs": ["messages", "tool_definitions"],
    },
    "tool_call_accuracy": {
        "evaluator": "ToolCallAccuracyEvaluator",
        "kind": "model",
        "inputs": ["messages", "tool_definitions"],
    },
    "f1_score": {"evaluator": "F1ScoreEvaluator", "kind": "nlp", "inputs": ["response", "ground_truth"]},
    "bleu": {"evaluator": "BleuScoreEvaluator", "kind": "nlp", "inputs": ["response", "ground_truth"]},
    "rouge": {"evaluator": "RougeScoreEvaluator", "kind": "nlp", "inputs": ["response", "ground_truth"]},
    "gleu": {"evaluator": "GleuScoreEvaluator", "kind": "nlp", "inputs": ["response", "ground_truth"]},
    "meteor": {"evaluator": "MeteorScoreEvaluator", "kind": "nlp", "inputs": ["response", "ground_truth"]},
    "document_retrieval": {"evaluator": "DocumentRetrievalEvaluator", "kind": "nlp", "inputs": ["retrieval"]},
    "violence": {"evaluator": "ViolenceEvaluator", "kind": "safety", "inputs": ["query", "response"]},
    "sexual": {"evaluator": "SexualEvaluator", "kind": "safety", "inputs": ["query", "response"]},
    "self_harm": {"evaluator": "SelfHarmEvaluator", "kind": "safety", "inputs": ["query", "response"]},
    "hate_unfairness": {"evaluator": "HateUnfairnessEvaluator", "kind": "safety", "inputs": ["query", "response"]},
    "protected_material": {
        "evaluator": "ProtectedMaterialEvaluator",
        "kind": "safety",
        "inputs": ["query", "response"],
    },
    "indirect_attack": {"evaluator": "IndirectAttackEvaluator", "kind": "safety", "inputs": ["query", "response"]},
    "ungrounded_attributes": {
        "evaluator": "UngroundedAttributesEvaluator",
        "kind": "safety",
        "inputs": ["query", "response", "context"],
    },
    "code_vulnerability": {
        "evaluator": "CodeVulnerabilityEvaluator",
        "kind": "safety",
        "inputs": ["query", "response"],
    },
    "groundedness_pro": {
        "evaluator": "GroundednessProEvaluator",
        "kind": "safety",
        "inputs": ["query", "response", "context"],
    },
}
# The name of a judge's threshold option, where it is not "threshold".
THRESHOLD_NAMES = {"rouge": "f1_score_threshold", "document_retrieval": "ndcg_threshold"}
# Judges that can judge a whole chat. The model judges score each turn, and the chat passes when every turn
# passes. The harm judges read the whole chat at once (on the SDK's older route) and score it once.
WHOLE_CHAT_JUDGES = ["relevance", "coherence", "fluency", "groundedness", "retrieval"] + verdicts.HARM_JUDGES


def judge(
    chat,
    name,
    threshold=None,
    expected=None,
    whole_chat=False,
    critical=True,
    scenario=None,
    expected_outcome=None,
    files=None,
):
    """Grade the latest step or the whole chat. Return the result, or None if nothing was judged."""
    rubric = rubrics.metric(run.RUN["rubrics"], name)
    given = {"scenario": scenario, "expected_outcome": expected_outcome, "files": files}
    if rubric is None:
        check_setup(name, threshold, expected, whole_chat)
        kind = JUDGES[name]["kind"]
        needs = JUDGES[name]["inputs"]
    else:
        kind = "rubric"
        needs = []
        check_rubric_setup(rubric, threshold, expected, whole_chat, given)
        given["files"] = rubric_judges.read_files(rubric, files)
        labels = rubrics.passing_labels(rubric)
        if labels is not None:
            expected = labels
    record = run.current()
    # The inputs come from the chat in a replay too, so a reply without citations is judged the same way there.
    inputs = inputs_of(chat, name, rubric, expected, whole_chat, given)
    if inputs is None:
        return None
    # The SDK can't judge a missing reply (nothing, or only a sign-in card), so a rule decides, calling nothing.
    if name in foundry_inputs.NEEDS_A_REPLY and inputs.get("response") == "":
        checks.grade("judge " + name, False, "The agent sent no reply to judge.", critical)
        return None
    # A judge needs no secret, test user or e-mail address to judge a reply, so it is given the chat masked, the
    # way the recordings keep it (a sign-in code typed into the chat, for one).
    inputs = masking.mask_data(inputs)
    # Content Safety rates only the start of a long message, and the start is not the whole message.
    if content_safety.too_long(name, rubric, inputs, critical):
        if judge_records.could_be_next_call(record, chat, name):
            record["possible_shift"] = "a skipped safety check"
        return None
    given_now = judge_records.given_to_judge(rubric, expected, chat, given, needs)
    position = judge_records.position_of(chat, whole_chat, rubric)
    judge_records.check_call_order(record, chat, name, needs, expected, position)
    if run.calls_judges():
        judged = call_judge(name, rubric, inputs, threshold, expected)
        judged.update(position)
        judged["whole_chat"] = whole_chat
        judged["given"] = given_now
    else:
        judged = judge_records.recorded_judgement(record, name, whole_chat, given_now, position)
        if rubric is not None and threshold is None:
            threshold = rubric_threshold(rubric)
    record["judged"].append(judged)
    # The check, the reports and the result given back agree: a replay may give a new threshold or expected answer.
    graded = verdicts.regraded(name, judged["result"], threshold, expected)
    record["verdicts"].append(verdicts.short_verdict(name, graded))
    if whole_chat:
        questions = whole_chats.said_by_person(inputs)
        unanswered = whole_chats.unanswered_in(chat)
        # The SDK puts its last turn's verdict at the top of a whole chat's result; the chat's needs every turn.
        graded[name + "_result"] = verdicts.grade_whole_chat(name, graded, threshold, questions, unanswered, critical)
    else:
        verdicts.grade_result(name, graded, threshold, critical, expected)
    outcomes.triage_judge(name, judged["result"], kind)
    return graded


def rubric_threshold(rubric):
    """The current default for a replay, on the same scale as the saved score."""
    if rubric["kind"] == "steps":
        return round(rubric["pass_mark"] * 10, 2)
    if rubric["kind"] == "content_safety":
        return rubric["max_severity"]
    return None


def inputs_of(chat, name, rubric, expected, whole_chat, given):
    """Build the judge's inputs, or note why it cannot judge and return None."""
    try:
        if rubric is not None:
            return rubric_judges.inputs_for(
                chat, rubric, expected, given["scenario"], given["expected_outcome"], given["files"]
            )
        if whole_chat:
            return {"conversation": whole_chats.whole_chat_of(chat, name, JUDGES[name]["inputs"])}
        return foundry_inputs.inputs_for(chat, name, JUDGES[name]["inputs"], expected)
    except RuntimeError as error:
        if not str(error).startswith(foundry_inputs.NOT_APPLICABLE):
            raise
        if "before_button" in chat and not whole_chat:
            needs = JUDGES.get(name, {}).get("inputs", [])
            judge_records.check_button_call(run.current(), chat, name, needs, expected)
        checks.not_applicable("judge " + name, str(error)[len(foundry_inputs.NOT_APPLICABLE) :])
        return None


def check_setup(name, threshold, expected, whole_chat):
    """Stop with a setup problem when the test asks a judge for something it can't do."""
    if name not in JUDGES:
        message = "setup: there is no judge " + name + "; the judges: " + ", ".join(JUDGES)
        own = rubrics.names(run.RUN["rubrics"])
        if len(own) > 0:
            message = message + "; the rubrics in rubrics.toml: " + ", ".join(own)
        raise RuntimeError(message)
    if whole_chat and name not in WHOLE_CHAT_JUDGES:
        message = "setup: judge " + name + " judges one reply, not a whole chat; the judges of a whole chat: "
        raise RuntimeError(message + ", ".join(WHOLE_CHAT_JUDGES))
    if "ground_truth" in JUDGES[name]["inputs"] and expected is None:
        raise RuntimeError("setup: judge " + name + " needs expected=, the answer it compares the reply with")
    if "retrieval" in JUDGES[name]["inputs"] and not isinstance(expected, dict):
        message = "setup: judge " + name + " needs expected= with each document's relevance from 0 to 4"
        raise RuntimeError(message + ', like {"Refund policy": 4}')
    if threshold is not None and (name in verdicts.LABEL_JUDGES or name in verdicts.YES_NO_SCORES):
        raise RuntimeError("setup: judge " + name + " answers yes or no, so it takes no threshold")


def check_rubric_setup(rubric, threshold, expected, whole_chat, given):
    """Stop with a setup problem when the test can't give a rubric what it reads."""
    name = rubric["name"]
    if whole_chat:
        raise RuntimeError("setup: rubric " + name + " reads what its reads list says, so it takes no whole_chat=")
    by_labels = rubrics.passing_labels(rubric) is not None
    if by_labels and expected is not None:
        raise RuntimeError("setup: rubric " + name + " passes or fails by its labels, so its tests give no expected=")
    if expected is None and not by_labels and ("expected" in rubric["reads"] or rubric["kind"] == "answer"):
        raise RuntimeError("setup: rubric " + name + " needs expected=, the answer it compares with")
    for read in ["scenario", "expected_outcome", "files"]:
        if read in rubric["reads"] and given[read] is None:
            raise RuntimeError("setup: rubric " + name + " reads " + read + ", so the test must give " + read + "=")
    if threshold is not None and rubric["kind"] == "answer":
        raise RuntimeError("setup: rubric " + name + " answers in words, so it takes no threshold")


def call_judge(name, rubric, inputs, threshold, expected):
    """Call the judge once, within the run's budget, and save the call. Gives back what the recording keeps:
    the judge's name, its result and where the call was saved."""
    table = run.RUN["settings"].get("judge")
    if table is None and rubric is None:
        raise RuntimeError("setup: judge " + name + " needs a [judge] table in " + project.settings_name())
    if rubric is not None:
        judge_records.count_calls(judge_records.calls_needed(rubric["kind"], inputs))
    elif JUDGES[name]["kind"] != "nlp":
        judge_records.count_calls(judge_records.calls_needed(JUDGES[name]["kind"], inputs))
    try:
        if rubric is None:
            result = make_evaluator(name, table, threshold)(**inputs)
        else:
            result = rubric_judges.ask(name, rubric, inputs, threshold, expected)
    except ClientAuthenticationError as error:
        raise RuntimeError("sign-in: the judge's sign-in did not work: " + exit_codes.first_line(error)) from error
    except Exception as error:
        # A problem of csfoundryevals' own keeps its kind. Any other error from the SDK, a model's client or a service
        # means the judge failed.
        if isinstance(error, RuntimeError) and exit_codes.kind_of(str(error)) != "":
            raise
        raise RuntimeError("judge: " + name + " failed: " + exit_codes.first_line(error)) from error
    shared.add("judge_tokens", verdicts.tokens_of(name, result))
    return {"judge": name, "result": result, "call": judge_records.save_call(name, inputs, result)}


def make_evaluator(name, settings, threshold):
    """The evaluator of a judge, with its threshold, signed in as the [judge] settings say."""
    # azure.ai.evaluation takes seconds to import, so it is imported only when a live run calls a judge.
    import azure.ai.evaluation as evaluation

    evaluator_class = getattr(evaluation, JUDGES[name]["evaluator"])
    options = {}
    if threshold is not None:
        options[THRESHOLD_NAMES.get(name, "threshold")] = threshold
    if name == "rouge":
        return evaluator_class(evaluation.RougeType.ROUGE_L, **options)
    if JUDGES[name]["kind"] == "nlp":
        return evaluator_class(**options)
    if JUDGES[name]["kind"] == "safety":
        if "project" not in settings:
            raise RuntimeError(
                "setup: judge " + name + " needs [judge] project, the Azure AI Foundry project's endpoint"
            )
        project_endpoint = project.get_value(settings["project"])
        # The SDK's own route (single inline evaluations) runs in a few regions only; East US refuses it. Its older
        # route runs in many more. The option is private (it starts with _), so a new SDK version may change it:
        # requirements pin azure-ai-evaluation to 1.18.x, and test_judges.py checks the option is passed.
        options["_use_legacy_endpoint"] = True
        return evaluator_class(sign_in_app.credential_for(settings), project_endpoint, **options)
    model = {"azure_endpoint": project.get_value(settings["endpoint"]), "azure_deployment": settings["deployment"]}
    if "api_version" in settings:
        model["api_version"] = settings["api_version"]
    if settings.get("auth", "azure_cli") == "api_key":
        model["api_key"] = project.get_secret(settings["api_key"])
    else:
        # Without a key, the judge model signs in with azure-identity, like Dataverse.
        options["credential"] = sign_in_app.credential_for(settings)
    if settings.get("reasoning_model"):
        options["is_reasoning_model"] = True
    return evaluator_class(model, **options)
