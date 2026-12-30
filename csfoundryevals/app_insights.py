"""Generative answers' outcomes, from the agent's Application Insights (optional, [app_insights] in
csfoundryevals.toml): the Result that Copilot Studio logged for each GenerativeAnswers event of a chat, like "Filtered
by content moderation". It shows what the chat itself can't: an answer the content filter stopped, or a search
that found nothing. This is the Copilot Studio Kit's Generative answers outcome with Application Insights.

    cf.expect_answer_outcome(chat, "Filtered")

Telemetry comes a few minutes late, so the check reads again every 30 seconds, for up to wait_s seconds. A live
run keeps the events it read with the test, and its recording saves them (masked); a replay checks them again.
"""

import time

import requests

from csfoundryevals import checks, project, run, sign_in_app
from csfoundryevals.chat import RECORD_AGAIN
from csfoundryevals.exit_codes import kind_of, problem_of_status

API = "https://api.applicationinsights.io/v1/apps/"
SCOPE = "https://api.applicationinsights.io/.default"
WAIT_STEP_S = 30


def expect_answer_outcome(chat, result_has, wait_s=300, critical=True):
    """The latest GenerativeAnswers event of this chat in Application Insights has a Result with the words
    result_has (any letter case), like "Filtered" for an answer the content filter stopped."""
    record = run.current()
    if run.is_live():
        found = read_events(chat, wait_s)
        record["app_insights"].append(found)
    else:
        found = recorded_events(record)
    expected = "Expected a GenerativeAnswers event whose Result has '" + result_has + "'."
    events = found["events"]
    if len(events) == 0:
        reason = expected + " Found none for this chat after " + str(found["waited_s"]) + " s."
        checks.grade("expect_answer_outcome", False, reason, critical)
        return
    result = events[-1]["result"]
    reason = expected + " Found '" + result + "'."
    checks.grade("expect_answer_outcome", result_has.lower() in result.lower(), reason, critical)


def read_events(chat, wait_s):
    """The chat's GenerativeAnswers events, oldest first; read again every 30 seconds until one has come or
    wait_s seconds have gone by. Gives back {"events": [...], "waited_s": ...}."""
    query = 'customEvents | where name == "GenerativeAnswers"'
    query = query + ' and tostring(customDimensions.conversationId) == "' + conversation_id(chat) + '"'
    query = query + " | project timestamp, result = tostring(customDimensions.Result)"
    query = query + ", message = tostring(customDimensions.Message) | order by timestamp asc"
    events = ask(query)
    waited = 0
    while len(events) == 0 and waited < wait_s:
        time.sleep(WAIT_STEP_S)
        waited = waited + WAIT_STEP_S
        events = ask(query)
    return {"events": events, "waited_s": waited}


def conversation_id(chat):
    """The chat's conversation id, from the agent's replies."""
    for turn in chat["turns"]:
        for activity in turn["replies"]:
            if activity.get("conversation", {}).get("id"):
                return activity["conversation"]["id"]
    raise RuntimeError(
        "setup: expect_answer_outcome needs the chat's conversation id, and the agent's replies have none"
    )


def ask(query):
    """Run a query on the project's Application Insights. Gives back its rows, each as {column: value}."""
    table = run.RUN["settings"].get("app_insights")
    if table is None:
        raise RuntimeError("setup: expect_answer_outcome needs an [app_insights] table in " + project.settings_name())
    address = API + project.get_value(table["app_id"]) + "/query"
    headers = {"Authorization": "Bearer " + sign_in_app.service_token(table, SCOPE)}
    try:
        response = requests.post(address, headers=headers, json={"query": query}, timeout=60)
    except requests.RequestException as error:
        raise RuntimeError("connection: could not reach Application Insights") from error
    if response.status_code != 200:
        kind = kind_of(problem_of_status(response.status_code))
        message = kind + ": Application Insights answered " + str(response.status_code)
        raise RuntimeError(message + ": " + response.text[:300])
    found = response.json()["tables"][0]
    names = []
    for column in found["columns"]:
        names.append(column["name"])
    rows = []
    for values in found["rows"]:
        row = {}
        for number in range(len(names)):
            row[names[number]] = values[number]
        rows.append(row)
    return rows


def recorded_events(record):
    """In a replay: the events the recording kept for this check."""
    number = len(record["app_insights"])
    recording = record["recording"]
    if recording is None or number >= len(recording.get("app_insights", [])):
        raise RuntimeError(
            "setup: Application Insights read " + str(number + 1) + " is not in the recording" + RECORD_AGAIN
        )
    found = recording["app_insights"][number]
    record["app_insights"].append(found)
    return found
