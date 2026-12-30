"""The Agents SDK channel, against a fake CopilotClient (agent_fakes.py): its settings and its problem kinds. No
agent is called."""

import aiohttp
import pytest
from agent_fakes import AGENT, DISCOVERED, HELLO, fake_agent
from microsoft_agents.activity import Activity
from microsoft_agents.copilotstudio.client import AgentType, PowerPlatformCloud

from csfoundryevals import agents_sdk
from csfoundryevals.trace import build_trace

SERVICE_FAILED = aiohttp.ClientError("Error sending request: 503")
TOO_MANY = aiohttp.ClientError("Error sending request: 429")
REFUSED = aiohttp.ClientError("Error sending request: 401")

# A made-up chat with the parts a trace reads: quick replies, a tool event, a citation and a card.
CITATION = {"type": "https://schema.org/Message", "@type": "Message", "@context": "https://schema.org"}
CITATION["citation"] = [
    {"@type": "Claim", "position": 1, "appearance": {"name": "Leave policy", "url": "https://example.com/leave"}}
]
CARD = {"type": "AdaptiveCard", "version": "1.5", "body": [{"type": "TextBlock", "text": "Which month?"}]}
CARD["actions"] = [{"type": "Action.Submit", "title": "Send", "data": {"month": "May"}}]
TURNS = [
    {
        "note": "greeting",
        "replies": [
            {
                "type": "message",
                "text": "Hello! Pick a topic.",
                "suggestedActions": {"actions": [{"type": "imBack", "title": "Leave", "value": "Leave"}]},
            }
        ],
    },
    {
        "note": "Leave",
        "replies": [
            {"type": "event", "name": "DynamicPlanStepTriggered", "value": {"taskDialogId": "search", "stepId": "1"}},
            {"type": "typing"},
            {"type": "message", "text": "Staff get 20 days [1].", "entities": [CITATION]},
            {
                "type": "message",
                "attachments": [{"contentType": "application/vnd.microsoft.card.adaptive", "content": CARD}],
            },
        ],
    },
]


def test_two_chats_never_share_settings_or_an_address(monkeypatch):
    happened = fake_agent(monkeypatch, {}, [HELLO])
    agents_sdk.start(AGENT, "token-1", "")
    agents_sdk.start(AGENT, "token-1", "")

    first, second = happened["clients"]
    assert first.settings is not second.settings
    # The client wrote the address it found into the first chat's settings, and none was carried over.
    assert first.settings.direct_connect_url == DISCOVERED
    assert second.address_at_start is None


def test_replies_are_dictionaries_with_received_ms(monkeypatch):
    happened = fake_agent(monkeypatch, {}, [HELLO])
    chat, greeting = agents_sdk.start(AGENT, "token-1", "")
    replies = agents_sdk.send(chat, {"type": "message", "text": "How many leave days?"})

    assert greeting[0]["text"] == "Hello, I'm the HR helper."
    assert replies[0]["text"] == "You said How many leave days?"
    assert replies[0]["received_ms"] >= 0
    assert happened["sent"][0]["conversation"] == {"id": "conversation-1"}  # the chat's own conversation
    card = {"type": "message", "value": {"actionSubmitId": "Continue", "categoryName": "Leadership"}}
    agents_sdk.send(chat, card)
    assert happened["sent"][1]["value"] == card["value"]


def test_an_error_on_turn_3_is_not_sent_again(monkeypatch):
    happened = fake_agent(monkeypatch, {"send 3": SERVICE_FAILED}, [HELLO])
    chat, greeting = agents_sdk.start(AGENT, "token-1", "")
    agents_sdk.send(chat, {"type": "message", "text": "one"})
    agents_sdk.send(chat, {"type": "message", "text": "two"})
    with pytest.raises(RuntimeError) as caught:
        agents_sdk.send(chat, {"type": "message", "text": "three"})

    assert str(caught.value) == "service: the service failed (503)"
    assert happened["calls"] == ["start", "send", "send", "send"]  # turn 3 was sent once, never again


def test_only_opening_a_chat_is_tried_again(monkeypatch):
    happened = fake_agent(monkeypatch, {"start 1": SERVICE_FAILED, "start 2": TOO_MANY}, [HELLO])
    chat, greeting = agents_sdk.start(AGENT, "token-1", "")
    assert happened["calls"] == ["start", "start", "start"]
    assert chat["conversation_id"] == "conversation-1"

    # A refused sign-in won't pass by waiting, so it is not tried again.
    happened = fake_agent(monkeypatch, {"start 1": REFUSED}, [HELLO])
    with pytest.raises(RuntimeError, match=r"^sign-in: the agent refused the sign-in \(401\)"):
        agents_sdk.start(AGENT, "token-1", "")
    assert happened["calls"] == ["start"]

    # Three passing problems in a row: csfoundryevals gives up after the third try.
    failures = {"start 1": TOO_MANY, "start 2": TOO_MANY, "start 3": TOO_MANY}
    fake_agent(monkeypatch, failures, [HELLO])
    with pytest.raises(RuntimeError, match=r"\(opening the chat, try 3\)$"):
        agents_sdk.start(AGENT, "token-1", "")


def test_a_turn_that_runs_too_long_stops(monkeypatch):
    fake_agent(monkeypatch, {}, [HELLO])
    chat, greeting = agents_sdk.start(AGENT, "token-1", "")
    with pytest.raises(RuntimeError, match="^timeout: the agent did not finish its reply in time$"):
        agents_sdk.send(chat, {"type": "message", "text": "slow"}, 0.05)


def test_the_locale_goes_with_opening_the_chat(monkeypatch):
    happened = fake_agent(monkeypatch, {}, [HELLO])
    agents_sdk.start(AGENT, "token-1", "fr-FR")
    agents_sdk.start(AGENT, "token-1", "")
    # What the client sends (it leaves out what was not set, so the greeting switch must be set every time).
    sent = []
    for request in happened["requests"]:
        sent.append(request.model_dump(mode="json", by_alias=True, exclude_unset=True))
    assert sent[0] == {"locale": "fr-FR", "emitStartConversationEvent": True}
    assert sent[1] == {"emitStartConversationEvent": True}


def test_without_a_greeting_the_conversation_id_comes_from_the_client(monkeypatch):
    fake_agent(monkeypatch, {}, [])
    chat, greeting = agents_sdk.start(AGENT, "token-1", "")
    assert greeting == []
    assert chat["conversation_id"] == "conversation-1"


def test_the_sdks_activities_make_the_same_trace_as_plain_dictionaries():
    # Turned into SDK Activities and back, as the channel does, the activities must give the very same trace,
    # so live chats and recordings are read the same way.
    turns = []
    for turn in TURNS:
        replies = []
        for reply in turn["replies"]:
            replies.append(agents_sdk.as_dictionary(Activity.model_validate(reply)))
        turns.append({"note": turn["note"], "replies": replies})
    assert build_trace(turns) == build_trace(TURNS)
    assert build_trace(turns)["citations"][0]["name"] == "Leave policy"


def test_settings_follow_the_agents_settings(monkeypatch):
    monkeypatch.setenv("SDK_TEST_ENVIRONMENT", "environment-1")
    monkeypatch.setenv("SDK_TEST_SCHEMA", "cr123_helper")
    made = agents_sdk.connection_settings(AGENT)
    assert made.environment_id == "environment-1" and made.agent_identifier == "cr123_helper"
    assert made.cloud == PowerPlatformCloud.PROD and made.copilot_agent_type == AgentType.PUBLISHED
    assert made.direct_connect_url is None
    assert agents_sdk.token_scope(AGENT) == "https://api.powerplatform.com/.default"

    prebuilt = {"cloud": "Gov", "agent_type": "prebuilt", "environment_id": "e", "schema_name": "s"}
    made = agents_sdk.connection_settings(prebuilt)
    assert made.cloud == PowerPlatformCloud.GOV and made.copilot_agent_type == AgentType.PREBUILT
    assert agents_sdk.token_scope(prebuilt) == "https://api.gov.powerplatform.microsoft.us/.default"


def test_a_connection_string_names_the_agent_on_its_own(monkeypatch):
    url = "https://environment-1.environment.api.powerplatform.com/copilotstudio/dataverse-backed"
    url = url + "/authenticated/bots/cr123_helper/conversations?api-version=2022-03-01-preview"
    monkeypatch.setenv("SDK_TEST_CONNECTION", url)
    made = agents_sdk.connection_settings({"connection_url": "env:SDK_TEST_CONNECTION"})
    assert made.direct_connect_url == url
    assert made.environment_id == "" and made.agent_identifier == ""


def test_problems_have_kinds():
    def kind_of(error):
        return agents_sdk.problem_of(error).split(":")[0]

    assert kind_of(aiohttp.ClientError("Error sending request: 401")) == "sign-in"
    assert kind_of(aiohttp.ClientError("Error sending request: 403")) == "sign-in"
    assert kind_of(aiohttp.ClientError("Error sending request: 404")) == "not found"
    assert kind_of(aiohttp.ClientError("Error sending request: 405")) == "not found"
    assert kind_of(aiohttp.ClientError("Error sending request: 429")) == "throttled"
    assert kind_of(aiohttp.ClientError("Error sending request: 502")) == "service"
    assert kind_of(aiohttp.ClientError("Error sending request: 400")) == "refused"
    assert kind_of(aiohttp.ClientConnectionError("Cannot connect to host")) == "connection"
    assert kind_of(TimeoutError()) == "timeout"
    # Finding the agent's address gives an error that carries its status itself.
    assert kind_of(aiohttp.ClientResponseError(None, (), status=403)) == "sign-in"


def test_attached_files_go_inside_the_message(monkeypatch):
    # The Agents SDK has no upload address: Copilot Studio reads files sent inside the message, as data: addresses
    # (tried live on a standard agent and on a Microsoft Copilot harness agent).
    happened = fake_agent(monkeypatch, {}, [HELLO])
    chat, greeting = agents_sdk.start(AGENT, "token-1", "")
    attachment = {"contentType": "text/plain", "name": "file-a.txt", "contentUrl": "data:text/plain;base64,QQ=="}
    agents_sdk.send(chat, {"type": "message", "text": "check my file", "attachments": [attachment]})

    assert happened["sent"][0]["attachments"] == [attachment]
