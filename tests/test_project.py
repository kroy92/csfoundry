"""Tests for reading a project: finding csfoundryevals.toml, env:NAME values, and the variables a project uses."""

import pytest

from csfoundryevals import masking, project

SETTINGS = """schema = 1
[agents.policy]
transport = "directline"
token_endpoint = "env:POLICY_TOKEN_ENDPOINT"
auth = "directline_token_endpoint"
[agents.orders]
transport = "agents_sdk"
auth = "app_azure_pipelines"
tenant_id = "env:ORDERS_TENANT_ID"
[judge]
endpoint = "env:JUDGE_ENDPOINT"
deployment = "gpt-4.1-mini"
"""


def make_project(folder, text=SETTINGS):
    """Write a csfoundryevals.toml in folder and give back the folder."""
    (folder / "csfoundryevals.toml").write_text(text, encoding="utf-8")
    return folder


def test_the_project_is_found_from_a_folder_inside_it(tmp_path):
    make_project(tmp_path)
    inside = tmp_path / "tests" / "deep"
    inside.mkdir(parents=True)
    assert project.find_project(inside) == tmp_path.resolve()


def test_no_project_gives_none(tmp_path):
    assert project.find_project(tmp_path) is None


def test_read_project_gives_the_settings_or_a_problem(tmp_path):
    settings, problem = project.read_project(make_project(tmp_path))
    assert problem == "" and settings["agents"]["policy"]["auth"] == "directline_token_endpoint"
    make_project(tmp_path, "schema = = 1")
    settings, problem = project.read_project(tmp_path)
    assert settings is None and problem.startswith("csfoundryevals.toml: ")
    settings, problem = project.read_project(tmp_path / "missing")
    assert settings is None and "csfoundryevals new" in problem


def test_env_values_and_secrets(monkeypatch):
    masking.start_fresh()
    monkeypatch.setenv("MY_SECRET", "s3cret-value")
    assert project.get_value("plain text") == "plain text"
    assert project.get_secret("env:MY_SECRET") == "s3cret-value"
    assert masking.mask_text("the s3cret-value") == "the <secret>"
    monkeypatch.delenv("MY_SECRET")
    with pytest.raises(RuntimeError, match="setup: the environment variable MY_SECRET is not set"):
        project.get_value("env:MY_SECRET")
    monkeypatch.setenv("MY_SECRET", "  ")
    with pytest.raises(RuntimeError, match="is empty"):
        project.get_value("env:MY_SECRET")


def test_variables_of_lists_each_once_with_the_ones_a_sign_in_reads(tmp_path, monkeypatch):
    settings, problem = project.read_project(make_project(tmp_path))
    names = project.variables_of(settings)
    assert names == ["POLICY_TOKEN_ENDPOINT", "ORDERS_TENANT_ID", "SYSTEM_ACCESSTOKEN", "JUDGE_ENDPOINT"]
    for name in names:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("JUDGE_ENDPOINT", "https://judge.example.com")
    assert project.not_set(names) == ["POLICY_TOKEN_ENDPOINT", "ORDERS_TENANT_ID", "SYSTEM_ACCESSTOKEN"]


def test_test_users_are_hidden(monkeypatch):
    masking.start_fresh()
    monkeypatch.setenv("TEST_USER", "Test User One")
    project.hide_test_users({"agents": {"quiz": {"user": "env:TEST_USER"}, "other": {}}})
    assert masking.mask_text("hello Test User One") == "hello <test user>"
    # [privacy] hide_names: other names to hide, like the test user's display name, which a reply may say.
    monkeypatch.setenv("TEST_USER_NAME", "Megan Example")
    project.hide_test_users({"agents": {}, "privacy": {"hide_names": ["TEST_USER_NAME", "NOT_SET"]}})
    assert masking.mask_text("Hi Megan Example!") == "Hi <test user>!"


def test_the_env_file_is_read_but_set_variables_win(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("FROM_FILE=one\nALREADY_SET=from-file\n", encoding="utf-8")
    monkeypatch.delenv("FROM_FILE", raising=False)
    monkeypatch.setenv("ALREADY_SET", "from-pipeline")
    assert project.load_env_file(tmp_path) is True
    assert project.get_value("env:FROM_FILE") == "one"
    assert project.get_value("env:ALREADY_SET") == "from-pipeline"
    monkeypatch.delenv("FROM_FILE")
    assert project.load_env_file(tmp_path / "missing") is False
