"""A made-up agent and run for the tests of the chat steps, card steps, sign-in cards and checks. The agent
answers each thing sent with the next planned reply, so no channel and no network is used.
"""

from types import SimpleNamespace

from csfoundryevals import chat as chat_module
from csfoundryevals import run

# A project with one agent on Direct Line (its token endpoint is never called: fake_agent opens the chat).
SETTINGS = {"schema": 1, "agents": {"helper": {"transport": "directline", "auth": "directline_token_endpoint"}}}
SETTINGS["agents"]["helper"]["token_endpoint"] = "env:HELPER_TOKEN_ENDPOINT"


def new_run(monkeypatch, mode, folder, settings):
    """A fresh run for one test. pytest puts the old run back after the test."""
    monkeypatch.setattr(run, "RUN", dict(run.RUN))
    monkeypatch.setattr(run, "TESTS", {})
    run_folder = None
    if folder is not None:
        run_folder = folder / "runs" / "test-run"
    run.setup(mode, folder, settings, run_folder)


def fake_agent(monkeypatch, greeting, answers):
    """A made-up agent that greets with greeting, then gives each thing sent (or each wait) the next answer
    in answers, a list of replies. Gives back what happened: what was sent, and the chat's locale."""
    happened = {"sent": [], "waited_for": [], "locale": None}
    planned = list(answers)

    def open_live(chat, locale):
        happened["locale"] = locale
        chat["live"] = "a made-up chat"
        return greeting

    def send(live, activity, timeout_s):
        happened["sent"].append(activity)
        return planned.pop(0)

    def wait(live, text, timeout_s):
        happened["waited_for"].append(text)
        return planned.pop(0)

    def channel_of(chat):
        return SimpleNamespace(send=send, wait=wait)

    monkeypatch.setattr(chat_module, "open_live", open_live)
    monkeypatch.setattr(chat_module, "channel_of", channel_of)
    return happened


def message(text):
    """An agent's message."""
    return {"type": "message", "text": text}


def card_message(card):
    """An agent's message with an Adaptive Card."""
    attachment = {"contentType": "application/vnd.microsoft.card.adaptive", "content": card}
    return {"type": "message", "attachments": [attachment]}


def texts(replies):
    """What each reply says (None for one without text)."""
    said = []
    for reply in replies:
        said.append(reply.get("text"))
    return said


def made_chat(replies_by_turn, step_start):
    """A chat whose turns had these replies, whose latest step started at turn step_start."""
    turns = []
    for replies in replies_by_turn:
        turns.append({"note": "", "sent": None, "replies": replies})
    return {"turns": turns, "step_start": step_start}
