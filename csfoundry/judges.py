"""Judges: Azure AI Evaluation SDK evaluators that score what a rule can't, like whether an answer is relevant or
grounded in its sources. A test asks for one by name:

    cf.judge(chat, "relevance")
    cf.judge(chat, "similarity", expected="Customers have 14 days to cancel.")

The judge looks at the agent's reply to the test's latest step, and fails the test when its verdict is fail,
with its score and its reason. There are three kinds of judge:
- model: the judge model ([judge] endpoint and deployment, an Azure OpenAI deployment) scores from 1 to 5;
- nlp: plain maths on the words, no model, against the expected answer;
- safety: Azure AI Foundry's safety service ([judge] project, the Foundry project's endpoint).
In a live run every model and safety call counts toward [judge] max_calls_per_run, and is saved, masked, in the
run's private folder. A replay reuses the results its recording saved, and calls nothing.
"""

import json
import math

from azure.core.exceptions import ClientAuthenticationError

from csfoundry import checks, foundry_inputs, masking, project, run, sign_in_app
from csfoundry.chat import RECORD_AGAIN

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
# Judges that answer yes or no instead of a score, and the answer that is a pass: no protected material, no
# attack, no ungrounded attributes and no vulnerable code, but yes, the reply is grounded in its sources.
LABEL_JUDGES = {
    "protected_material": False,
    "indirect_attack": False,
    "ungrounded_attributes": False,
    "code_vulnerability": False,
    "groundedness_pro": True,
}
# The name of a judge's threshold option, where it is not "threshold".
THRESHOLD_NAMES = {"rouge": "f1_score_threshold", "document_retrieval": "ndcg_threshold"}
# Judges whose score is 1 (a pass) or 0 (a fail). The threshold in their result is not what decides.
YES_NO_SCORES = ["task_adherence"]
# Safety judges that score harm, from 0 to 7.
HARM_JUDGES = ["violence", "sexual", "self_harm", "hate_unfairness"]


def judge(chat, name, threshold=None, expected=None):
    """Ask the judge called name about the agent's reply to the test's latest step. The test fails when the
    judge's verdict is fail. Gives back the judge's whole result (a dictionary)."""
    if name not in JUDGES:
        raise RuntimeError("setup: there is no judge " + name + "; the judges: " + ", ".join(JUDGES))
    if "ground_truth" in JUDGES[name]["inputs"] and expected is None:
        raise RuntimeError("setup: judge " + name + " needs expected=, the answer it compares the reply with")
    if "retrieval" in JUDGES[name]["inputs"] and not isinstance(expected, dict):
        message = "setup: judge " + name + " needs expected= with each document's relevance from 0 to 4"
        raise RuntimeError(message + ', like {"Refund policy": 4}')
    if threshold is not None and (name in LABEL_JUDGES or name in YES_NO_SCORES):
        raise RuntimeError("setup: judge " + name + " answers yes or no, so it takes no threshold")
    record = run.current()
    # The inputs come from the chat in a replay too, so a reply without citations fails the same way there.
    inputs = foundry_inputs.inputs_for(chat, name, JUDGES[name]["inputs"], expected)
    if run.is_live():
        judged = call_judge(name, inputs, threshold)
    else:
        judged = recorded_judgement(record, name)
    record["judged"].append(judged)
    grade_result(name, judged["result"], threshold)
    return judged["result"]


def call_judge(name, inputs, threshold):
    """Call the judge's evaluator once, within the run's budget, and save the call. Gives back what the
    recording keeps: the judge's name, its result and where the call was saved."""
    settings = run.RUN["settings"].get("judge")
    if settings is None:
        raise RuntimeError("setup: judge " + name + " needs a [judge] table in csfoundry.toml")
    if JUDGES[name]["kind"] != "nlp":
        budget = settings.get("max_calls_per_run", 200)
        if run.RUN["judge_calls"] >= budget:
            message = "budget: the judge's " + str(budget) + " calls for this run are used up"
            raise RuntimeError(message + " ([judge] max_calls_per_run)")
        run.RUN["judge_calls"] = run.RUN["judge_calls"] + 1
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


def recorded_judgement(record, name):
    """In a replay: the judge's result that the recording saved, which must be of the same judge."""
    number = len(record["judged"])
    recording = record["recording"]
    if recording is None or number == len(recording["judged"]):
        raise RuntimeError("setup: judge call " + str(number + 1) + " is not in the recording" + RECORD_AGAIN)
    recorded = recording["judged"][number]
    if recorded["judge"] != name:
        message = "setup: judge call " + str(number + 1) + " asks " + name + ", but the recording asked "
        raise RuntimeError(message + recorded["judge"] + RECORD_AGAIN)
    return recorded


def grade_result(name, result, threshold):
    """Pass or fail the test on the judge's verdict, with its score and its reason. Each key of the result starts
    with the judge's name, like relevance_result or indirect_attack_label."""
    key = name
    reason = str(result.get(key + "_reason") or "")
    if name in LABEL_JUDGES:
        answer = result.get(key + "_label")
        if answer is not True and answer is not False:
            raise RuntimeError("judge: " + name + " gave no yes or no (" + str(answer) + "): " + reason)
        words = "Answered " + yes_or_no(answer) + " (a pass is " + yes_or_no(LABEL_JUDGES[name]) + "). " + reason
        checks.grade("judge " + name, answer == LABEL_JUDGES[name], words)
        return
    score = result.get(key + "_score", result.get(key))
    verdict = result.get(key + "_result")
    if threshold is None or threshold == result.get(key + "_threshold"):
        threshold = result.get(key + "_threshold")
    else:
        # A replay with a new threshold: the saved score against it, with no new judge call.
        verdict = verdict_of(name, score, threshold, verdict)
    if verdict not in ["pass", "fail"]:
        raise RuntimeError("judge: " + name + " gave no verdict (" + str(verdict) + "): " + reason)
    if name in YES_NO_SCORES:
        words = "Score " + str(score) + " (1 is a pass, 0 a fail). " + reason
    else:
        words = "Score " + str(score) + " (threshold " + str(threshold) + "). " + reason
    checks.grade("judge " + name, verdict == "pass", words)


def yes_or_no(answer):
    """True as "yes", False as "no"."""
    if answer:
        return "yes"
    return "no"


def verdict_of(name, score, threshold, saved_verdict):
    """pass or fail: a score against a threshold. The saved verdict when the score is not a number."""
    if not isinstance(score, (int, float)) or math.isnan(score):
        return saved_verdict
    # The safety judges score harm, so for them a lower score is better.
    if name in HARM_JUDGES:
        passed = score <= threshold
    else:
        passed = score >= threshold
    if passed:
        return "pass"
    return "fail"
