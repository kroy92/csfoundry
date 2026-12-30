"""The Agents SDK channel: chat with a published or prebuilt Copilot Studio agent through Microsoft's
CopilotClient (microsoft-agents-copilotstudio-client 1.9).

Like the Direct Line channel it has start and send, and gives back the agent's activities as plain dictionaries
in the shape the agent sends them, each with received_ms: the milliseconds from sending to receiving it. The rules
come from the client's own code:
- Every chat gets its own settings, because the client writes the address it discovers into them.
- Only opening a chat is tried again after a passing problem (too many requests, a server error, no answer in
  time, no connection). Anything sent later may have reached the agent, and sending it twice would change the
  test, for example answer a quiz question twice.
- A turn that runs longer than its timeout stops with an error. Problems are RuntimeErrors whose text starts with
  their kind, like "sign-in: ...", so they are reported as errors, not as the agent's failures.
The client can't listen without sending, so wait_for_text needs the Direct Line channel.
"""

import asyncio
import time

import aiohttp
from microsoft_agents.activity import Activity, ConversationAccount
from microsoft_agents.copilotstudio.client import (
    AgentType,
    ConnectionSettings,
    CopilotClient,
    PowerPlatformCloud,
    StartRequest,
)

from csfoundryevals import project
from csfoundryevals.exit_codes import problem_of_status

# How long to wait before the second and the third try at opening a chat.
OPEN_PAUSES_S = [5, 15]
# Problems that may pass if we try again a little later.
PASSING = ["throttled", "service", "timeout", "connection"]


def connection_settings(agent):
    """Fresh ConnectionSettings for one chat, from the agent's settings (env: values filled in)."""
    url = project.get_value(agent.get("connection_url", ""))
    environment_id = ""
    schema_name = ""
    # The connection string (the agent's address from Copilot Studio) already names the environment and agent.
    if url == "":
        environment_id = project.get_value(agent["environment_id"])
        schema_name = project.get_value(agent["schema_name"])
        url = None
    return ConnectionSettings(
        environment_id=environment_id,
        agent_identifier=schema_name,
        cloud=PowerPlatformCloud(agent.get("cloud", "Prod")),
        copilot_agent_type=AgentType(agent.get("agent_type", "published")),
        custom_power_platform_cloud=agent.get("custom_cloud"),
        direct_connect_url=url,
    )


def token_scope(agent):
    """The scope of the sign-in token the agent wants, like https://api.powerplatform.com/.default."""
    return CopilotClient.scope_from_settings(connection_settings(agent))


def start(agent, token, locale, variables=None):
    """Open a chat, in a locale ("" for the agent's own), with the global variables to set as it opens. Gives back
    the chat and the greeting's replies."""
    timeout_s = agent.get("turn_timeout_s", 120)
    request = StartRequest(emit_start_conversation_event=True)
    if locale != "":
        request = StartRequest(emit_start_conversation_event=True, locale=locale)
    tries = 0
    while True:
        tries = tries + 1
        client = CopilotClient(connection_settings(agent), token)
        try:
            greeting = read_turn(client.start_conversation_with_request(request), timeout_s)
            break
        except (aiohttp.ClientError, TimeoutError) as error:
            problem = problem_of(error)
            if problem.split(":")[0] not in PASSING or tries > len(OPEN_PAUSES_S):
                raise RuntimeError(problem + " (opening the chat, try " + str(tries) + ")") from error
            time.sleep(OPEN_PAUSES_S[tries - 1])
    chat = {"client": client, "conversation_id": conversation_id_of(greeting, client), "timeout_s": timeout_s}
    if variables is not None and len(variables) > 0:
        # The start request can't carry them, so they follow at once in the event Copilot Studio sets global
        # variables from (pvaSetContext); anything the agent says back is part of the greeting.
        for reply in send(chat, {"type": "event", "name": "pvaSetContext", "value": variables}):
            greeting.append(reply)
    return chat, greeting


def send(chat, activity, timeout_s=None):
    """Send one activity, like {"type": "message", "text": "Yes"}, and get the replies. Never sent twice."""
    if timeout_s is None:
        timeout_s = chat["timeout_s"]
    sent = Activity.model_validate(activity)
    sent.conversation = ConversationAccount(id=chat["conversation_id"])
    try:
        return read_turn(chat["client"].send_activity(sent), timeout_s)
    except (aiohttp.ClientError, TimeoutError) as error:
        raise RuntimeError(problem_of(error)) from error


def read_turn(stream, timeout_s):
    """Read one turn's replies as dictionaries with received_ms. A TimeoutError after timeout_s."""
    replies = []
    started = time.monotonic()
    # The client is asynchronous: a turn's replies come as a stream that only asyncio can read. asyncio.run
    # reads the whole stream here, so the rest of csfoundryevals stays ordinary code that waits for each turn.
    asyncio.run(asyncio.wait_for(read_all(stream, replies, started), timeout_s))
    return replies


async def read_all(stream, replies, started):
    """Keep every activity of the stream as a dictionary, with the milliseconds since the turn started."""
    async for activity in stream:
        reply = as_dictionary(activity)
        reply["received_ms"] = round((time.monotonic() - started) * 1000)
        replies.append(reply)


def as_dictionary(activity):
    """An SDK Activity as a plain dictionary with the names the agent uses, like replyToId."""
    return activity.model_dump(mode="json", by_alias=True, exclude_none=True)


def conversation_id_of(greeting, client):
    """The chat's conversation id: from the greeting, or else the one the client kept from the reply."""
    for reply in greeting:
        if reply.get("conversation", {}).get("id"):
            return reply["conversation"]["id"]
    # An agent without a greeting sends no activity, but the client keeps the id the service sent it. The client
    # has no public way to read it, so this reads its private field: a workaround (the SDK may change).
    if client._current_conversation_id != "":
        return client._current_conversation_id
    raise RuntimeError("service: the reply to opening the chat had no conversation id")


def problem_of(error):
    """What went wrong, as a problem's text that starts with its kind, from an error the client raised."""
    if isinstance(error, TimeoutError):
        return "timeout: the agent did not finish its reply in time"
    status = 0
    if isinstance(error, aiohttp.ClientResponseError):
        status = error.status
    elif str(error).split(" ")[-1].isdigit():
        # The client puts the HTTP status only at the end of its message, like "Error sending request: 503".
        status = int(str(error).split(" ")[-1])
    if status > 0:
        return problem_of_status(status)
    return "connection: could not reach the service: " + str(error)
