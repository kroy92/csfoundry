"""Tests for the csfoundryevals command: help, version, new (for every sign-in method), check and doctor."""

import csfoundryevals
from csfoundryevals import cli, cli_run
from csfoundryevals.sign_in_methods import AUTH_METHODS


def test_version_and_help(capsys):
    assert cli.main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == "csfoundryevals " + csfoundryevals.__version__
    assert cli.main(["--help"]) == 0
    assert "csfoundryevals new <folder>" in capsys.readouterr().out
    assert cli.main([]) == 2
    assert cli.main(["fly"]) == 2
    assert "Unknown command: fly" in capsys.readouterr().out


def test_every_sign_in_method_makes_a_project_that_checks(tmp_path, capsys):
    for method in AUTH_METHODS:
        folder = tmp_path / method
        assert cli.main(["new", str(folder), "--auth", method]) == 0
        assert cli.main(["check", str(folder)]) == 0, capsys.readouterr().out
        assert (folder / "tests" / "test_agent.py").is_file()
        assert (folder / "pytest.ini").is_file()  # so pytest's root is the project's folder
    assert "OK: 1 agent(s), judge gpt-4.1-mini" in capsys.readouterr().out


def test_env_example_lists_each_variable_once_and_no_values(tmp_path):
    folder = tmp_path / "app"
    cli.main(["new", str(folder), "--auth", "app_certificate"])
    lines = (folder / ".env.example").read_text(encoding="utf-8").splitlines()
    assert lines[1:] == [
        "AGENT_CONNECTION_URL=",
        "AGENT_TENANT_ID=",
        "AGENT_CLIENT_ID=",
        "AGENT_CERTIFICATE=",
        "JUDGE_ENDPOINT=",
    ]
    assert (folder / ".gitignore").read_text(encoding="utf-8") == ".env\nruns/\n"


def test_mistakes_are_refused_and_nothing_is_overwritten(tmp_path, capsys):
    folder = tmp_path / "busy"
    folder.mkdir()
    (folder / "notes.txt").write_text("mine", encoding="utf-8")
    assert cli.main(["new", str(folder)]) == 2
    assert "is not empty" in capsys.readouterr().out
    assert cli.main(["new", str(tmp_path / "x"), "--auth", "password"]) == 2
    assert cli.main(["new"]) == 2
    assert cli.main(["check"]) == 2
    assert cli.main(["check", str(tmp_path / "nothing")]) == 2


def test_check_lists_each_problem(tmp_path, capsys):
    (tmp_path / "csfoundryevals.toml").write_text('schema = 1\n[agents.a]\ntransport = "web"\n', encoding="utf-8")
    assert cli.main(["check", str(tmp_path)]) == 2
    printed = capsys.readouterr().out
    assert "transport: 'web' must be one of: agents_sdk, directline" in printed
    assert "problem(s) found." in printed


def test_doctor_names_each_variable_but_never_its_value(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "user"
    cli.main(["new", str(folder), "--auth", "user_device_code"])
    capsys.readouterr()
    for name in [
        "AGENT_ENVIRONMENT_ID",
        "AGENT_SCHEMA_NAME",
        "AGENT_TENANT_ID",
        "AGENT_CLIENT_ID",
        "AGENT_USER",
    ]:
        monkeypatch.setenv(name, "value-of-" + name)
    monkeypatch.delenv("JUDGE_ENDPOINT", raising=False)
    assert cli.main(["doctor", str(folder)]) == 3
    printed = capsys.readouterr().out
    assert "Agent agent: transport agents_sdk" in printed
    assert "AGENT_USER: set" in printed and "JUDGE_ENDPOINT: not set" in printed
    assert "value-of-" not in printed
    monkeypatch.setenv("JUDGE_ENDPOINT", "https://judge.example.com")
    assert cli.main(["doctor", str(folder)]) == 0
    assert cli.main(["doctor"]) == 2


MISTAKES = """import csfoundryevals as cf


def test_hours():
    chat = cf.start("agnet")
    cf.send(chat, "When do you open?")
    cf.expect_txt_any(chat, ["9"])
    cf.judge(chat, "relevanse")


def test_a_ticket():
    cf.writes("opens a ticket")
    chat = cf.start("agent")
"""


def test_csfoundry_check_reads_the_test_files(tmp_path, capsys):
    folder = tmp_path / "made"
    assert cli.main(["new", str(folder)]) == 0
    (folder / "tests" / "test_mistakes.py").write_text(MISTAKES, encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["check", str(folder)]) == 2
    lines = capsys.readouterr().out.splitlines()
    assert "tests/test_mistakes.py line 5: csfoundryevals.toml has no agent agnet (did you mean 'agent'?)" in lines
    expected = (
        "tests/test_mistakes.py line 7: csfoundryevals has no cf.expect_txt_any (did you mean 'expect_text_any'?)"
    )
    assert expected in lines
    expected = "tests/test_mistakes.py line 8: there is no judge relevanse, built in or in rubrics.toml (did you mean"
    assert any(line.startswith(expected) for line in lines)
    start = "tests/test_mistakes.py test_a_ticket: changes data "
    assert start + "(cf.writes), but [limits] max_write_tests_per_run is 0, so it can't run live" in lines
    assert start + "with agent agent, which has no writes_allowed = true" in lines
    assert "5 problem(s) found in the test files." in lines


def test_selftest_runs_csfoundrys_own_tests(tmp_path, monkeypatch, capsys):
    words = ["-q", "-p", "no:cacheprovider", "-k", "test_old_private_folders_are_deleted"]
    assert cli.main(["selftest"] + words) == 0
    # The installed package has no tests: they are in a checkout of the repository.
    monkeypatch.setattr(cli_run, "__file__", str(tmp_path / "site-packages" / "csfoundryevals" / "cli_run.py"))
    assert cli.main(["selftest"]) == 2
    assert "csfoundryevals selftest runs the tests of a checkout" in capsys.readouterr().out
