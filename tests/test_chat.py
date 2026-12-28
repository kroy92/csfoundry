"""The chat steps (chat.py) and recordings (recordings.py), with a made-up agent (chat_fakes.py): a live chat
keeps every turn, its recording replays it without calling anything, and a replay must send what was recorded."""

import json
from types import SimpleNamespace

import pytest
from chat_fakes import SETTINGS, fake_agent, message, new_run, texts

import csfoundry as cf
from csfoundry import chat as chat_module
from csfoundry import masking, recordings, run


def record_and_save(tmp_path):
    """Save the running test's chats as its recording. Gives back the recording's path."""
    path = recordings.path_of(tmp_path, run.test_name())
    recordings.save(path, run.current())
    return path


def test_a_live_chat_keeps_every_turn_and_its_recording_replays_it(monkeypatch, tmp_path):
    happened = fake_agent(monkeypatch, [message("Hello!")], [[message("We open at 9.")]])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper", "en-GB")
    replies = cf.send(chat, "When do you open?")

    assert texts(chat["turns"][0]["replies"]) == ["Hello!"]
    assert texts(replies) == ["We open at 9."]
    assert chat["turns"][1]["note"] == "type 'When do you open?'"
    assert happened["sent"] == [{"type": "message", "text": "When do you open?"}]
    assert happened["locale"] == "en-GB"
    path = record_and_save(tmp_path)
    assert path == tmp_path / "recordings" / "test_chat" / (run.test_name().split("::")[1] + ".json")

    # The replay gives the same turns, and sends nothing.
    new_run(monkeypatch, "replay", tmp_path, SETTINGS)
    chat = cf.start("helper")
    assert texts(cf.send(chat, "When do you open?")) == ["We open at 9."]
    assert len(happened["sent"]) == 1


def test_a_recording_is_masked(monkeypatch, tmp_path):
    monkeypatch.setattr(masking, "HIDDEN_VALUES", [])
    masking.hide("made-up-secret", "<secret>")
    greeting = [message("Hello learner@contoso.com, your key is made-up-secret.")]
    fake_agent(monkeypatch, greeting, [])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    cf.start("helper")
    saved = record_and_save(tmp_path).read_text(encoding="utf-8")
    assert "Hello <email>, your key is <secret>." in saved
    assert json.loads(saved)["chats"][0]["agent"] == "helper"


def test_a_replay_that_sends_something_else_must_be_recorded_again(monkeypatch, tmp_path):
    fake_agent(monkeypatch, [message("Hello!")], [[message("Hi there.")]])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    cf.send(cf.start("helper"), "Hi")
    record_and_save(tmp_path)

    new_run(monkeypatch, "replay", tmp_path, SETTINGS)
    chat = cf.start("helper")
    message_text = "^setup: turn 1 sends message 'Bye', but the recording sent message 'Hi'; record the test again"
    with pytest.raises(RuntimeError, match=message_text):
        cf.send(chat, "Bye")
    with pytest.raises(RuntimeError, match="^setup: this test opens more chats than its recording has"):
        cf.start("helper")


def test_a_replay_without_a_recording_says_how_to_make_one(monkeypatch, tmp_path):
    new_run(monkeypatch, "replay", tmp_path, SETTINGS)
    with pytest.raises(RuntimeError, match=r"^setup: csfoundry.toml has no agent nobody \(its agents: helper\)$"):
        cf.start("nobody")
    with pytest.raises(RuntimeError, match="^setup: this test has no recording yet; record it with pytest --live"):
        cf.start("helper")
    new_run(monkeypatch, "replay", None, {})
    with pytest.raises(RuntimeError, match="^setup: there is no csfoundry.toml in the tests' folder or above it"):
        cf.start("helper")


def test_messages_keep_to_max_messages_per_minute(monkeypatch, tmp_path):
    clock = {"now": 0, "waited": []}

    def monotonic():
        return clock["now"]

    def sleep(seconds):
        clock["waited"].append(seconds)
        clock["now"] = clock["now"] + seconds

    # The made-up clock also gives the time the chat opens (time.time).
    made_up_time = SimpleNamespace(monotonic=monotonic, sleep=sleep, time=monotonic)
    monkeypatch.setattr(chat_module, "time", made_up_time)
    fake_agent(monkeypatch, [], [[message("1")], [message("2")], [], [message("3")]])
    settings = dict(SETTINGS)
    settings["limits"] = {"max_messages_per_minute": 6}
    new_run(monkeypatch, "live", tmp_path, settings)
    chat = cf.start("helper")
    cf.send(chat, "one")
    cf.send(chat, "two")  # 10 seconds after the first message
    cf.event(chat, "ping")  # events are not counted
    cf.send(chat, "three")
    assert clock["waited"] == [10, 10]


def test_events_waits_and_the_end(monkeypatch, tmp_path):
    answers = [[message("Event seen.")], [message("Working on it.")], [message("Your ticket is READY.")], []]
    happened = fake_agent(monkeypatch, [], answers)
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper")
    cf.event(chat, "pageOpened", {"page": "orders"})
    cf.send(chat, "Open a ticket")
    cf.wait_for_text(chat, "is ready")  # any letter case
    assert cf.answer_text(chat) == "Your ticket is READY."
    cf.end(chat)

    assert happened["sent"][0] == {"type": "event", "name": "pageOpened", "value": {"page": "orders"}}
    assert happened["waited_for"] == ["is ready"]
    assert happened["sent"][-1] == {"type": "endOfConversation"}
    assert chat["turns"][3]["sent"] is None  # a wait sends nothing


def test_a_wait_that_hears_nothing_fails_and_the_agents_sdk_cannot_wait(monkeypatch, tmp_path):
    fake_agent(monkeypatch, [], [[message("Still working.")]])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper")
    with pytest.raises(AssertionError, match="^wait_for_text: expected a reply that says 'Done'. None came"):
        cf.wait_for_text(chat, "Done", 5)

    chat["agent"]["transport"] = "agents_sdk"
    with pytest.raises(RuntimeError, match="^setup: waiting without sending needs the Direct Line channel"):
        cf.wait_for_text(chat, "Done")


def test_answer_text_is_the_reply_to_the_latest_step_and_abort_if_text_stops_a_test(monkeypatch, tmp_path):
    fake_agent(monkeypatch, [message("Hello!")], [[message("Line one<br>line two"), message("Anything else?")]])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper")
    assert cf.answer_text(chat) == "Hello!"  # before any step, the greeting
    cf.send(chat, "Hi")
    assert cf.answer_text(chat) == "Line one\nline two\nAnything else?"
    cf.abort_if_text(chat, "you already passed")  # not said, so the test goes on
    with pytest.raises(RuntimeError, match="^setup: the agent said 'anything else', so the test's setup needs"):
        cf.abort_if_text(chat, "anything else")


def test_a_recordings_name_follows_the_test(tmp_path):
    path = recordings.path_of(tmp_path, "tests/test_policy.py::test_cancel[14 days/online]")
    assert path == tmp_path / "recordings" / "test_policy" / "test_cancel[14_days_online].json"
    assert recordings.load(path) is None
