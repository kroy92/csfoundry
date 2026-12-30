"""Made-up projects for the tests that run pytest in its own process (pytest_plugin.py): a csfoundryevals.toml with
one agent, a test file and its recording, and a conftest.py with a made-up agent and preflight, so nothing is ever
called."""

import json

SETTINGS_TEXT = """schema = 1

[agents.helper]
transport = "directline"
auth = "directline_token_endpoint"
token_endpoint = "env:HELPER_TOKEN_ENDPOINT"
"""
TEST_TEXT = """import csfoundryevals as cf


def test_opening_hours():
    chat = cf.start("helper")
    cf.send(chat, "When do you open?")
    cf.expect_text_any(chat, ["9"])
"""
# The project's conftest.py for a live run: a made-up agent, and a preflight that finds what PROBLEMS lists.
FAKES_TEXT = """from types import SimpleNamespace

from csfoundryevals import chat, preflight

PROBLEMS = []


def open_live(the_chat, locale):
    the_chat["live"] = "a made-up chat"
    return [{"type": "message", "text": "Hello!"}]


def send(live, activity, timeout_s):
    return [{"type": "message", "text": "We open at 9."}]


def channel_of(the_chat):
    return SimpleNamespace(send=send)


def made_up_preflight(settings, folder, attended, agent_names=None, services=None):
    return PROBLEMS


chat.open_live = open_live
chat.channel_of = channel_of
preflight.preflight = made_up_preflight
"""


def run_folder_of(project_folder):
    """The project's first run folder. (The runs folder also holds the history: history.jsonl and trend.csv.)"""
    for path in sorted((project_folder / "runs").iterdir()):
        if path.is_dir():
            return path
    return None


def make_project(pytester, tests_text):
    """A project in pytester's folder with one agent and this test file. Gives back its folder."""
    folder = pytester.path
    (folder / "csfoundryevals.toml").write_text(SETTINGS_TEXT, encoding="utf-8")
    (folder / "pytest.ini").write_text("[pytest]\ntestpaths = tests\n", encoding="utf-8")
    (folder / "tests").mkdir()
    (folder / "tests" / "test_helper.py").write_text(tests_text, encoding="utf-8")
    return folder


RECORDING = {
    "test": "tests/test_helper.py::test_opening_hours",
    "chats": [
        {
            "agent": "helper",
            "seed": 1,
            "turns": [
                {"note": "open a new chat", "sent": None, "replies": [{"type": "message", "text": "Hello!"}]},
                {
                    "note": "type 'When do you open?'",
                    "sent": {"type": "message", "text": "When do you open?"},
                    "replies": [{"type": "message", "text": "We open at 9."}],
                },
            ],
        }
    ],
    "judged": [],
    "dataverse": [],
}


def add_recording(folder, recording):
    """A recording of test_opening_hours."""
    (folder / "recordings" / "test_helper").mkdir(parents=True)
    path = folder / "recordings" / "test_helper" / "test_opening_hours.json"
    path.write_text(json.dumps(recording), encoding="utf-8")
