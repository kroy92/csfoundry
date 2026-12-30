"""A stand-in for the Agents SDK's CopilotClient, so no test calls an agent. (The fake Direct Line service is in
directline_fakes.py.)

The fake client behaves like the real one where it matters: replies come as an asynchronous stream, and a chat
writes the address it "discovers" into the settings it was given. A test can make any call fail, like the third
message sent.
"""

import asyncio
from types import SimpleNamespace

from microsoft_agents.activity import Activity

from csfoundryevals import agents_sdk

AGENT = {"transport": "agents_sdk", "cloud": "Prod", "agent_type": "published", "turn_timeout_s": 30}
AGENT["auth"] = "user_device_code"
AGENT["environment_id"] = "env:SDK_TEST_ENVIRONMENT"
AGENT["schema_name"] = "env:SDK_TEST_SCHEMA"
DISCOVERED = "https://discovered.example/copilotstudio/conversations"
HELLO = {"type": "message", "text": "Hello, I'm the HR helper.", "conversation": {"id": "conversation-1"}}


def fake_agent(monkeypatch, failures, greeting):
    """Use a fake client. failures maps calls to errors, like {"send 3": error}. Gives back what happened."""
    happened = {"clients": [], "calls": [], "requests": [], "sent": []}

    def make_client(settings, token):
        # address_at_start is the address a chat began with: a shared settings object would carry one over.
        fake = SimpleNamespace(settings=settings, address_at_start=settings.direct_connect_url, token=token)
        fake._current_conversation_id = ""

        # The real client's replies come as an asynchronous stream, so these two are async generators too.
        async def start_conversation_with_request(request):
            happened["calls"].append("start")
            happened["requests"].append(request)
            fail_if_asked(happened, failures, "start")
            # Like the real client: the address it discovers is written into the settings it was given.
            if settings.direct_connect_url is None:
                settings.direct_connect_url = DISCOVERED
            fake._current_conversation_id = "conversation-1"
            for reply in greeting:
                yield Activity.model_validate(reply)

        async def send_activity(activity):
            happened["calls"].append("send")
            happened["sent"].append(activity.model_dump(mode="json", by_alias=True, exclude_none=True))
            fail_if_asked(happened, failures, "send")
            if activity.text == "slow":
                await asyncio.sleep(5)
            reply = {"type": "message", "text": "You said " + str(activity.text)}
            reply["conversation"] = {"id": "conversation-1"}
            yield Activity.model_validate(reply)

        fake.start_conversation_with_request = start_conversation_with_request
        fake.send_activity = send_activity
        happened["clients"].append(fake)
        return fake

    monkeypatch.setenv("SDK_TEST_ENVIRONMENT", "environment-1")
    monkeypatch.setenv("SDK_TEST_SCHEMA", "cr123_helper")
    monkeypatch.setattr(agents_sdk, "CopilotClient", make_client)
    monkeypatch.setattr(agents_sdk, "OPEN_PAUSES_S", [0, 0])  # no real waiting between tries
    return happened


def fail_if_asked(happened, failures, kind):
    """Raise the error failures holds for this call, like failures["send 3"] on the third send."""
    count = 0
    for call in happened["calls"]:
        if call == kind:
            count = count + 1
    label = kind + " " + str(count)
    if label in failures:
        raise failures[label]
