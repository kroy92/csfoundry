"""A judge's calls, counted and kept: each call counts toward the run's budget, each live judge call is saved,
masked, in the run's private folder (and linked from the report), and a replay takes each judge's result from the
test's recording instead of calling it, when the judge would be given the same (given_to_judge).
"""

import hashlib
import json

from csfoundryevals import foundry_inputs, masking, run, shared, whole_chats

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


def given_to_judge(rubric, expected, chat, given, needs):
    """What the test and the project give a judge besides the chat: the expected answer, the agent's role for the
    judges that read it, or a rubric's own settings and the rest of what it reads (each file, in order, as a
    fingerprint, not its text). A replay reuses a recorded verdict only when these are the same. A new threshold,
    or a new expected answer that an answer rubric's answer is only compared with, needs no new call, so they are
    not here. needs is what a built-in judge is given (judges.py JUDGES)."""
    if rubric is None:
        kept = {}
        if expected is not None:
            kept["expected"] = expected
        # The agent judges are given the agent's role as the chat's first message (foundry_inputs.py).
        if "messages" in needs:
            kept["role"] = chat["agent"].get("role", "")
        return kept
    kept = {"rubric": rubric_settings(rubric)}
    values = {"expected": expected, "scenario": given["scenario"], "expected_outcome": given["expected_outcome"]}
    values["role"] = chat["agent"].get("role", "")
    for read in ["expected", "scenario", "expected_outcome", "role"]:
        if read in rubric["reads"]:
            kept[read] = values[read]
    if "files" in rubric["reads"]:
        # A list keeps the files' order and repeats, which change what the judge reads.
        kept["files"] = []
        for file, text in given["files"]:
            kept["files"].append([file, hashlib.sha256(text.encode("utf-8")).hexdigest()])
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


def position_of(chat, whole_chat, rubric):
    """The chat number and the first and last turns the judge sees."""
    position = {"chat_number": chat["number"], "first_turn": 0, "last_turn": len(chat["turns"]) - 1}
    if whole_chat:
        position["first_turn"] = 1  # The SDK leaves out the greeting.
        return position
    if rubric is not None:
        if rubric["kind"] == "content_safety":
            return position
        reads = rubric["reads"]
        if "question" not in reads and "reply" not in reads and "sources" not in reads and "tools" not in reads:
            return position
    start = foundry_inputs.judged_start(chat)
    if rubric is not None and ("chat" in reads or "all_tools" in reads):
        position["step_start"] = start
    else:
        position["first_turn"] = start
    step = chat["step_start"]
    turn = chat["turns"][step]
    if start < step and turn.get("sent") is None and not foundry_inputs.is_sign_in(turn):
        position["wait_start"] = start
    return position


def could_be_next_call(record, chat, name):
    """Could the next saved verdict belong to the check we just skipped?"""
    recording = record["recording"]
    number = len(record["judged"])
    if recording is None or number >= len(recording["judged"]):
        return False
    old = recording["judged"][number]
    if old["judge"] != name or old.get("whole_chat", False):
        return False
    last = len(chat["turns"]) - 1
    return old.get("chat_number", chat["number"]) == chat["number"] and old.get("last_turn", last) == last


def check_button_call(record, chat, name, needs, expected):
    """A local button used to let this judge grade the previous reply, shifting later calls."""
    if not could_be_next_call(record, chat, name):
        return
    if foundry_inputs.had_material(chat, chat["before_button"], name, needs, expected):
        record["possible_shift"] = "a local button"


def check_call_order(record, chat, name, needs, expected, position):
    """Later calls need positions when a judge call may have been added or skipped."""
    recording = record["recording"]
    number = len(record["judged"])
    if "wait_start" in position and recording is not None and number < len(recording["judged"]):
        old = recording["judged"][number]
        same_judge = old["judge"] == name and not old.get("whole_chat", False)
        if not same_judge or position_problem(old, position):
            if not foundry_inputs.had_material(chat, chat["step_start"], name, needs, expected):
                record["possible_shift"] = "a wait"
    if "possible_shift" in record:
        position["possible_shift"] = record["possible_shift"]


def position_problem(recorded, position):
    """Explain a different span, tolerating absent legacy fields only for unaffected calls."""
    labels = {"chat_number": "chat", "first_turn": "first turn", "last_turn": "last turn"}
    for part in labels:
        if part in recorded and recorded[part] != position.get(part):
            return (
                "has " + labels[part] + " " + str(position.get(part)) + ", but the recording has " + str(recorded[part])
            )
    if recorded.get("step_start") != position.get("step_start"):
        return "needs a matching step start for the mixed rubric"
    if "wait_start" in position or "step_start" in position or "possible_shift" in position:
        for part in labels:
            if part not in recorded:
                if "wait_start" in position:
                    return "cannot verify the question and reply included by the wait"
                if "possible_shift" in position:
                    return "cannot verify which reply was judged after " + position["possible_shift"]
                return "cannot verify the mixed rubric's step and chat boundaries"
    return ""


def recorded_judgement(record, name, whole_chat, given, position):
    """In a replay: the judge's result that the recording saved, which must be of the same judge, about the same
    thing (the latest reply, or the whole chat), given the same besides the chat (given_to_judge)."""
    number = len(record["judged"])
    recording = record["recording"]
    calls = []
    if recording is not None:
        calls = recording["judged"]
    if "wait_start" in position and (
        number >= len(calls) or calls[number]["judge"] != name or calls[number].get("whole_chat", False)
    ):
        raise RuntimeError("setup: the wait can change which judges have material to grade" + JUDGE_AGAIN)
    if number >= len(calls):
        raise RuntimeError("setup: judge call " + str(number + 1) + " is not in the recording" + JUDGE_AGAIN)
    recorded = calls[number]
    if recorded["judge"] != name:
        message = "setup: judge call " + str(number + 1) + " asks " + name + ", but the recording asked "
        raise RuntimeError(message + recorded["judge"] + JUDGE_AGAIN)
    # Recordings made before whole chats could be judged have no whole_chat.
    if recorded.get("whole_chat", False) != whole_chat:
        message = "setup: judge call " + str(number + 1) + " judges " + what_is_judged(whole_chat)
        raise RuntimeError(message + ", but the recording judged " + what_is_judged(not whole_chat) + JUDGE_AGAIN)
    problem = position_problem(recorded, position)
    if problem:
        message = "setup: judge call " + str(number + 1) + " (" + name + ") " + problem
        raise RuntimeError(masking.mask_text(message) + JUDGE_AGAIN)
    missing = missing_evidence(recorded, given)
    if missing:
        message = "setup: judge call " + str(number + 1) + " (" + name + ") was recorded before csfoundryevals kept "
        raise RuntimeError(message + missing + JUDGE_AGAIN)
    changed = different_input(recorded, given)
    if changed:
        message = "setup: judge call " + str(number + 1) + " (" + name + ") was recorded with another "
        raise RuntimeError(message + changed + JUDGE_AGAIN)
    return recorded


def missing_evidence(recorded, given):
    """What an older recording didn't keep, so a replay can't tell whether its judge read the same: the agent's
    role, or the files in order (it kept none, or {file: fingerprint}, which has no order or repeats). "" when it
    kept all the judge reads."""
    old = recorded.get("given", {})
    if "role" in given and "role" not in old:
        return "the agent's role"
    if "files" in given and not isinstance(old.get("files"), list):
        return "its files in order"
    return ""


def different_input(recorded, given):
    """Name the first changed input that the recording can tell us about."""
    if "given" in recorded:
        for part in GIVEN_PARTS:
            if masking.comparable(recorded["given"].get(part)) != masking.comparable(given.get(part)):
                return GIVEN_PARTS[part]
    return ""


def what_is_judged(whole_chat):
    """The words for what a judge looks at."""
    if whole_chat:
        return "the whole chat"
    return "the latest reply"
