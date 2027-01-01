"""A chat with an agent, for tests: start one, send messages and events, and wait for replies.

A chat is a plain dictionary. Everything sent, and everything the agent answered, is kept in chat["turns"] in the
shape of a recording:
    {"note": "type 'Hi'", "sent": {"type": "message", "text": "Hi"}, "replies": [activity, ...]}
In a live run the replies come from the agent through its channel (directline.py or agents_sdk.py). In a replay
(the default) they come from the test's recording, and what the test sends must be what was recorded (its text, a
card's values, an event's value, its files, and the chat's agent, variables and locale): if it is not, the test
has changed and must be recorded again.

Each step marks where it starts (chat["step_start"]): the checks look at the agent's reply to the latest step.
The card steps are in card_steps.py, and the sign-in step in sign_in_cards.py.
"""

import json
import random
import time

from csfoundryevals import (
    agents_sdk,
    attached_files,
    directline,
    masking,
    project,
    run,
    shared,
    sign_in_app,
    sign_in_user,
)
from csfoundryevals.trace import SIGN_IN_NOTES, problem_in, with_line_breaks

RECORD_AGAIN = "; record the test again with pytest --live --record"


def start(agent_name, locale="", variables=None):
    """Open a new chat with the project's agent called agent_name, in a locale ("" for the agent's own). variables
    sets global variables that external sources can set, like {"UserName": "Ana"}, as the chat opens (the Copilot
    Studio Kit's external variables). Gives back the chat. The agent's greeting is its first turn."""
    agent = run.agent_named(agent_name)
    record = run.current()
    if variables is None:
        variables = {}
    chat = {"agent": agent, "turns": [], "step_start": 0, "live": None, "recorded": None, "variables": variables}
    chat["number"] = len(record["chats"]) + 1
    # The side-effect checks keep to the rows saved since then ({chat_started}).
    chat["started"] = time.time()
    if locale == "":
        locale = agent.get("locale", "")
    chat["locale"] = locale
    if run.is_live():
        if "writes" in record and not agent.get("writes_allowed", False):
            message = "setup: this test changes data (cf.writes), but agent " + agent_name
            raise RuntimeError(message + " has no writes_allowed = true in " + project.settings_name())
        # The random answers of answer_cards come from this seed, which the recording keeps for replays.
        chat["seed"] = random.randrange(1000000)
        greeting = open_live(chat, locale)
    else:
        recorded = recorded_chat(record, agent_name, variables, locale)
        chat["seed"] = recorded["seed"]
        chat["recorded"] = recorded["turns"]
        greeting = recorded["turns"][0]["replies"]
    chat["rng"] = random.Random(chat["seed"])
    chat["turns"].append({"note": "open a new chat", "sent": None, "replies": greeting})
    record["chats"].append(chat)
    return chat


def open_live(chat, locale):
    """Open the chat with the real agent, signed in as its settings say. Gives back the greeting."""
    agent = chat["agent"]
    if agent["transport"] == "directline":
        live, greeting = directline.start(agent, locale, chat["variables"])
    else:
        scope = agents_sdk.token_scope(agent)
        # A run never asks anyone to sign in: a user's sign-in is the one csfoundryevals signin saved.
        if agent["auth"].startswith("user_"):
            token = sign_in_user.get_token(agent, scope, False)
        else:
            token = sign_in_app.app_token(agent, scope)
        live, greeting = agents_sdk.start(agent, token, locale, chat["variables"])
    chat["live"] = live
    return greeting


def recorded_chat(record, agent_name, variables, locale):
    """In a replay: the test's next recorded chat, which must be with the same agent, variables and locale."""
    recording = record["recording"]
    if recording is None:
        raise RuntimeError("setup: this test has no recording yet; record it with pytest --live --record")
    number = len(record["chats"])
    if number == len(recording["chats"]):
        raise RuntimeError("setup: this test opens more chats than its recording has" + RECORD_AGAIN)
    recorded = recording["chats"][number]
    if recorded["agent"] != agent_name:
        message = "setup: chat " + str(number + 1) + " was recorded with agent " + recorded["agent"]
        raise RuntimeError(message + ", not " + agent_name + RECORD_AGAIN)
    # Recordings made before chats could set variables have none.
    if masking.comparable(recorded.get("variables", {})) != masking.comparable(variables):
        raise RuntimeError("setup: chat " + str(number + 1) + " was recorded with other variables" + RECORD_AGAIN)
    # Recordings made before the locale was kept have none, and replay as before.
    if "locale" in recorded and recorded["locale"] != locale:
        message = "setup: chat " + str(number + 1) + " was recorded in locale '" + recorded["locale"] + "', not '"
        raise RuntimeError(message + locale + "'" + RECORD_AGAIN)
    return recorded


def begin_step(chat, local_button=False):
    """Mark where the test's next step starts: the checks look at the agent's replies from here on."""
    # Earlier versions kept the last step across any number of buttons that sent nothing.
    if local_button:
        if "before_button" not in chat:
            chat["before_button"] = chat["step_start"]
    else:
        chat.pop("before_button", None)
    chat["step_start"] = len(chat["turns"])


def send_turn(chat, note, activity, timeout_s, question=False):
    """Send one activity and keep it with the agent's replies as a turn. Gives back the replies. The turn keeps
    attached files as their names and fingerprints, never the files themselves."""
    kept = attached_files.without_content(activity)
    if run.is_live():
        if activity.get("type") == "message":
            pace()
        # A wait or sign-in continues an exchange. Keep its original send time for Application Insights.
        if question:
            chat["questions"] = chat.get("questions", 0) + 1
            chat["sent_at"] = time.time()
            chat["question_turn"] = len(chat["turns"])
        elif note not in SIGN_IN_NOTES.values() and activity["type"] != "endOfConversation":
            chat["competing_activity"] = True
        replies = channel_of(chat).send(chat["live"], activity, timeout_s)
    else:
        replies = recorded_replies(chat, kept)
    chat["turns"].append({"note": note, "sent": kept, "replies": replies})
    stop_if_throttled(replies)
    return replies


def wait_turn(chat, note, text, timeout_s):
    """Read replies without sending anything, until one says text or the time is up. Keeps them as a turn."""
    if not run.is_live():
        replies = recorded_replies(chat, None)
    elif chat["agent"]["transport"] == "directline":
        replies = channel_of(chat).wait(chat["live"], text, timeout_s)
    else:
        raise RuntimeError("setup: waiting without sending needs the Direct Line channel; the Agents SDK can't")
    chat["turns"].append({"note": note, "sent": None, "replies": replies})
    stop_if_throttled(replies)
    return replies


def stop_if_throttled(replies):
    """A reply that says the agent was throttled or reached its usage limit is about capacity, not about the
    agent, so it stops the test as a service problem (exit code 4), in a replay too."""
    for activity in replies:
        if activity.get("type") == "message":
            problem = problem_in(activity.get("text") or "", 0)
            if problem is not None and problem["kind"] == "throttled":
                raise RuntimeError("service: the agent was throttled (" + problem["detail"] + "), so the test stopped")


def channel_of(chat):
    """The module that talks to the chat's agent: directline or agents_sdk."""
    if chat["agent"]["transport"] == "directline":
        return directline
    return agents_sdk


def recorded_replies(chat, activity):
    """In a replay: the recorded replies of this turn. What the test sends must be what was recorded."""
    number = len(chat["turns"])
    if number == len(chat["recorded"]):
        raise RuntimeError("setup: turn " + str(number) + " is not in the recording" + RECORD_AGAIN)
    recorded = chat["recorded"][number]
    sent_now = what_was_sent(masking.mask_data(activity))
    sent_then = what_was_sent(recorded["sent"])
    if masking.comparable(sent_now) != masking.comparable(sent_then):
        message = "setup: turn " + str(number) + " sends " + sent_now + ", but the recording sent " + sent_then
        raise RuntimeError(message + RECORD_AGAIN)
    return recorded["replies"]


def what_was_sent(activity):
    """A few words about what a turn sent, to compare a replay with its recording: its type, name and text, a
    card's values or an event's value, and each attached file's name and fingerprint."""
    if activity is None:
        return "nothing (a wait)"
    words = activity.get("type", "")
    if activity.get("name"):
        words = words + " " + activity["name"]
    if activity.get("text"):
        words = words + " '" + activity["text"] + "'"
    # An invoke's value is left out: for a sign-in it holds a token, which a replay doesn't have.
    if activity.get("value") is not None and activity.get("type") != "invoke":
        words = words + " " + json.dumps(activity["value"], sort_keys=True, ensure_ascii=False)
    files = []
    for attachment in activity.get("attachments") or []:
        files.append(attachment["name"] + " (sha256 " + attachment["sha256"][:12] + ")")
    if len(files) > 0:
        words = words + " with " + ", ".join(files)
    return words


def pace():
    """Before a message: wait until the gap since the last message is over ([limits] max_messages_per_minute).
    Agents in trial environments answer more than about 10 messages a minute with throttling errors. The workers
    of a parallel run (pytest -n) keep the gap between all their messages (shared.py)."""
    if shared.parallel():
        wait_s = shared.message_wait(run.RUN["gap_s"])
        if wait_s > 0:
            time.sleep(wait_s)
        return
    if run.RUN["last_sent"] is not None:
        wait_s = run.RUN["gap_s"] - (time.monotonic() - run.RUN["last_sent"])
        if wait_s > 0:
            time.sleep(wait_s)
    run.RUN["last_sent"] = time.monotonic()


def send(chat, text, timeout_s=None, files=None):
    """Type a message. files attaches files from the project's folder, like ["files/a.txt"], as a chat window
    does; with text "" the files are sent on their own. Gives back the agent's replies."""
    activity = {"type": "message", "text": text}
    note = "type '" + text + "'"
    if files is not None and len(files) > 0:
        activity["attachments"] = attached_files.attachments_of(files)
        names = attached_files.names_of(activity["attachments"])
        if text == "":
            note = "attach " + names
        else:
            note = note + " and attach " + names
    begin_step(chat)
    return send_turn(chat, note, activity, timeout_s, question=True)


def event(chat, name, value=None, timeout_s=None):
    """Send an event, like a web page would, with a value if it has one. Gives back the agent's replies."""
    activity = {"type": "event", "name": name}
    if value is not None:
        activity["value"] = value
    begin_step(chat)
    return send_turn(chat, "send the event '" + name + "'", activity, timeout_s)


def end(chat):
    """Tell the agent the conversation is over. Gives back what it said after that (usually nothing)."""
    begin_step(chat)
    return send_turn(chat, "end the chat", {"type": "endOfConversation"}, None)


def wait_for_text(chat, text, timeout_s=None):
    """Wait, without sending anything, for a reply that says text (any letter case). Direct Line only."""
    begin_step(chat)
    replies = wait_turn(chat, "wait for '" + text + "'", text, timeout_s)
    if text.lower() not in answer_text(chat).lower():
        raise AssertionError("wait_for_text: expected a reply that says '" + text + "'. None came while waiting.")
    return replies


def latest_replies(chat):
    """The agent's replies in the chat's latest turn (at the start, its greeting)."""
    return chat["turns"][-1]["replies"]


def answer_text(chat, message=0):
    """The text of the agent's messages in reply to the test's latest step, one message per line. message=2 gives
    only its second message, like the Copilot Studio Kit's expected position of the response."""
    texts = []
    for turn in chat["turns"][chat["step_start"] :]:
        for activity in turn["replies"]:
            if activity.get("type") == "message" and activity.get("text"):
                texts.append(with_line_breaks(activity["text"]).strip())
    if message == 0:
        return "\n".join(texts)
    if message > len(texts):
        found = str(len(texts)) + " message(s)"
        raise AssertionError("the agent's reply has " + found + ", so it has no message " + str(message))
    return texts[message - 1]


def abort_if_text(chat, text):
    """Stop the test as a setup problem when the agent's latest reply says text (any letter case): for example
    a test user who already passed the quiz, so the test can't run as written."""
    if text.lower() in answer_text(chat).lower():
        raise RuntimeError("setup: the agent said '" + text + "', so the test's setup needs fixing")
