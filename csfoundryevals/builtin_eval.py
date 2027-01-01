"""csfoundryevals builtin-eval: run an agent's test set in Copilot Studio's own evaluation (the agent's Evaluation tab)
through the Power Platform API, and make a csfoundryevals run of its results, with the usual reports and a row in the
trend; or write the CSV a test set is made from (docs/builtin-eval.md).

Microsoft documents the API in "Automate agent evaluations with Power Platform API". csfoundryevals finds the test set
by its name, starts a run, reads it every 20 seconds until it has finished, and reads its results. They give each
test case's id and each method's result, but not the question: that is in the test case's row in Dataverse
(botcomponents), which csfoundryevals reads (GET only) when the project has a [dataverse] table. The maker signs in
with a device code once; the sign-in is saved like a test user's.
"""

import csv
import io
import json
import time

import requests

from csfoundryevals import dataverse, exit_codes, history, masking, project, report, run, sign_in_user
from csfoundryevals.exit_codes import problem_of_status

API = "https://api.powerplatform.com/copilotstudio/environments/"
API_VERSION = "?api-version=2024-10-01"
SCOPE = "https://api.powerplatform.com/.default"
FINISHED = ["Completed", "Failed", "Abandoned", "Cancelled", "Deleted"]
WAIT_S = 20
MOST_WAITS = 90  # 30 minutes
# A method's status, and the result csfoundryevals' reports give it. An Error is not the agent's failure.
STATUSES = {"Pass": "pass", "Fail": "fail", "Invalid": "n/a"}


def testset_text(folder, agent_name):
    """The CSV a test set is made from: each recorded chat with the agent that sent one message, its question once.
    A message with files is left out, because a test set's row can't carry a file. The import takes the expected
    answer too, empty here: methods like General quality need none."""
    questions = []
    for path in sorted((folder / "recordings").glob("*/*.json")):
        recording = json.loads(path.read_text(encoding="utf-8"))
        for chat in recording["chats"]:
            sent = []
            has_files = False
            for turn in chat["turns"]:
                if turn["sent"] is not None and turn["sent"].get("type") == "message":
                    sent.append(turn["sent"].get("text", ""))
                    if turn["sent"].get("attachments"):
                        has_files = True
            if chat["agent"] == agent_name and len(sent) == 1 and not has_files and sent[0] not in questions:
                questions.append(sent[0])
    output = io.StringIO()
    writer = csv.writer(output, quoting=csv.QUOTE_ALL, lineterminator="\n")
    writer.writerow(["question", "expectedResponse"])
    for question in questions:
        writer.writerow([question, ""])
    return output.getvalue()


def maker_of(folder, agent):
    """The maker who runs the evaluations, as csfoundryevals signs in a test user: with a device code once, then the
    saved sign-in."""
    table = agent["builtin_eval"]
    maker = {"name": agent["name"] + "-builtin-eval", "folder": folder, "auth": "user_device_code"}
    maker["tenant_id"] = table["tenant_id"]
    maker["client_id"] = table["client_id"]
    maker["user"] = table["user"]
    maker["cloud"] = agent.get("cloud", "Prod")
    return maker


def run_builtin(folder, settings, agent, testset, published):
    """Run the test set in the built-in evaluation, and make a csfoundryevals run of its results. Gives back the run's
    exit code."""
    started = time.monotonic()
    token = sign_in_user.get_token(maker_of(folder, agent), SCOPE, True)
    table = agent["builtin_eval"]
    testset_id = find_testset(table, token, testset)
    masking.say("Running test set '" + testset + "' in Copilot Studio's evaluation...")
    finished = run_testset(table, token, testset_id, published)
    questions = {}
    if "dataverse" in settings:
        questions = questions_of(settings["dataverse"], finished)
    results = results_of(finished, questions)
    codes = []
    for result in results:
        codes.append(result["code"])
    # A run that didn't complete, or gave no results, proves nothing: that is the service's problem, never a pass.
    state = str(finished.get("state"))
    problem = ""
    if state != "Completed" or len(results) == 0:
        codes.append(exit_codes.SERVICE)
        problem = " The built-in evaluation ended " + state + " with " + str(len(results)) + " test case results."
        masking.say(problem.strip())
    code = exit_codes.first_to_fix(codes)
    name = time.strftime("%Y-%m-%d_%H-%M-%S")
    line = "Exit code " + str(code) + ": " + exit_codes.MEANINGS[code] + "." + problem
    info = report.run_info(name, "built-in evaluation (" + state + ")", code, line)
    info = report.add_run_details(info, settings, round((time.monotonic() - started) / 60, 1), 0)
    history.add_run(folder / "runs", info, results)
    path = report.write_reports(folder / "runs" / name, info, results, {})
    masking.say("Report: " + str(path))
    return code


def ask(table, token, method, path, body):
    """One request to the agent's evaluation API. Gives back its JSON answer; a problem is a RuntimeError."""
    address = API + project.get_value(table["environment_id"]) + "/bots/" + project.get_value(table["bot_id"])
    address = address + "/api/makerevaluation/" + path + API_VERSION
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
    try:
        answer = requests.request(method, address, headers=headers, json=body, timeout=60)
    except requests.RequestException as error:
        raise RuntimeError("connection: could not reach the evaluation API") from error
    if answer.status_code >= 300:
        raise RuntimeError(problem_of_status(answer.status_code) + ": the evaluation API: " + answer.text[:300])
    if answer.text.strip() == "":
        return {}
    return answer.json()


def find_testset(table, token, name):
    """The id of the agent's test set with this name. A setup problem names the test sets there are."""
    names = []
    for testset in ask(table, token, "GET", "testsets", None).get("value", []):
        if testset.get("displayName") == name:
            return testset["id"]
        names.append(str(testset.get("displayName")))
    raise RuntimeError("setup: the agent has no test set '" + name + "' (its test sets: " + ", ".join(names) + ")")


def run_testset(table, token, testset_id, published):
    """Start a run of the test set, on the draft or the published agent, and give it back once it has finished."""
    body = {"runOnPublishedBot": published, "evaluationRunName": "csfoundryevals " + time.strftime("%Y-%m-%d %H:%M")}
    run_id = ask(table, token, "POST", "testsets/" + testset_id + "/run", body)["runId"]
    waits = 0
    while waits < MOST_WAITS:
        time.sleep(WAIT_S)
        found = ask(table, token, "GET", "testruns/" + run_id, None)
        if found.get("state") in FINISHED:
            return found
        waits = waits + 1
    raise RuntimeError("timeout: the built-in evaluation run had not finished after 30 minutes")


def questions_of(table, finished):
    """Each test case's question, by test case id, from its row in Dataverse (read only)."""
    questions = {}
    for case in finished.get("testCasesResults") or []:
        query = "botcomponents?$select=name,data&$filter=botcomponentid eq " + case["testCaseId"]
        for row in dataverse.rows_from(table, query):
            question = line_value(row["data"], "input")
            # The row's name is the question too, cut at 500 characters.
            if question == "":
                question = row["name"]
            questions[case["testCaseId"]] = question
    return questions


def line_value(data, key):
    """The value of a "key: value" line in a test case's data (its YAML), or "" if there is none."""
    for line in data.splitlines():
        line = line.strip()
        if line.startswith("- "):
            line = line[2:]
        if line.startswith(key + ": "):
            value = line.split(": ", 1)[1].strip()
            # YAML puts quotes around some values, like 'It''s 14 days.' (two quotes there stand for one).
            if value.startswith("'") and value.endswith("'"):
                value = value[1:-1].replace("''", "'")
            if value.startswith('"') and value.endswith('"'):
                value = value[1:-1]
            return value
    return ""


def results_of(finished, questions):
    """Each test case of a finished run as a test result, named by its question (or its number), with each
    method as a check. A method's Error stops its test as a service problem: it is not the agent's failure."""
    results = []
    number = 0
    for case in finished.get("testCasesResults") or []:
        number = number + 1
        question = questions.get(case["testCaseId"], "Q" + str(number))
        result = {"test": "builtin-eval::" + question[:80], "result": "passed", "code": exit_codes.PASSED}
        result["captured_on"] = "live"
        result["reason"] = ""
        result["seconds"] = 0
        result["severity"] = "major"
        result["known_defect"] = ""
        result["writes"] = ""
        result["flaky"] = False
        result["checks"] = []
        result["judged"] = []
        missing = []
        for metric in case.get("metricsResults") or []:
            if metric is None:
                metric = {}
            found = metric.get("result") or {}
            status = found.get("status") or "missing"
            check = {"check": "builtin " + str(metric.get("type") or "method"), "result": STATUSES.get(status, "n/a")}
            check["reason"] = reason_of(found)
            if status not in ["Pass", "Fail", "Error"]:
                gap = check["check"] + " gave no usable verdict (" + str(status) + ")"
                missing.append(gap)
                check["reason"] = gap + ". " + check["reason"]
            check["critical"] = True
            result["checks"].append(check)
            if status == "Error" and result["code"] != exit_codes.SERVICE:
                result["result"] = "stopped"
                result["code"] = exit_codes.SERVICE
                result["reason"] = check["reason"]
            elif status == "Fail" and result["code"] == exit_codes.PASSED:
                result["result"] = "failed"
                result["code"] = exit_codes.FAILED
                result["reason"] = check["reason"]
        if len(result["checks"]) == 0:
            missing.append("the built-in evaluation gave no method's result for it")
        # Keep a real failure or service error even if another method could not judge.
        if missing and result["code"] == exit_codes.PASSED:
            result["result"] = "stopped"
            result["code"] = exit_codes.SERVICE
            result["reason"] = ". ".join(missing)
        results.append(result)
    return results


def reason_of(found):
    """A method's reason: the built-in judge's words, its error, and what it found (like "score 75")."""
    words = []
    if found.get("aiResultReason"):
        words.append(found["aiResultReason"])
    if found.get("errorReason"):
        words.append("error " + found["errorReason"])
    data = found.get("data") or {}
    for key in data:
        words.append(key + " " + str(data[key]))
    if len(words) == 0:
        return "the built-in evaluation gave no reason"
    return "; ".join(words)


def from_options(folder, settings, words):
    """Do what csfoundryevals builtin-eval's options ask, once cli.py has read and checked the project: --export writes
    a test set's CSV, --testset runs one (live). Gives back the exit code."""
    options = {"--agent": "", "--export": "", "--testset": ""}
    flags = []
    number = 0
    while number < len(words):
        if words[number] in options and number + 1 < len(words):
            options[words[number]] = words[number + 1]
            number = number + 2  # the option and its value
        elif words[number] in ["--live", "--published"]:
            flags.append(words[number])
            number = number + 1
        else:
            masking.say("Unknown option " + words[number] + ".")
            return exit_codes.CONFIG
    agents = settings["agents"]
    if options["--agent"] not in agents:
        masking.say("Give --agent with one of the project's agents: " + ", ".join(agents) + ".")
        return exit_codes.CONFIG
    agent = project.agent_of(settings, options["--agent"], folder)
    if options["--export"] != "":
        with open(options["--export"], "w", encoding="utf-8", newline="") as file:
            file.write(testset_text(folder, agent["name"]))
        masking.say("Wrote " + options["--export"] + ". In Copilot Studio: the agent's Evaluation tab > upload it.")
        return exit_codes.PASSED
    if options["--testset"] == "" or "--live" not in flags or not run.live_allowed():
        masking.say(
            "Give --testset with the test set's name, and --live with CSFOUNDRYEVALS_LIVE=1: it runs the real agent."
        )
        return exit_codes.CONFIG
    if "builtin_eval" not in agent:
        table = "[agents." + agent["name"] + ".builtin_eval]"
        masking.say(project.settings_name() + " has no " + table + " table (docs/builtin-eval.md).")
        return exit_codes.CONFIG
    try:
        return run_builtin(folder, settings, agent, options["--testset"], "--published" in flags)
    except RuntimeError as error:
        masking.say(str(error))
        return exit_codes.code_of_error(error)
