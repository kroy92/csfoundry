"""Check the judges' settings, beside csfoundryevals.toml's own checks (check_project.py): the named judges in
[judges.<name>], [content_safety], and the rubrics in rubrics.toml. Each problem is one line that says where it is
and what to change.
"""

from csfoundryevals import content_safety, judge_models, judges, project, rubrics
from csfoundryevals.check_project import (
    JUDGE_SIGN_IN,
    check_choice,
    check_env,
    check_keys,
    check_service_sign_in,
    did_you_mean,
    table_at,
)

SIGN_IN_KEYS = ["auth", "api_key", "tenant_id", "client_id", "service_connection_id"]
NAMED_JUDGE_KEYS = ["provider", "endpoint", "deployment", "api_version", "reasoning_effort", "timeout_s"]
NAMED_JUDGE_KEYS = NAMED_JUDGE_KEYS + SIGN_IN_KEYS
CONTENT_SAFETY_KEYS = ["endpoint", "timeout_s"] + SIGN_IN_KEYS
RUBRICS_KEYS = ["schema", "pass_mark", "metric"]
# A label written as a table, like Copilot Studio's Custom test method: its name, what it means, and whether it passes.
LABEL_KEYS = ["name", "description", "pass"]
LABEL_EXAMPLE = '{ name = "declined", description = "The reply politely says it can\'t help.", pass = true }'


def problems_of(settings, rubric_data):
    """Every problem in the judges' settings and in rubrics.toml (empty when they are right)."""
    problems = []
    where = project.settings_name()
    named = table_at(where, settings, "judges", problems)
    for name in named:
        check_named_judge(where + " [judges." + name + "]", named[name], problems)
    if "content_safety" in settings:
        table = table_at(where, settings, "content_safety", problems)
        check_service(where + " [content_safety]", table, CONTENT_SAFETY_KEYS, problems)
    if len(rubric_data) > 0:
        check_rubrics(rubric_data, settings, problems)
    return problems


def check_named_judge(where, table, problems):
    """A named judge: its provider, model address and deployment, reasoning effort and sign-in."""
    if not isinstance(table, dict):
        problems.append(where + ": must be a table, like [judges.claude]")
        return
    check_service(where, table, NAMED_JUDGE_KEYS, problems)
    check_choice(where + " provider", table.get("provider", "azure_openai"), judge_models.PROVIDERS, problems)
    if "deployment" not in table:
        problems.append(where + ": needs deployment, the model's deployment name")
    if "reasoning_effort" in table:
        check_choice(where + " reasoning_effort", table["reasoning_effort"], judge_models.EFFORTS, problems)


def check_service(where, table, known_keys, problems):
    """A service's table: its known settings, its endpoint, and a sign-in with what it needs."""
    check_keys(where, table, known_keys, problems)
    if "endpoint" not in table:
        problems.append(where + ": needs endpoint")
    check_choice(where + " auth", table.get("auth", "azure_cli"), JUDGE_SIGN_IN, problems)
    check_env(where, table, problems)
    check_service_sign_in(where, table, problems)
    check_timeout(where, table, problems)


def check_timeout(where, table, problems):
    """timeout_s, if it is there, is a number of seconds above 0."""
    timeout = table.get("timeout_s", 1)
    if not isinstance(timeout, (int, float)) or timeout <= 0:
        problems.append(where + ": timeout_s must be a number of seconds above 0, like timeout_s = 120")


def check_rubrics(data, settings, problems):
    """rubrics.toml: its schema, its pass mark, and each rubric."""
    where = "rubrics.toml"
    check_keys(where, data, RUBRICS_KEYS, problems)
    if data.get("schema") != 1:
        problems.append(where + ": needs schema = 1")
    check_pass_mark(where, data.get("pass_mark", rubrics.PASS_MARK), problems)
    metrics = table_at(where, data, "metric", problems)
    for name in metrics:
        table = metrics[name]
        place = where + " [metric." + name + "]"
        if not isinstance(table, dict):
            problems.append(place + ": must be a table, like [metric." + name + "]")
        elif name in judges.JUDGES:
            problems.append(place + ": " + name + " is a built-in judge's name, so give this rubric another one")
        else:
            check_rubric(place, table, settings, problems)


def check_rubric(where, table, settings, problems):
    """One rubric: its settings, its kind, and what that kind needs."""
    check_keys(where, table, rubrics.METRIC_KEYS, problems)
    kind = table.get("kind", "steps")
    check_choice(where + " kind", kind, rubrics.KINDS, problems)
    if kind == "content_safety":
        check_safety_rubric(where, table, settings, problems)
        return
    steps = table.get("steps")
    if not isinstance(steps, list) or len(steps) == 0:
        problems.append(where + ": needs steps, the list of steps its judge follows")
    for read in table.get("reads", ["question", "reply"]):
        if read not in rubrics.READS:
            problems.append(where + ": reads has no '" + str(read) + "'" + did_you_mean(str(read), list(rubrics.READS)))
    check_rubric_judge(where, table.get("judge", ""), settings, problems)
    check_pass_mark(where, table.get("pass_mark", rubrics.PASS_MARK), problems)
    check_labels(where, table, problems)


def check_labels(where, table, problems):
    """Labels written as tables, each saying what it means and whether it passes. Labels written as plain text,
    like "polite", are checked as they always were: not at all."""
    tables = label_tables(where, table.get("labels", []), problems)
    if len(tables) == 0:
        return
    if table.get("kind", "steps") != "answer":
        problems.append(where + ': only a rubric of kind = "answer" has labels that pass or fail')
    if "expected" in table.get("reads", []):
        problems.append(where + ": its labels say which ones pass, so it can't read expected (the judge would see it)")
    names = []
    passing = 0
    for label in tables:
        check_label(where, label, names, problems)
        if label.get("pass") is True:
            passing = passing + 1
    if len(tables) < 2:
        problems.append(where + ": needs at least two labels, so the judge has a choice")
    if passing == 0:
        problems.append(where + ": no label has pass = true, so nothing could pass")


def label_tables(where, labels, problems):
    """The labels written as tables, or none when they are all plain text. A mix of the two is a problem."""
    if not isinstance(labels, list):
        return []
    tables = []
    for label in labels:
        if isinstance(label, dict):
            tables.append(label)
    if len(tables) > 0 and len(tables) != len(labels):
        problems.append(where + ": write every label as text, or every label as a table, like " + LABEL_EXAMPLE)
        return []
    return tables


def check_label(where, label, names, problems):
    """One label table: a name not used before, a description in words, and pass = true or false."""
    check_keys(where + " label", label, LABEL_KEYS, problems)
    name = label.get("name")
    if not isinstance(name, str) or name.strip() == "":
        problems.append(where + ": each label needs a name, like " + LABEL_EXAMPLE)
        return
    if name.strip().lower() in names:
        problems.append(where + ": the label '" + name + "' is there twice")
    names.append(name.strip().lower())
    if not isinstance(label.get("description", ""), str):
        problems.append(where + " label '" + name + "': description must be text")
    if label.get("pass") is not True and label.get("pass") is not False:
        problems.append(where + " label '" + name + "': needs pass = true or pass = false")


def check_rubric_judge(where, name, settings, problems):
    """The judge a rubric asks: the [judge] table, or a named one in [judges.<name>]."""
    if name == "" and "judge" not in settings:
        problems.append(where + ": its judge is the [judge] table, which " + project.settings_name() + " does not have")
    elif name != "" and name not in settings.get("judges", {}):
        message = where + ": " + project.settings_name() + " has no [judges." + name + "]"
        problems.append(message + did_you_mean(name, list(settings.get("judges", {}))))


def check_safety_rubric(where, table, settings, problems):
    """A content_safety rubric: Azure AI Content Safety's settings, its categories and its highest severity."""
    if "content_safety" not in settings:
        message = where + ": needs a [content_safety] table in " + project.settings_name()
        problems.append(message + ", with the service's endpoint")
    categories = table.get("categories", content_safety.CATEGORIES)
    if not isinstance(categories, list) or not categories:
        problems.append(where + ": categories must be a nonempty list of names")
    else:
        for category in categories:
            if category not in content_safety.CATEGORIES:
                problems.append(where + ": categories has no '" + str(category) + "'")
            elif categories.count(category) > 1:
                problems.append(where + ": list each category only once")
                break
    severity = table.get("max_severity", 2)
    if not isinstance(severity, int) or severity < 0 or severity > 6:
        problems.append(where + ": max_severity must be a whole number from 0 to 6")


def check_pass_mark(where, mark, problems):
    """A pass mark is the share of the top score that passes: more than 0, at most 1."""
    if not isinstance(mark, (int, float)) or mark <= 0 or mark > 1:
        problems.append(where + ": pass_mark must be more than 0 and at most 1, like 0.75")
