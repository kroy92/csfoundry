"""A judge's calls, counted and kept: each call counts toward the run's budget, each live judge call is saved,
masked, in the run's private folder (and linked from the report), and a replay takes each judge's result from the
test's recording instead of calling it, when the judge would be given the same (given_to_judge).
"""

import hashlib
import json

from csfoundryevals import masking, rubric_judges, run, shared, whole_chats

# What a replay says when its judge calls don't match the recording (the chats did, by then).
JUDGE_AGAIN = "; judge the test again with pytest --rejudge --record"
# The parts of what a judge is given besides the chat, and their names in a replay's message.
GIVEN_PARTS = {
    "expected": "expected answer",
    "rubric": "rubric in rubrics.toml",
    "scenario": "scenario",
    "expected_outcome": "expected outcome",
    "role": "agent's role",
    "files": "files",
}


def given_to_judge(rubric, expected, chat, given):
    """What the test and the project give a judge besides the chat: the expected answer, or a rubric's own
    settings and the rest of what it reads (each file as a fingerprint, not its text). A replay reuses a recorded
    verdict only when these are the same. A new threshold, or a new expected answer that an answer rubric's
    answer is only compared with, needs no new call, so they are not here."""
    if rubric is None:
        if expected is None:
            return {}
        return {"expected": expected}
    kept = {"rubric": rubric_settings(rubric)}
    values = {"expected": expected, "scenario": given["scenario"], "expected_outcome": given["expected_outcome"]}
    values["role"] = chat["agent"].get("role", "")
    for read in ["expected", "scenario", "expected_outcome", "role"]:
        if read in rubric["reads"]:
            kept[read] = values[read]
    if "files" in rubric["reads"]:
        kept["files"] = {}
        for file in given["files"]:
            text = rubric_judges.file_text(file)
            kept["files"][file] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return kept


def rubric_settings(rubric):
    """A rubric's settings that change what its judge is asked. Not its pass mark, its note for people, its judge
    model or which of its labels pass: a replay grades again with those, and pytest --rejudge tries a new model."""
    labels = []
    for label in rubric["labels"]:
        labels.append([label["name"], label["description"]])
    settings = {"kind": rubric["kind"], "reads": rubric["reads"], "steps": rubric["steps"], "labels": labels}
    if rubric["kind"] == "content_safety":
        settings["categories"] = rubric["categories"]
    return settings


def calls_needed(kind, inputs):
    """How many calls to a service a judge of this kind (a built-in judge's, or a rubric's) makes: a model judge of
    a whole chat calls once for each turn, content safety rates each message, and every other judge calls once."""
    if kind == "content_safety":
        return len(inputs["messages"])
    if kind == "model" and "conversation" in inputs:
        return len(whole_chats.said_by_person(inputs))
    return 1


def count_calls(calls):
    """Count a judge's calls toward the run's budget ([judge] max_calls_per_run, and max_tokens_per_run when it is
    set), or stop when it is used up."""
    # In a parallel run (pytest -n) the workers share these counts (shared.py).
    most_tokens = run.RUN["settings"].get("judge", {}).get("max_tokens_per_run")
    tokens = shared.count("judge_tokens")
    if most_tokens is not None and tokens >= most_tokens:
        message = "budget: the judges have used " + str(tokens) + " tokens in this run"
        raise RuntimeError(message + " ([judge] max_tokens_per_run = " + str(most_tokens) + ")")
    budget = run.RUN["settings"].get("judge", {}).get("max_calls_per_run", 200)
    if not shared.add("judge_calls", calls, budget):
        message = "budget: the judge's " + str(budget) + " calls for this run are used up"
        raise RuntimeError(message + " ([judge] max_calls_per_run)")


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


def recorded_judgement(record, name, whole_chat, given):
    """In a replay: the judge's result that the recording saved, which must be of the same judge, about the same
    thing (the latest reply, or the whole chat), given the same besides the chat (given_to_judge)."""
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
    # Recordings made before csfoundryevals kept what a judge was given have none, and replay as before.
    if "given" in recorded:
        for part in GIVEN_PARTS:
            if masking.comparable(recorded["given"].get(part)) != masking.comparable(given.get(part)):
                message = "setup: judge call " + str(number + 1) + " (" + name + ") was recorded with another "
                raise RuntimeError(message + GIVEN_PARTS[part] + JUDGE_AGAIN)
    return recorded


def what_is_judged(whole_chat):
    """The words for what a judge looks at."""
    if whole_chat:
        return "the whole chat"
    return "the latest reply"
