"""Generative answers' outcomes, from the agent's Application Insights (optional, [app_insights] in
csfoundryevals.toml): the Result that Copilot Studio logged for each GenerativeAnswers event of a chat, like "Filtered
by content moderation". It shows what the chat itself can't: an answer the content filter stopped, or a search
that found nothing. This is the Copilot Studio Kit's Generative answers outcome with Application Insights.

    cf.expect_answer_outcome(chat, "Filtered")

Telemetry can come late. A zero wait reads once. A conversation event has no verified link to a question,
so new reads explain why the check cannot grade it. Older recordings can still show an unverified result.
"""

import time
from datetime import datetime

import requests
from urllib3.exceptions import ReadTimeoutError

from csfoundryevals import checks, masking, project, run, sign_in_app
from csfoundryevals.chat import RECORD_AGAIN
from csfoundryevals.exit_codes import SERVICE, code_of, first_line, kind_of, problem_of_status

API = "https://api.applicationinsights.io/v1/apps/"
SCOPE = "https://api.applicationinsights.io/.default"
WAIT_STEP_S = 30
NO_LINK = "The clocks may differ. There is no verified link to this question."


def expect_answer_outcome(chat, result_has, wait_s=300, critical=True):
    """Check the Result of a GenerativeAnswers event that belongs to this exchange."""
    record = run.current()
    if run.is_live():
        found = read_events(chat, wait_s, critical)
        record["app_insights"].append(found)
    else:
        found = recorded_events(record)
    expected = "Expected a GenerativeAnswers event whose Result has '" + result_has + "'."
    if "turn" not in found:
        expected = expected + " Legacy recording, read in order without checking the turn."
    elif found["chat"] != chat["number"] or found["turn"] != len(chat["turns"]) - 1:
        raise RuntimeError("setup: expect_answer_outcome was recorded for a different chat or turn" + RECORD_AGAIN)
    elif found["unavailable"]:
        reason = expected + " " + found["unavailable"]
        checks.not_applicable("expect_answer_outcome", reason, critical)
        if critical:
            kind = found.get("problem", "service")
            raise RuntimeError(kind + ": expect_answer_outcome: " + masking.mask_text(reason))
        return
    elif not found.get("verified"):
        expected = expected + " Legacy recording, turn attribution unverified."
    events = found["events"]
    if len(events) == 0:
        reason = expected + " Found none for this chat after " + str(found["waited_s"]) + " s."
        checks.grade("expect_answer_outcome", False, reason, critical)
        return
    result = events[-1]["result"]
    reason = expected + " Found '" + result + "'."
    checks.grade("expect_answer_outcome", result_has.lower() in result.lower(), reason, critical)


def read_events(chat, wait_s, critical):
    """Keep only evidence for this exchange, or why it was unavailable."""
    deadline = time.monotonic() + wait_s if wait_s > 0 else None
    found = {"chat": chat["number"], "turn": len(chat["turns"]) - 1, "events": [], "waited_s": 0}
    # Direct Line's replyToId links a reply to a send. The event has no verified matching field.
    if chat.get("questions", 0) != 1:
        found["problem"] = "setup"
        found["unavailable"] = "Use one question per chat."
        return found
    found["question_turn"] = chat["question_turn"]
    if chat.get("competing_activity"):
        found["unavailable"] = "A card or event could have caused another reply."
        return found
    conversation = conversation_id(chat)
    if not conversation:
        found["unavailable"] = "The agent's replies have no conversation id to look up."
        return found
    masking.hide(conversation, "<conversation>")
    query = 'customEvents | where name == "GenerativeAnswers"'
    query = query + ' and tostring(customDimensions.conversationId) == "' + conversation + '"'
    query = query + " | project timestamp, result = tostring(customDimensions.Result)"
    try:
        found["unavailable"] = wait_for_event(found, query, chat["sent_at"], deadline)
    except RuntimeError as error:
        # An optional check shows n/a when the service can't be read (code 4 problems, like a connection that
        # timed out because the wait was short). A sign-in or setup problem still stops it.
        if critical or code_of(str(error)) != SERVICE:
            raise
        found["problem"] = kind_of(str(error))
        found["unavailable"] = masking.mask_text(first_line(error))
    return found


def wait_for_event(found, query, sent_at, deadline):
    """Read again if all timestamps look early or there are no events yet."""
    final_read = deadline is None
    expired = "The wait ended before the first query could be sent."
    while True:
        events, problem = ask(query, deadline, expired)
        if problem:
            return problem
        left = 0
        if deadline is not None:
            left = deadline - time.monotonic()
            if left < 0:
                return "Application Insights answered after the wait ended."
        current = since_send(events, sent_at)
        if current is None:
            return "An event has no readable timestamp with a time zone."
        if current:
            return attribution_problem(current)
        reason = missing_event_reason(events)
        if final_read or left == 0:
            return reason
        expired = reason + " The wait ended before the retry could be sent."
        final_read = left <= WAIT_STEP_S
        pause = left / 2 if final_read else WAIT_STEP_S
        time.sleep(pause)
        found["waited_s"] = found["waited_s"] + pause
        if time.monotonic() >= deadline:
            return expired


def missing_event_reason(events):
    """Distinguish an empty read from timestamps that look early."""
    if events:
        return "All event timestamps fall before the local send time. " + NO_LINK
    return "Application Insights returned no events for this chat."


def since_send(events, sent_at):
    """Use timestamps to decide when to stop polling, never to assign a reply."""
    current = []
    for event in events:
        try:
            stamp = datetime.fromisoformat(event.get("timestamp") or "")
        except (TypeError, ValueError):
            return None
        if stamp.tzinfo is None:
            return None
        if stamp.timestamp() >= sent_at:
            current.append(event)
    return current


def attribution_problem(current):
    """Explain why even a single conversation event cannot prove which reply it describes."""
    if len(current) > 1:
        return "Several events could match. Application Insights cannot tell which one belongs to the reply."
    result = current[0].get("result")
    if not isinstance(result, str) or not result.strip():
        return "The event has no Result."
    return "More events may arrive. " + NO_LINK


def conversation_id(chat):
    """The chat's conversation id, from the agent's replies."""
    for turn in chat["turns"]:
        for activity in turn["replies"]:
            conversation = activity.get("conversation")
            if isinstance(conversation, dict):
                value = conversation.get("id")
                if isinstance(value, str) and value.strip():
                    return value
    return ""


def ask(query, deadline, expired):
    """Give back the events or the reason they could not be read."""
    table = run.RUN["settings"].get("app_insights")
    if table is None:
        raise RuntimeError("setup: expect_answer_outcome needs an [app_insights] table in " + project.settings_name())
    address = API + project.get_value(table["app_id"]) + "/query"
    if deadline is not None and time.monotonic() >= deadline:
        return None, expired
    headers = {"Authorization": "Bearer " + sign_in_app.service_token(table, SCOPE)}
    timeout = 60
    if deadline is not None:
        timeout = min(timeout, deadline - time.monotonic())
        if timeout <= 0:
            return None, expired
    return send_query(address, headers, query, timeout)


def send_query(address, headers, query, timeout):
    """Keep connection failures separate from timeouts reading a reply."""
    try:
        response = requests.post(address, headers=headers, json={"query": query}, timeout=timeout)
        return read_answer(response)
    except requests.ConnectTimeout as error:
        raise RuntimeError("connection: timed out connecting to Application Insights") from error
    except requests.Timeout:
        return None, "Application Insights timed out."
    except requests.RequestException as error:
        # Requests wraps a timeout while reading the body in a ConnectionError.
        if isinstance(error, requests.ConnectionError) and error.args:
            if isinstance(error.args[0], (ReadTimeoutError, requests.ReadTimeout)):
                return None, "Application Insights timed out."
        raise RuntimeError("connection: could not reach Application Insights") from error


def read_answer(response):
    """Keep HTTP errors separate from an unreadable success response."""
    if response.status_code != 200:
        kind = kind_of(problem_of_status(response.status_code))
        message = kind + ": Application Insights answered " + str(response.status_code)
        raise RuntimeError(message + ": " + masking.mask_text(response.text)[:300])
    try:
        answer = response.json()
    except ValueError:
        return None, "Application Insights returned unreadable JSON instead of a table."
    rows = rows_of(answer)
    if rows is None:
        return None, "Application Insights gave back no complete table."
    return rows, ""


def column_names(columns):
    """Each column needs a distinct name and both fields we asked for must be present."""
    if not isinstance(columns, list):
        return None
    names = []
    for column in columns:
        if not isinstance(column, dict):
            return None
        name = column.get("name")
        if not isinstance(name, str) or not name or name in names:
            return None
        names.append(name)
    if "timestamp" not in names or "result" not in names:
        return None
    return names


def rows_of(answer):
    """Read the first table or give back None if any part is missing."""
    if not isinstance(answer, dict):
        return None
    tables = answer.get("tables")
    if not isinstance(tables, list) or not tables or not isinstance(tables[0], dict):
        return None
    names = column_names(tables[0].get("columns"))
    data = tables[0].get("rows")
    if names is None or not isinstance(data, list):
        return None
    rows = []
    for values in data:
        if not isinstance(values, list) or len(values) != len(names):
            return None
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
