"""Offline projects with a made-up agent and a writer that only notes which tests it would save."""

import json

from plugin_fakes import FAKES_TEXT, RECORDING, add_recording, make_project, run_folder_of

WRITER = """
from csfoundryevals import recordings


def save(path, record):
    with open("saved.txt", "a", encoding="utf-8") as file:
        file.write(record["name"] + "\\n")


def judge_preflight(settings):
    return []


recordings.save = save
preflight.judge_preflight = judge_preflight
"""


def test_a_skip_after_opening_a_chat_keeps_the_old_verdict(pytester, monkeypatch):
    tests = """import pytest
import csfoundryevals as cf


def test_opening_hours():
    cf.start("helper")
    pytest.skip("come back later")
"""
    folder = make_project(pytester, tests)
    old = dict(RECORDING, judged=[{"judge": "relevance", "result": {"relevance_result": "pass"}}])
    add_recording(folder, old)
    path = folder / "recordings" / "test_helper" / "test_opening_hours.json"
    before = path.read_bytes()
    (folder / "conftest.py").write_text(FAKES_TEXT + WRITER, encoding="utf-8")
    monkeypatch.setenv("CSFOUNDRYEVALS_LIVE", "1")
    for option in ["--live", "--rejudge"]:
        result = pytester.runpytest_subprocess(option, "--record")
        assert result.ret == 0
        result.assert_outcomes(skipped=1)
        history = (folder / "runs" / "history.jsonl").read_text("utf-8").splitlines()
        assert json.loads(history[-1])["result"] == "skipped"
        assert path.read_bytes() == before
        assert not (folder / "saved.txt").exists()


def test_setup_only_keeps_the_recording_without_a_call_result(pytester, monkeypatch):
    tests = """import csfoundryevals as cf


def setup_function():
    cf.start("helper")


def test_opening_hours():
    assert False, "setup only should never run the test"
"""
    folder = make_project(pytester, tests)
    add_recording(folder, RECORDING)
    (folder / "conftest.py").write_text(FAKES_TEXT + WRITER, encoding="utf-8")
    monkeypatch.setenv("CSFOUNDRYEVALS_LIVE", "1")
    for option in ["--live", "--rejudge"]:
        result = pytester.runpytest_subprocess("--setup-only", option, "--record")
        assert result.ret == 0
        assert "the test did not run" in result.stdout.str()
        assert not (folder / "saved.txt").exists()


def test_a_failed_setup_or_a_skip_followed_by_an_assertion_cannot_save(pytester, monkeypatch):
    tests = """import pytest
import csfoundryevals as cf


def setup_function(function):
    cf.start("helper")
    if function.__name__ == "test_opening_hours":
        assert False, "setup stopped"


def test_opening_hours():
    pass


def test_skip():
    pytest.skip("could not finish")


def teardown_function(function):
    if function.__name__ == "test_skip":
        assert False, "cleanup failed"
"""
    folder = make_project(pytester, tests)
    add_recording(folder, RECORDING)
    path = folder / "recordings" / "test_helper" / "test_skip.json"
    path.write_text(json.dumps(dict(RECORDING, test="tests/test_helper.py::test_skip")), encoding="utf-8")
    (folder / "conftest.py").write_text(FAKES_TEXT + WRITER, encoding="utf-8")
    monkeypatch.setenv("CSFOUNDRYEVALS_LIVE", "1")
    for option in ["--live", "--rejudge"]:
        result = pytester.runpytest_subprocess(option, "--record")
        assert result.ret == 1
        assert "cleanup failed" in result.stdout.str() and "setup stopped" in result.stdout.str()
        assert not (folder / "saved.txt").exists()


def test_a_teardown_skip_keeps_the_call_result_in_reports_and_history(pytester, monkeypatch):
    tests = """import pytest
import csfoundryevals as cf


def test_pass():
    cf.start("helper")


def test_fail():
    cf.start("helper")
    assert False, "wrong answer"


def test_known():
    cf.known_defect("wrong answer")
    cf.start("helper")
    assert False, "wrong answer"


def test_skip():
    cf.start("helper")
    pytest.skip("try later")


def test_stopped():
    cf.start("helper")
    raise RuntimeError("timeout: no reply")


def teardown_function():
    pytest.skip("no cleanup")
"""
    folder = make_project(pytester, tests)
    (folder / "conftest.py").write_text(FAKES_TEXT + WRITER, encoding="utf-8")
    monkeypatch.setenv("CSFOUNDRYEVALS_LIVE", "1")
    result = pytester.runpytest_subprocess("--live", "--record")
    assert result.ret == 4
    share = run_folder_of(folder) / "share"
    results = json.loads((share / "run.json").read_text("utf-8"))["tests"]
    prefix = "tests/test_helper.py::test_"
    expected = {"pass": "passed", "fail": "failed", "known": "known defect", "skip": "skipped", "stopped": "stopped"}
    for name in expected:
        assert results[prefix + name]["result"] == expected[name]
    history = (folder / "runs" / "history.jsonl").read_text("utf-8").splitlines()
    assert len(history) == len(expected)
    for line in history:
        entry = json.loads(line)
        assert results[entry["test"]] == {"result": entry["result"], "code": entry["code"]}
    saved = (folder / "saved.txt").read_text("utf-8").splitlines()
    assert sorted(saved) == [prefix + "fail", prefix + "known", prefix + "pass"]


def test_the_exit_message_explains_missing_evidence(pytester):
    make_project(pytester, 'def test_stopped():\n    raise RuntimeError("service: no result")\n')
    result = pytester.runpytest_subprocess()
    assert result.ret == 4
    result.stdout.fnmatch_lines(["csfoundryevals: replay run, exit code 4: *service*missing*evidence*"])


def test_an_expected_failure_cannot_hide_a_service_interruption(pytester, monkeypatch):
    tests = """import pytest
import csfoundryevals as cf

pytestmark = pytest.mark.xfail(reason="waiting for a fix")


def test_interrupted():
    cf.start("helper")
    raise RuntimeError("timeout: no reply")


def test_cleanup():
    cf.start("helper")


def teardown_function(function):
    if function.__name__ == "test_cleanup":
        raise RuntimeError("service: cleanup interrupted")


def test_expected():
    cf.start("helper")
    assert False, "wrong answer"


def test_explicit():
    cf.start("helper")
    pytest.xfail("known issue")


def test_plain():
    raise ValueError("expected by pytest")


def test_setup_word():
    raise ValueError("setup")


def test_service_word():
    raise ValueError("service: bad argument")
"""
    folder = make_project(pytester, tests)
    (folder / "conftest.py").write_text(FAKES_TEXT + WRITER, encoding="utf-8")
    monkeypatch.setenv("CSFOUNDRYEVALS_LIVE", "1")
    result = pytester.runpytest_subprocess("--live", "--record")
    assert result.ret == 4
    share = run_folder_of(folder) / "share"
    results = json.loads((share / "run.json").read_text("utf-8"))["tests"]
    prefix = "tests/test_helper.py::test_"
    for name in ["interrupted", "cleanup"]:
        assert results[prefix + name] == {"result": "stopped", "code": 4}
    for name in ["expected", "explicit", "plain", "setup_word", "service_word"]:
        assert results[prefix + name] == {"result": "known defect", "code": 0}
    saved = (folder / "saved.txt").read_text("utf-8").splitlines()
    assert sorted(saved) == [prefix + "expected", prefix + "explicit"]


def two_packages(pytester, tests):
    """Two files with the same name and the same tests."""
    folder = make_project(pytester, tests)
    other = folder / "tests" / "other"
    other.mkdir()
    (other / "__init__.py").write_text("", encoding="utf-8")
    (other / "test_helper.py").write_text(tests, encoding="utf-8")
    return folder


def test_plain_tests_can_share_names(pytester):
    two_packages(pytester, "def test_hours():\n    assert 2 + 2 == 4\n")
    assert pytester.runpytest_subprocess("--collect-only").ret == 0
    for options in [[], ["-n", "2"]]:
        result = pytester.runpytest_subprocess(*options)
        assert result.ret == 0
        result.assert_outcomes(passed=2)


def test_naming_a_function_does_not_make_a_test_open_a_chat(pytester):
    two_packages(
        pytester,
        """from types import SimpleNamespace

import csfoundryevals as cf
from csfoundryevals import start


def test_import():
    assert callable(cf.start)


def test_other_start():
    assert cf.__name__ and slice(1, 3).start == 1


def test_local_name():
    cf = SimpleNamespace(start=list)
    items = cf.start()
    assert items == []


def test_argument(start=list):
    items = start()
    assert items == []
""",
    )
    assert pytester.runpytest_subprocess("--collect-only").ret == 0
    pytester.runpytest_subprocess().assert_outcomes(passed=8)


def test_a_standalone_check_needs_no_recording_paths(pytester):
    tests = 'import csfoundryevals as cf\n\ndef test_sum():\n    cf.check("sum", 2 + 2 == 4, "Added two pairs")\n'
    pytester.makepyfile(test_plain=tests)
    pytester.runpytest_subprocess().assert_outcomes(passed=1)


def test_selecting_the_same_file_twice_cannot_save_twice(pytester, monkeypatch):
    make_project(pytester, 'import csfoundryevals as cf\n\ndef test_open():\n    cf.start("helper")\n')
    (pytester.path / "conftest.py").write_text(FAKES_TEXT + WRITER, encoding="utf-8")
    monkeypatch.setenv("CSFOUNDRYEVALS_LIVE", "1")
    path = "tests/test_helper.py"
    for options in [["-n", "2"], []]:
        result = pytester.runpytest_subprocess(path, path, "--keep-duplicates", "--live", "--record", *options)
        assert result.ret == 2 and "same recording" in result.stdout.str()
        assert not (pytester.path / "saved.txt").exists()
    result = pytester.runpytest_subprocess(path, "--live", "--record", "-n", "2")
    assert result.ret == 0
    assert (pytester.path / "saved.txt").read_text("utf-8").splitlines() == [path + "::test_open"]


def test_two_workers_cannot_each_replace_the_same_recording(pytester, monkeypatch):
    make_project(pytester, 'import csfoundryevals as cf\n\ndef test_open():\n    cf.start("helper")\n')
    (pytester.path / "conftest.py").write_text(FAKES_TEXT + WRITER, encoding="utf-8")
    monkeypatch.setenv("CSFOUNDRYEVALS_LIVE", "1")
    result = pytester.runpytest_subprocess("--live", "--record", "-n", "2", "--dist=each")
    assert result.ret == 2 and "same recording" in result.stdout.str()
    assert not (pytester.path / "saved.txt").exists()


def test_a_chat_in_a_helper_cannot_read_or_write_a_shared_recording(pytester, monkeypatch):
    tests = """from start_chat import open_chat


def test_hours():
    open_chat()
"""
    folder = two_packages(pytester, tests)
    helper = 'from csfoundryevals import start\n\ndef open_chat():\n    start("helper")\n'
    (folder / "start_chat.py").write_text(helper, encoding="utf-8")
    reader = """

def load(path):
    with open("loaded.txt", "w", encoding="utf-8") as file:
        file.write("read")


recordings.load = load
"""
    (folder / "conftest.py").write_text(FAKES_TEXT + WRITER + reader, encoding="utf-8")
    monkeypatch.setenv("CSFOUNDRYEVALS_LIVE", "1")
    for options in [[], ["-n", "2"], ["--live", "--record"], ["--rejudge", "--record", "-n", "2"]]:
        result = pytester.runpytest_subprocess(*options)
        assert result.ret == 2
        assert "same recording" in result.stdout.str()
        assert not (folder / "loaded.txt").exists()
        assert not (folder / "saved.txt").exists()
