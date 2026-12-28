"""A judge's calls, counted and kept: each call counts toward the run's budget, each live judge call is saved,
masked, in the run's private folder (and linked from the report), and a replay takes each judge's result from the
test's recording instead of calling it.
"""

import json

from csfoundry import masking, run, shared

# What a replay says when its judge calls don't match the recording (the chats did, by then).
JUDGE_AGAIN = "; judge the test again with pytest --rejudge --record"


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
