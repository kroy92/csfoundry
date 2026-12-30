"""A stand-in for the Direct Line 3.0 service, so the Direct Line tests never call an agent.

It answers the requests directline.py makes, on a clock that moves only when csfoundryevals sleeps. Like the real
service it lists our own activities with the agent's, shows a reply once its time has come, keeps a watermark
and refuses an expired token. It also refuses polls less than a second apart. A test plans the agent's
replies, like {"Hi": [[1, "Hello!"]]}, and can make any request fail, like {"get activities 2": 429}.
"""

import json
from types import SimpleNamespace

import requests

from csfoundryevals import directline, masking

HOST = "https://directline.botframework.com"
REGION_HOST = "https://europe.directline.botframework.com"
ENVIRONMENT = "https://abc.12.environment.api.powerplatform.com"
TOKEN_ENDPOINT = ENVIRONMENT + "/powervirtualagents/botsbyschema/cr123_faq/directline/token"
TOKEN_ENDPOINT = TOKEN_ENDPOINT + "?api-version=2022-03-01-preview"
SECRET = "made-up-directline-secret"
CONVERSATION = "conversation-1"
AGENT = {"id": "agent-1", "name": "FAQ helper", "role": "bot"}
# Where the real service says an uploaded file is, in the conversation it lists.
PLACEHOLDER = "https://docs.botframework.com/static/devportal/client/images/bot-framework-default-placeholder.png"


def fake_service(monkeypatch, plan, failures):
    """Use a fake Direct Line service whose agent replies as plan says. Gives back what happened."""
    happened = {"now": 0, "sleeps": [], "calls": [], "requests": [], "polled_at": []}
    happened["activities"] = []  # the conversation, in the order the activities arrived
    happened["waiting"] = []  # the agent's planned replies whose time has not come: [due, activity]
    happened["tokens"] = {}  # each token given out, and when it expires
    happened["expires_in"] = 1800

    def monotonic():
        return happened["now"]

    def sleep(seconds):
        happened["sleeps"].append(seconds)
        happened["now"] = happened["now"] + seconds

    def get(url, headers, timeout):
        return answer(happened, plan, failures, ["get", url, headers, None])

    def post(url, headers, timeout, json=None, files=None):
        # requests names the body json, or files for an upload in parts, so this does too.
        if files is not None:
            return answer(happened, plan, failures, ["post", url, headers, files])
        return answer(happened, plan, failures, ["post", url, headers, json])

    clock = SimpleNamespace(monotonic=monotonic, sleep=sleep)
    monkeypatch.setattr(directline, "time", clock)
    fake_requests = SimpleNamespace(get=get, post=post, RequestException=requests.RequestException)
    monkeypatch.setattr(directline, "requests", fake_requests)
    monkeypatch.setattr(masking, "HIDDEN_VALUES", [])  # what a test hides is forgotten after it
    monkeypatch.setenv("FAQ_TOKEN_ENDPOINT", TOKEN_ENDPOINT)
    monkeypatch.setenv("FAQ_DIRECTLINE_SECRET", SECRET)
    return happened


def answer(happened, plan, failures, request):
    """Answer one request [method, url, headers, body], or fail the way failures asks."""
    method, url, headers, body = request
    label = method + " " + url.split("?")[0].split("/")[-1]  # like "get activities" or "post refresh"
    happened["calls"].append(label)
    happened["requests"].append(request)
    failure = failure_for(happened, failures, label)
    if failure == "no connection":
        raise requests.ConnectionError("made-up: the network is down")
    if failure == "from the start":
        url = url.split("?")[0]  # as if the watermark were lost, so everything comes again
    elif failure != "":
        failed = response(failure, {"error": {"code": "MadeUp"}})
        if failure == 429:
            failed.headers["Retry-After"] = "5"
        return failed
    token = headers.get("Authorization", "").replace("Bearer ", "")
    return service_answer(happened, plan, label, url, token, body)


def service_answer(happened, plan, label, url, token, body):
    """What the service answers when nothing goes wrong."""
    if label == "get token":
        return response(200, new_token(happened))
    if label == "get regionalchannelsettings":
        return response(200, {"channelUrlsById": {"directline": REGION_HOST + "/"}})
    if label == "post generate" and token == SECRET:
        return response(200, new_token(happened))
    if token not in happened["tokens"] or happened["now"] >= happened["tokens"][token]:
        return response(403, {"error": {"code": "TokenExpired"}})
    if label == "post refresh":
        return response(200, new_token(happened))
    if label == "post conversations":
        return response(201, {"conversationId": CONVERSATION})
    if label == "post activities":
        return response(200, {"id": receive(happened, plan, body)})
    if label == "post upload":
        return response(200, {"id": receive(happened, plan, uploaded_message(body))})
    return response(200, activities_after(happened, url))


def uploaded_message(parts):
    """The message an upload makes, as the real service lists it: the activity part, with each file part as an
    attachment whose address is a placeholder picture (Direct Line never gives a file back)."""
    message = {}
    attachments = []
    for field, part in parts:
        name, content, content_type = part
        if field == "activity":
            message = json.loads(content)
        else:
            attachments.append({"contentType": content_type, "name": name, "contentUrl": PLACEHOLDER})
    message["attachments"] = attachments
    return message


def new_token(happened):
    """A new token that works for expires_in seconds."""
    token = "made-up-token-" + str(len(happened["tokens"]) + 1)
    happened["tokens"][token] = happened["now"] + happened["expires_in"]
    return {"conversationId": CONVERSATION, "token": token, "expires_in": happened["expires_in"]}


def receive(happened, plan, body):
    """Take an activity from the test user and plan the agent's replies to it. Gives back its id."""
    # Like the real service (seen live with a token endpoint's token), the conversation shows it from the user
    # the token was made for, not from the id csfoundryevals sent.
    activity = dict(body)
    activity["from"] = {"id": "user-of-the-token"}
    sent_id = add_to_conversation(happened, activity)
    key = body.get("text", body.get("name", ""))
    for seconds, said in plan.get(key, []):
        if isinstance(said, str):
            said = {"type": "message", "text": said}
        reply = {"from": AGENT, "replyToId": sent_id}
        for name in said:
            reply[name] = said[name]
        happened["waiting"].append([happened["now"] + seconds, reply])
    return sent_id


def add_to_conversation(happened, activity):
    """Add an activity to the conversation with the next id. Gives back the id."""
    activity["id"] = CONVERSATION + "|" + str(len(happened["activities"]) + 1)
    activity["conversation"] = {"id": CONVERSATION}
    happened["activities"].append(activity)
    return activity["id"]


def activities_after(happened, url):
    """A poll's answer: the activities after its watermark, and a new watermark if there are any."""
    if len(happened["polled_at"]) > 0 and happened["now"] - happened["polled_at"][-1] < 1:
        raise AssertionError("Direct Line was polled less than a second after the last poll")
    happened["polled_at"].append(happened["now"])
    # The replies whose time has come join the conversation.
    still_waiting = []
    for due, reply in happened["waiting"]:
        if due <= happened["now"]:
            add_to_conversation(happened, reply)
        else:
            still_waiting.append([due, reply])
    happened["waiting"] = still_waiting

    watermark = 0
    if "?watermark=" in url:
        watermark = int(url.split("?watermark=")[1])
    found = []
    for activity in happened["activities"][watermark:]:
        found.append(dict(activity))  # a copy, like an answer read from JSON
    if len(found) == 0:
        return {"activities": []}  # the real service may leave the watermark out too
    return {"activities": found, "watermark": str(len(happened["activities"]))}


def failure_for(happened, failures, label):
    """What failures asks for this call, like failures["get activities 2"] on the second poll, or ""."""
    count = 0
    for call in happened["calls"]:
        if call == label:
            count = count + 1
    return failures.get(label + " " + str(count), "")


def response(status, body):
    """A made-up HTTP response with the parts directline.py reads."""

    def read_json():
        return body

    return SimpleNamespace(status_code=status, headers={}, text=json.dumps(body), json=read_json)
