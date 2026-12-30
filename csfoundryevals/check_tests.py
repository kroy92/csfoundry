"""Check a project's test files without running them, for csfoundryevals check: every cf.<name> is one of
csfoundryevals' steps, checks or judges; every cf.start("...") names an agent in csfoundryevals.toml and every
cf.judge(chat, "...") a judge or a rubric; and a test that changes data (cf.writes) can run live: [limits]
max_write_tests_per_run lets it, and the agents it starts have writes_allowed = true. Each problem names the file
and the line.
"""

import re

import csfoundryevals
from csfoundryevals import judges, project, rubrics
from csfoundryevals.check_project import did_you_mean

CF_NAME = re.compile(r"\bcf\.([A-Za-z_][A-Za-z0-9_]*)")
START_CALL = re.compile(r"""cf\.start\(\s*["']([^"']+)["']""")
JUDGE_CALL = re.compile(r"""cf\.judge\(\s*[A-Za-z_][A-Za-z0-9_]*\s*,\s*["']([^"']+)["']""")


def problems_of(folder, settings, rubric_data):
    """Every problem in the project's test files (tests/test_*.py), one line each. Gives back (problems, how many
    test files there are)."""
    problems = []
    paths = sorted((folder / "tests").glob("**/test_*.py"))
    known_judges = list(judges.JUDGES) + rubrics.names(rubric_data)
    for path in paths:
        where = path.relative_to(folder).as_posix()
        lines = path.read_text(encoding="utf-8").splitlines()
        for number in range(len(lines)):
            line_problems(where + " line " + str(number + 1), lines[number], settings, known_judges, problems)
        writes_problems(where, "\n".join(lines), settings, problems)
    return problems, len(paths)


def line_problems(where, line, settings, known_judges, problems):
    """The cf names, agents and judges one line of a test file uses."""
    for name in CF_NAME.findall(line):
        if name not in csfoundryevals.__all__:
            problems.append(where + ": csfoundryevals has no cf." + name + did_you_mean(name, csfoundryevals.__all__))
    agents = list(settings.get("agents", {}))
    for name in START_CALL.findall(line):
        if name not in agents:
            message = where + ": " + project.settings_name() + " has no agent " + name
            problems.append(message + did_you_mean(name, agents))
    for name in JUDGE_CALL.findall(line):
        if name not in known_judges:
            message = where + ": there is no judge " + name + ", built in or in rubrics.toml"
            problems.append(message + did_you_mean(name, known_judges))


def writes_problems(where, text, settings, problems):
    """A test that changes data (cf.writes) must be able to run live: within the cap, with agents that may write.
    Each test is a function, so the file is read one function at a time."""
    most = settings.get("limits", {}).get("max_write_tests_per_run", 0)
    for function in text.split("\ndef ")[1:]:
        if "cf.writes(" not in function:
            continue
        name = function.split("(")[0]
        if most == 0:
            message = where + " " + name + ": changes data (cf.writes), but [limits] max_write_tests_per_run is 0"
            problems.append(message + ", so it can't run live")
        for agent in START_CALL.findall(function):
            if agent in settings.get("agents", {}) and not settings["agents"][agent].get("writes_allowed", False):
                message = where + " " + name + ": changes data with agent " + agent
                problems.append(message + ", which has no writes_allowed = true")
