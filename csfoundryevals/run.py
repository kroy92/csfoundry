"""The run's state: replay, live or rejudge, the project, and what each test did.

The pytest plugin (pytest_plugin.py) sets it up when pytest starts, and the test API reads it:
- mode: "replay" (the default: each chat comes from the test's recording, and nothing is called), "live" (the
  real agents and judges), "record" (live, and then each test's chats are saved as its recording), "rejudge"
  (the chats come from the recordings, but the real judges are called) or "rejudge and record" (a rejudge, and
  then each test's new judge results replace the old ones in its recording);
- the project's folder and settings, and the run's own folder for its reports and private files;
- the pacing of messages, and how many judge calls the run has made.
"""

import os

from csfoundryevals import project, recordings

RUN = {"mode": "replay", "folder": None, "settings": {}, "run_folder": None, "judge_calls": 0, "keep_going": False}
RUN["rubrics"] = {}
# The tokens the judges have used in this run ([judge] max_tokens_per_run).
RUN["judge_tokens"] = 0
# The least time between two messages ([limits] max_messages_per_minute), and when the last one was sent.
RUN["gap_s"] = 0
RUN["last_sent"] = None
# How many tests that change data a live run has let run (cf.writes), and the test users' ids in Dataverse.
RUN["write_tests"] = 0
RUN["user_ids"] = {}
# Tests with a shared recording path, and the reason they must stop before using it.
RUN["recording_clashes"] = {}
# What each test did, by its name: its chats, its checks, its judge results and its Dataverse reads.
TESTS = {}


def setup(mode, folder, settings, run_folder):
    """Start a run: its mode, its project's folder and settings, and the folder for its reports."""
    RUN["mode"] = mode
    RUN["folder"] = folder
    RUN["settings"] = settings
    RUN["run_folder"] = run_folder
    RUN["judge_calls"] = 0
    RUN["judge_tokens"] = 0
    RUN["gap_s"] = 0
    RUN["last_sent"] = None
    # Whether a failed check lets the test go on (the plugin turns this on for a project's run).
    RUN["keep_going"] = False
    # The project's own judges, from its rubrics.toml (rubrics.py); the plugin reads them.
    RUN["rubrics"] = {}
    RUN["write_tests"] = 0
    RUN["user_ids"] = {}
    RUN["recording_clashes"] = {}
    per_minute = settings.get("limits", {}).get("max_messages_per_minute")
    if per_minute:
        RUN["gap_s"] = 60 / per_minute
    TESTS.clear()


def live_allowed():
    """True when CSFOUNDRYEVALS_LIVE=1, or the old CSFOUNDRY_LIVE=1, allows calls to real agents and judges."""
    return os.environ.get("CSFOUNDRYEVALS_LIVE") == "1" or os.environ.get("CSFOUNDRY_LIVE") == "1"


def mode_of(options):
    """replay, live, record, rejudge or "rejudge and record", from pytest's options (live, rejudge, record and
    repeat). A run that calls the real agents or judges needs CSFOUNDRYEVALS_LIVE=1 too. Gives back (mode, problem),
    where problem is "" or says which options don't go together."""
    if options["live"] and options["rejudge"]:
        return "", "--live talks to the real agents and --rejudge replays their chats, so use only one of them"
    if options["record"] and not options["live"] and not options["rejudge"]:
        return "", "--record saves what a live run or a rejudge did, so it needs --live or --rejudge too"
    mode = "replay"
    if options["live"] or options["rejudge"]:
        if not live_allowed():
            if options["rejudge"]:
                return "", "A rejudge calls the real judges, so it needs CSFOUNDRYEVALS_LIVE=1 as well as --rejudge"
            return (
                "",
                "A live run calls the real agents and judges, so it needs CSFOUNDRYEVALS_LIVE=1 as well as --live",
            )
        if options["rejudge"] and options["record"]:
            mode = "rejudge and record"
        elif options["rejudge"]:
            mode = "rejudge"
        elif options["record"]:
            mode = "record"
        else:
            mode = "live"
    if options["repeat"] > 1 and mode != "live":
        message = "--repeat runs each test again against the real agents, so it needs --live, and not --record"
        return "", message + " (a test has one recording)"
    return mode, ""


def is_live():
    """True when the run talks to the real agents: a live or recording run. A rejudge replays the chats."""
    return RUN["mode"] == "live" or RUN["mode"] == "record"


def calls_judges():
    """True when the run calls the real judges: every run but a replay."""
    return RUN["mode"] != "replay"


def test_name():
    """The test that is running, like tests/test_policy.py::test_cancel_window (pytest says which)."""
    # pytest sets PYTEST_CURRENT_TEST, with the stage at the end, like " (call)".
    return os.environ.get("PYTEST_CURRENT_TEST", "").rsplit(" ", 1)[0]


def current():
    """What the running test has done so far. Its first step makes its record, which in a replay or a rejudge
    holds its recording (None when it has none yet)."""
    name = test_name()
    if name == "":
        raise RuntimeError("setup: csfoundryevals' steps and checks work inside a test that pytest runs")
    if name not in TESTS:
        # Plain pytest tests never come here. A helper or fixture can open the first chat too.
        if name in RUN["recording_clashes"]:
            raise RuntimeError("setup: " + RUN["recording_clashes"][name])
        record = {"name": name, "chats": [], "checks": [], "judged": [], "dataverse": [], "recording": None}
        # The rows the side-effect checks saved for later queries (save_as), the Application Insights reads, and
        # each judge's verdict as this run graded it (for the reports).
        record["saved"] = {}
        record["app_insights"] = []
        record["verdicts"] = []
        if not is_live() and RUN["folder"] is not None:
            record["recording"] = recordings.load(recordings.path_of(RUN["folder"], name))
        TESTS[name] = record
    return TESTS[name]


def agent_named(name):
    """The settings of the project's agent called name, with its name and the project's folder added."""
    if RUN["folder"] is None:
        message = "setup: there is no " + project.SETTINGS_FILE + " in the tests' folder or above it"
        raise RuntimeError(message + "; make a project with csfoundryevals new")
    agents = RUN["settings"].get("agents", {})
    if name not in agents:
        message = "setup: " + project.settings_name() + " has no agent " + name
        raise RuntimeError(message + " (its agents: " + ", ".join(agents) + ")")
    return project.agent_of(RUN["settings"], name, RUN["folder"])
