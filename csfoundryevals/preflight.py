"""The preflight: before a live run's first chat, check what the run needs, so a problem stops it at once with its
own exit code (exit_codes.py). Nothing here opens a chat or asks the judge to score anything.
- Every environment variable the project uses is set (3).
- Each agent's sign-in gives a token: MSAL, azure-identity or Direct Line (3, or 4 when a service can't be
  reached). Its sign-in cards can be answered: an SSO sign-in is saved, a manual one has a person there (3).
- The judge's service takes its sign-in: it lists its models, which costs nothing (3, or 4).
- Dataverse's and Application Insights' sign-ins give a token (3), when the chosen tests use them.
A rejudge (pytest --rejudge) replays the chats and calls only the judges, so its preflight checks only the judge:
its variables and its sign-in.
"""

import re
from pathlib import Path

import requests

from csfoundryevals import agents_sdk, directline, exit_codes, masking, project, run, sign_in_app, sign_in_user
from csfoundryevals.exit_codes import problem_of_status

# A test opens a chat with cf.start("name"): the preflight reads these to know which agents a run needs.
START_CALL = re.compile(r"""cf\.start\(\s*["']([^"']+)["']""")
ANY_START = re.compile(r"cf\.start\(")
# The steps and checks that read Dataverse or Application Insights. A run whose tests use none of them doesn't need
# those sign-ins: a pipeline may run only some of a project's tests.
DATAVERSE_CALL = re.compile(r"cf\.(read_rows|expect_rows|expect_no_rows|expect_balanced)\(")
APP_INSIGHTS_CALL = re.compile(r"cf\.expect_answer_outcome\(")


def run_preflight(settings, folder, attended):
    """Run the preflight on a project, print what it finds, and give back the exit code."""
    # On a laptop the values come from the project's .env file; a pipeline's own variables win.
    project.load_env_file(folder)
    codes = []
    for code, words in preflight(settings, folder, attended):
        masking.say(words)
        codes.append(code)
    if len(codes) == 0:
        masking.say("Preflight OK: the variables are set, and the sign-ins and the judge work.")
    return exit_codes.first_to_fix(codes)


def preflight(settings, folder, attended, agent_names=None, services=None):
    """Check a project before its first chat: every agent, or with agent_names only those (the ones the selected
    tests start), and Dataverse and Application Insights, or with services only those the selected tests use.
    Gives back the problems, each as [exit code, words]."""
    problems = variables_not_set(project.variables_of(settings, agent_names, services))
    # Without its variables no sign-in can work, so the rest waits until they are set.
    if len(problems) > 0:
        return problems

    for name in settings["agents"]:
        if agent_names is None or name in agent_names:
            check_agent(project.agent_of(settings, name, folder), attended, problems)
    if "judge" in settings:
        problem = judge_problem(settings["judge"])
        if problem != "":
            problems.append([exit_codes.code_of(problem), "Judge: " + problem])
    if "dataverse" in settings and (services is None or "dataverse" in services):
        try:
            dataverse_token(settings["dataverse"])
        except RuntimeError as error:
            problems.append([exit_codes.code_of(str(error)), "Dataverse: " + str(error)])
    # Application Insights' sign-in, for expect_answer_outcome: a token, without reading anything.
    if "app_insights" in settings and (services is None or "app_insights" in services):
        try:
            sign_in_app.service_token(settings["app_insights"], "https://api.applicationinsights.io/.default")
        except RuntimeError as error:
            problems.append([exit_codes.code_of(str(error)), "Application Insights: " + str(error)])
    return problems


def before_calls(items, attended):
    """The preflight of a live run (for the agents the chosen tests start; every agent when items is None, as in
    a parallel run) or of a rejudge (only the judge). Gives back (exit code, the problems' words, masked)."""
    if run.RUN["mode"] == "replay":
        return exit_codes.PASSED, ""
    if run.is_live():
        names = None
        services = None
        if items is not None:
            names = agents_started(items)
            services = services_used(items)
        problems = preflight(run.RUN["settings"], run.RUN["folder"], attended, names, services)
    else:
        # A rejudge replays the chats, so only the judge needs checking.
        problems = judge_preflight(run.RUN["settings"])
    codes = []
    lines = []
    for code, words in problems:
        codes.append(code)
        lines.append(masking.mask_text(words))
    return exit_codes.first_to_fix(codes), "\n".join(lines)


def files_of(items):
    """The files the chosen tests are in, each once."""
    files = []
    for item in items:
        if str(item.path) not in files:
            files.append(str(item.path))
    return files


def services_used(items):
    """The services the chosen tests' files use: "dataverse" when one calls a Dataverse step or check, and
    "app_insights" when one calls expect_answer_outcome."""
    services = []
    for file in files_of(items):
        text = Path(file).read_text(encoding="utf-8")
        if DATAVERSE_CALL.search(text) and "dataverse" not in services:
            services.append("dataverse")
        if APP_INSIGHTS_CALL.search(text) and "app_insights" not in services:
            services.append("app_insights")
    return services


def agents_started(items):
    """The agents the chosen tests' files start with cf.start("..."). None (every agent) when a file starts a chat
    some other way, like cf.start(name), or when none is found."""
    names = []
    for file in files_of(items):
        text = Path(file).read_text(encoding="utf-8")
        found = START_CALL.findall(text)
        if len(found) != len(ANY_START.findall(text)):
            return None
        for name in found:
            if name not in names:
                names.append(name)
    if len(names) == 0:
        return None
    return names


def judge_preflight(settings):
    """Check only the judge, before a rejudge's first judge call. Gives back the problems, each as [exit code,
    words]."""
    if "judge" not in settings:
        message = "A rejudge calls the judge, but " + project.settings_name() + " has no [judge] table."
        return [[exit_codes.CONFIG, message]]
    problems = variables_not_set(project.service_variables(settings["judge"]))
    if len(problems) > 0:
        return problems
    problem = judge_problem(settings["judge"])
    if problem != "":
        problems.append([exit_codes.code_of(problem), "Judge: " + problem])
    return problems


def variables_not_set(names):
    """A problem for each of these environment variables that is not set."""
    problems = []
    for name in project.not_set(names):
        problems.append([exit_codes.SIGN_IN, "The environment variable " + name + " is not set."])
    return problems


def check_agent(agent, attended, problems):
    """Sign in to an agent as its chats will, without opening one, and add any problem found."""
    where = "Agent " + agent["name"] + ": "
    if agent.get("sign_in") == "manual" and not attended:
        problems.append([exit_codes.SIGN_IN, where + "manual sign-in needs a person at the keyboard"])
    try:
        agent_token(agent, attended)
        if agent.get("sign_in") == "sso":
            # The saved SSO sign-in, never asked for here.
            sign_in_user.get_token(agent, project.get_value(agent["sso_scope"]), False)
    except RuntimeError as error:
        problems.append([exit_codes.code_of(str(error)), where + str(error)])


def agent_token(agent, attended):
    """The token a chat with this agent starts with, by its auth setting (None for Direct Line's own token)."""
    method = agent["auth"]
    if method.startswith("user_"):
        # A missing sign-in is asked for only when a person is there to answer. user_cached never asks: it is for
        # pipelines, where csfoundryevals signin was run once beforehand.
        may_ask = attended and method != "user_cached"
        return sign_in_user.get_token(agent, agents_sdk.token_scope(agent), may_ask)
    if method.startswith("app_"):
        return sign_in_app.app_token(agent, agents_sdk.token_scope(agent))
    directline.new_token(agent)
    return None


def judge_problem(judge):
    """Sign in as the judge does and ask its service for its models. Gives back a problem that starts with its
    kind, like "sign-in: ...", or "" when the judge is ready."""
    headers = {}
    try:
        if judge.get("auth", "azure_cli") == "api_key":
            headers["api-key"] = project.get_secret(judge["api_key"])
        else:
            token = sign_in_app.service_token(judge, sign_in_app.COGNITIVE_SERVICES_SCOPE)
            headers["Authorization"] = "Bearer " + token
        url = project.get_value(judge["endpoint"]).rstrip("/") + "/openai/v1/models"
    except RuntimeError as error:
        return str(error)
    try:
        response = requests.get(url, headers=headers, timeout=30)
    except requests.RequestException:
        return "connection: could not reach the judge's endpoint"
    if response.status_code == 200:
        return ""
    # A sign-in the service won't take, like a token from another tenant than the judge's, gets 400.
    if response.status_code in [400, 401, 403]:
        status = str(response.status_code)
        return "sign-in: the judge's service refused the sign-in (" + status + "): " + response.text[:200]
    return problem_of_status(response.status_code) + ": " + response.text[:200]


def dataverse_token(table):
    """A token for the project's Dataverse, signed in as its auth setting says (nothing is read)."""
    url = project.get_value(table["url"]).rstrip("/")
    return sign_in_app.service_token(table, url + "/.default")
