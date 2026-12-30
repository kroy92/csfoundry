"""The chat steps (chat.py) and recordings (recordings.py), with a made-up agent (chat_fakes.py): a live chat
keeps every turn, its recording replays it without calling anything, and a replay must send what was recorded."""

import base64
import hashlib
import json
from types import SimpleNamespace

import pytest
from chat_fakes import SETTINGS, fake_agent, message, new_run, texts

import csfoundryevals as cf
from csfoundryevals import chat as chat_module
from csfoundryevals import masking, recordings, run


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
    chat = cf.start("helper", "en-GB")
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


def test_a_replay_must_send_the_same_values_in_the_same_locale(monkeypatch, tmp_path):
    fake_agent(monkeypatch, [message("Hello!")], [[message("Booked.")], [message("Noted.")]])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper", "en-GB")
    # What a card sends (no text, only its values), then an event with a value.
    chat_module.send_turn(chat, "press 'Book'", {"type": "message", "value": {"date": "31 December"}}, None)
    cf.event(chat, "SetCountry", "UK")
    record_and_save(tmp_path)

    new_run(monkeypatch, "replay", tmp_path, SETTINGS)
    chat = cf.start("helper", "en-GB")
    card = {"type": "message", "value": {"date": "30 December"}}
    other_date = '^setup: turn 1 sends message {"date": "30 December"}, but the recording sent message {"date": "31'
    with pytest.raises(RuntimeError, match=other_date):
        chat_module.send_turn(chat, "press 'Book'", card, None)
    new_run(monkeypatch, "replay", tmp_path, SETTINGS)
    chat = cf.start("helper", "en-GB")
    chat_module.send_turn(chat, "press 'Book'", {"type": "message", "value": {"date": "31 December"}}, None)
    with pytest.raises(RuntimeError, match='^setup: turn 2 sends event SetCountry "France", but the recording sent'):
        cf.event(chat, "SetCountry", "France")
    new_run(monkeypatch, "replay", tmp_path, SETTINGS)
    with pytest.raises(RuntimeError, match="^setup: chat 1 was recorded in locale 'en-GB', not 'fr-FR'; record"):
        cf.start("helper", "fr-FR")


def test_a_replay_without_a_recording_says_how_to_make_one(monkeypatch, tmp_path):
    new_run(monkeypatch, "replay", tmp_path, SETTINGS)
    with pytest.raises(RuntimeError, match=r"^setup: csfoundryevals.toml has no agent nobody \(its agents: helper\)$"):
        cf.start("nobody")
    with pytest.raises(RuntimeError, match="^setup: this test has no recording yet; record it with pytest --live"):
        cf.start("helper")
    new_run(monkeypatch, "replay", None, {})
    with pytest.raises(RuntimeError, match="^setup: there is no csfoundryevals.toml in the tests' folder or above it"):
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


def write_files(folder):
    """Two made-up files to attach, in the project's files folder. Gives back their contents."""
    (folder / "files").mkdir()
    note = b"A made-up note with the code word TEAL-PLOVER-4471."
    picture = b"\x89PNG made-up picture"
    (folder / "files" / "file-a.txt").write_bytes(note)
    (folder / "files" / "file-c.png").write_bytes(picture)
    return note, picture


def fingerprint(content):
    """A file's sha256, as a turn keeps it."""
    return hashlib.sha256(content).hexdigest()


def test_attached_files_are_sent_but_kept_only_as_fingerprints(monkeypatch, tmp_path):
    note, picture = write_files(tmp_path)
    happened = fake_agent(monkeypatch, [message("Hello!")], [[message("I got 2 file(s).")]])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper")
    cf.send(chat, "check my files", files=["files/file-a.txt", "files/file-c.png"])

    # The channel gets each file inside the message, as a data: address.
    url = "data:text/plain;base64," + base64.b64encode(note).decode("ascii")
    assert happened["sent"][0]["attachments"][0] == {
        "contentType": "text/plain",
        "name": "file-a.txt",
        "contentUrl": url,
    }
    assert happened["sent"][0]["attachments"][1]["contentType"] == "image/png"
    # The turn keeps each file's name, type, size and fingerprint, never the file.
    turn = chat["turns"][1]
    assert turn["note"] == "type 'check my files' and attach file-a.txt, file-c.png"
    kept = {"name": "file-a.txt", "contentType": "text/plain", "size": len(note), "sha256": fingerprint(note)}
    assert turn["sent"]["attachments"][0] == kept
    saved = record_and_save(tmp_path).read_text(encoding="utf-8")
    assert "data:" not in saved and "TEAL-PLOVER" not in saved
    assert fingerprint(picture) in saved

    # The replay sends nothing and gives the recorded replies, while the files stay the same.
    new_run(monkeypatch, "replay", tmp_path, SETTINGS)
    chat = cf.start("helper")
    replies = cf.send(chat, "check my files", files=["files/file-a.txt", "files/file-c.png"])
    assert texts(replies) == ["I got 2 file(s)."]
    assert len(happened["sent"]) == 1


def test_a_replay_with_a_changed_or_missing_file_must_be_recorded_again(monkeypatch, tmp_path):
    note, picture = write_files(tmp_path)
    fake_agent(monkeypatch, [message("Hello!")], [[message("I got 1 file(s): file-a.txt.")]])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    cf.send(cf.start("helper"), "check my file", files=["files/file-a.txt"])
    record_and_save(tmp_path)

    changed = b"A changed note."
    (tmp_path / "files" / "file-a.txt").write_bytes(changed)
    new_run(monkeypatch, "replay", tmp_path, SETTINGS)
    now = "file-a.txt \\(sha256 " + fingerprint(changed)[:12] + "\\)"
    then = "file-a.txt \\(sha256 " + fingerprint(note)[:12] + "\\)"
    message_text = "^setup: turn 1 sends message 'check my file' with " + now + ", but the recording sent message "
    chat = cf.start("helper")
    with pytest.raises(RuntimeError, match=message_text + "'check my file' with " + then + "; record the test again"):
        cf.send(chat, "check my file", files=["files/file-a.txt"])
    with pytest.raises(RuntimeError, match="^setup: the file files/file-z.txt is not in the project's folder$"):
        cf.send(chat, "check my file", files=["files/file-z.txt"])


def test_a_file_can_be_sent_on_its_own_and_a_message_without_files_is_sent_as_before(monkeypatch, tmp_path):
    note, picture = write_files(tmp_path)
    happened = fake_agent(monkeypatch, [message("Hello!")], [[message("Please attach it.")], [message("Got it.")]])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper")
    cf.send(chat, "check my file")
    cf.send(chat, "", files=["files/file-c.png"])

    # Without files, a message is exactly what it always was, and the turn keeps that very activity.
    assert happened["sent"][0] == {"type": "message", "text": "check my file"}
    assert chat["turns"][1]["sent"] is happened["sent"][0]
    # A file sent on its own (to answer a question that asks for one) has no text, and its note says so.
    assert chat["turns"][2]["note"] == "attach file-c.png"
    assert happened["sent"][1]["text"] == ""
    assert chat["turns"][2]["sent"]["attachments"][0]["name"] == "file-c.png"
