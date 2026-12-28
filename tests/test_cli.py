"""Tests for the csfoundry command: help, version, new (for every sign-in method), check and doctor."""

import csfoundry
from csfoundry import cli
from csfoundry.sign_in_methods import AUTH_METHODS


def test_version_and_help(capsys):
    assert cli.main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == "csfoundry " + csfoundry.__version__
    assert cli.main(["--help"]) == 0
    assert "csfoundry new <folder>" in capsys.readouterr().out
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
    (tmp_path / "csfoundry.toml").write_text('schema = 1\n[agents.a]\ntransport = "web"\n', encoding="utf-8")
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
