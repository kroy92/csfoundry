"""Judges: Azure AI Evaluation SDK evaluators that score what a rule can't, like whether an answer is relevant or
grounded in its sources. A test asks for one by name:

    cf.judge(chat, "relevance")
    cf.judge(chat, "similarity", expected="Customers have 14 days to cancel.")
    cf.judge(chat, "relevance", whole_chat=True)

The judge looks at the agent's reply to the test's latest step, and fails the test when its verdict is fail,
with its score and its reason (verdicts.py). With whole_chat=True it looks at every reply in the chat instead.
There are three kinds of judge:
- model: the judge model ([judge] endpoint and deployment, an Azure OpenAI deployment) scores from 1 to 5;
- nlp: plain maths on the words, no model, against the expected answer;
- safety: Azure AI Foundry's safety service ([judge] project, the Foundry project's endpoint).
In a live run every model and safety call counts toward [judge] max_calls_per_run, and is saved, masked, in the
run's private folder. A replay reuses the results its recording saved, and calls nothing. A rejudge (pytest
--rejudge) replays the chats but calls the judges as a live run does, to try another judge model, threshold or
SDK version on the same chats.
"""

import json

from azure.core.exceptions import ClientAuthenticationError

from csfoundry import checks, foundry_inputs, masking, project, run, sign_in_app, verdicts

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
# A replay reached this judge call, so its chats are as recorded: only the judges need calling again.
JUDGE_AGAIN = "; judge the test again with pytest --rejudge --record"


def judge(chat, name, threshold=None, expected=None, whole_chat=False, critical=True):
    """Ask the judge called name about the agent's reply to the test's latest step, or with whole_chat=True about
    every reply in the chat. The test fails when the judge's verdict is fail (with critical=False that is only
    reported). A judge that can't apply, like groundedness for a reply with no sources, is noted as not applicable
    and calls nothing. Gives back the judge's whole result (a dictionary), or None when it did not apply."""
    check_setup(name, threshold, expected, whole_chat)
    record = run.current()
    # The inputs come from the chat in a replay too, so a reply without citations is judged the same way there.
    try:
        if whole_chat:
            inputs = {"conversation": foundry_inputs.whole_chat_of(chat, name, JUDGES[name]["inputs"])}
        else:
            inputs = foundry_inputs.inputs_for(chat, name, JUDGES[name]["inputs"], expected)
    except RuntimeError as error:
        if not str(error).startswith(foundry_inputs.NOT_APPLICABLE):
            raise
        checks.not_applicable("judge " + name, str(error)[len(foundry_inputs.NOT_APPLICABLE) :])
        return None
    # A judge needs no secret, test user or e-mail address to judge a reply, so it is given the chat masked, the
    # way the recordings keep it (a sign-in code typed into the chat, for one).
    inputs = masking.mask_data(inputs)
    if run.calls_judges():
        judged = call_judge(name, inputs, threshold)
        judged["whole_chat"] = whole_chat
    else:
        judged = recorded_judgement(record, name, whole_chat)
    record["judged"].append(judged)
    if whole_chat:
        questions = foundry_inputs.said_by_person(inputs)
        verdicts.grade_whole_chat(name, judged["result"], threshold, questions, critical)
    else:
        verdicts.grade_result(name, judged["result"], threshold, critical)
    return judged["result"]


def check_setup(name, threshold, expected, whole_chat):
    """Stop with a setup problem when the test asks a judge for something it can't do."""
    if name not in JUDGES:
        raise RuntimeError("setup: there is no judge " + name + "; the judges: " + ", ".join(JUDGES))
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


def call_judge(name, inputs, threshold):
    """Call the judge's evaluator once, within the run's budget, and save the call. Gives back what the
    recording keeps: the judge's name, its result and where the call was saved."""
    settings = run.RUN["settings"].get("judge")
    if settings is None:
        raise RuntimeError("setup: judge " + name + " needs a [judge] table in csfoundry.toml")
    if JUDGES[name]["kind"] != "nlp":
        budget = settings.get("max_calls_per_run", 200)
        calls = calls_needed(name, inputs)
        if run.RUN["judge_calls"] + calls > budget:
            message = "budget: the judge's " + str(budget) + " calls for this run are used up"
            raise RuntimeError(message + " ([judge] max_calls_per_run)")
        run.RUN["judge_calls"] = run.RUN["judge_calls"] + calls
    evaluator = make_evaluator(name, settings, threshold)
    try:
        result = evaluator(**inputs)
    except ClientAuthenticationError as error:
        raise RuntimeError("sign-in: the judge's sign-in did not work: " + first_line(error)) from error
    except Exception as error:
        # The SDK and the services under it raise many kinds of errors; any of them means the judge failed.
        raise RuntimeError("judge: " + name + " failed: " + first_line(error)) from error
    return {"judge": name, "result": result, "call": save_call(name, inputs, result)}


def first_line(error):
    """The first line of an error's words, which says what went wrong."""
    words = str(error).strip()
    if words == "":
        return type(error).__name__
    return words.splitlines()[0]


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


def save_call(name, inputs, result):
    """Save one judge call, what it was given and what it answered, masked, in the run's private folder. Gives
    back the file's path inside the run's folder."""
    folder = run.RUN["run_folder"] / "private" / "judge_calls"
    folder.mkdir(parents=True, exist_ok=True)
    file_name = str(len(list(folder.iterdir())) + 1) + "_" + name + ".json"
    call = {"test": run.test_name(), "judge": name, "inputs": inputs, "result": result}
    with open(folder / file_name, "w", encoding="utf-8") as file:
        # default=str writes anything JSON can't hold (like a date) as text.
        json.dump(masking.mask_data(call), file, indent=1, ensure_ascii=False, default=str)
    return "private/judge_calls/" + file_name


def calls_needed(name, inputs):
    """How many calls to a service a judge makes: a model judge of a whole chat calls once for each turn; every
    other judge calls once."""
    if "conversation" in inputs and JUDGES[name]["kind"] == "model":
        return len(foundry_inputs.said_by_person(inputs))
    return 1


def recorded_judgement(record, name, whole_chat):
    """In a replay: the judge's result that the recording saved, which must be of the same judge, about the same
    thing (the latest reply, or the whole chat)."""
    number = len(record["judged"])
    recording = record["recording"]
    if recording is None or number == len(recording["judged"]):
        raise RuntimeError("setup: judge call " + str(number + 1) + " is not in the recording" + JUDGE_AGAIN)
    recorded = recording["judged"][number]
    if recorded["judge"] != name:
        message = "setup: judge call " + str(number + 1) + " asks " + name + ", but the recording asked "
        raise RuntimeError(message + recorded["judge"] + JUDGE_AGAIN)
    # Recordings made before whole chats could be judged have no whole_chat.
    if recorded.get("whole_chat", False) != whole_chat:
        message = "setup: judge call " + str(number + 1) + " judges " + what_is_judged(whole_chat)
        raise RuntimeError(message + ", but the recording judged " + what_is_judged(not whole_chat) + JUDGE_AGAIN)
    return recorded


def what_is_judged(whole_chat):
    """The words for what a judge looks at."""
    if whole_chat:
        return "the whole chat"
    return "the latest reply"
