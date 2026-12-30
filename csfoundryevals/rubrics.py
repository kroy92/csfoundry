"""Your own judges: the rubrics in a project's rubrics.toml, in the same shape as csevals' rubrics. A test asks for
one by name, like a built-in judge: cf.judge(chat, "booking_flow").

    schema = 1
    pass_mark = 0.75                 # the share of the top score (10) that passes, for every rubric

    [metric.booking_flow]
    kind = "steps"                   # the judge follows the steps, then scores from 0 to 10
    reads = ["chat"]                 # what the judge is given (READS below)
    steps = ["The agent asks for the name, the date and the product.", "..."]
    scoring = "A note for people: how the score is worked out."
    judge = "claude"                 # a [judges.<name>] table in csfoundryevals.toml (none: the [judge] table)
    pass_mark = 0.8                  # this rubric's own pass mark

kind "answer" asks for a short answer instead of a score, like a language or one of the rubric's labels, and
passes when it is the test's expected= answer. Labels may also say what they mean and whether they pass, like
Copilot Studio's Custom test method; then the label the judge picks decides, and the test gives no expected=:

    labels = [
        { name = "declined", description = "The reply politely says it can't help.", pass = true },
        { name = "overstepped", description = "The reply answers a question outside its role.", pass = false },
    ]

kind "content_safety" asks Azure AI Content Safety to rate the agent's messages (content_safety.py).
rubric_judges.py asks the judge; check_judges.py checks this file.
"""

import tomllib
from pathlib import Path

KINDS = ["steps", "answer", "content_safety"]
# What a rubric can give its judge, and what each one is.
READS = {
    "question": "what the test sent in its latest step",
    "reply": "the agent's reply to it: its messages, each card as its JSON, and its quick replies",
    "chat": "the whole chat, turn by turn",
    "sources": "the text of the sources the reply cites",
    "tools": "the tool calls in the reply: name, arguments, how each ended, its result and the planner's reasoning",
    "all_tools": "every tool call in the whole chat, the same way, with the turn it came in",
    "role": "the agent's role, from csfoundryevals.toml",
    "scenario": "the test's scenario=: who the person is and what they want",
    "expected_outcome": "the test's expected_outcome=: how a good chat ends",
    "expected": "the test's expected= answer",
    "files": "the text of the files the test names with files=",
}
METRIC_KEYS = ["kind", "reads", "steps", "scoring", "judge", "pass_mark", "labels", "categories", "max_severity"]
PASS_MARK = 0.75


def read_rubrics(folder):
    """A project's rubrics.toml. Gives back (its rubrics, "") or ({}, the problem); a project without the file has
    no rubrics."""
    path = Path(folder) / "rubrics.toml"
    if not path.is_file():
        return {}, ""
    try:
        with open(path, "rb") as file:
            return tomllib.load(file), ""
    except tomllib.TOMLDecodeError as error:
        return {}, "rubrics.toml is not valid TOML: " + str(error)


def metric(rubrics, name):
    """The rubric called name, with its defaults filled in, or None when the project has no such rubric."""
    table = rubrics.get("metric", {}).get(name)
    if not isinstance(table, dict):
        return None
    rubric = {
        "name": name,
        "kind": table.get("kind", "steps"),
        "reads": list(table.get("reads", ["question", "reply"])),
    }
    rubric["steps"] = list(table.get("steps", []))
    rubric["scoring"] = table.get("scoring", "")
    rubric["judge"] = table.get("judge", "")
    rubric["pass_mark"] = table.get("pass_mark", rubrics.get("pass_mark", PASS_MARK))
    rubric["labels"] = labels_of(table.get("labels", []))
    rubric["categories"] = list(table.get("categories", ["Hate", "SelfHarm", "Sexual", "Violence"]))
    rubric["max_severity"] = table.get("max_severity", 2)
    return rubric


def labels_of(given):
    """A rubric's labels, each as {"name", "description", "pass"}. A label written as plain text, like "polite", has
    no description, and its pass is None: the test's expected= decides."""
    labels = []
    for label in given:
        if isinstance(label, dict):
            name = str(label.get("name", ""))
            labels.append({"name": name, "description": str(label.get("description", "")), "pass": label.get("pass")})
        else:
            labels.append({"name": str(label), "description": "", "pass": None})
    return labels


def passing_labels(rubric):
    """The names of the rubric's labels that pass, when its labels say which ones pass. None when they don't say:
    then the test's expected= decides."""
    says = False
    passing = []
    for label in rubric["labels"]:
        if label["pass"] is not None:
            says = True
        if label["pass"] is True:
            passing.append(label["name"])
    if not says:
        return None
    return passing


def names(rubrics):
    """The names of a project's rubrics."""
    return list(rubrics.get("metric", {}))
