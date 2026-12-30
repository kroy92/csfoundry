"""The test user's sign-in (sign_in_user.py) against a fake MSAL (sign_in_fakes.py), and csfoundryevals signin.
Nothing reaches Microsoft Entra ID."""

import pytest
from sign_in_fakes import DEVICE_MESSAGE, TEST_USER, TOKEN, agent_with, fake_msal, signed_in_as

from csfoundryevals import cli, sign_in_user

SCOPE = "https://api.powerplatform.com/.default"
# Made-up values for the env: names of a project made with csfoundryevals new --auth user_device_code.
USER_VALUES = {
    "AGENT_ENVIRONMENT_ID": "environment-1",
    "AGENT_SCHEMA_NAME": "cr123_helper",
    "AGENT_TENANT_ID": "tenant-1",
    "AGENT_CLIENT_ID": "client-1",
    "AGENT_USER": TEST_USER,
}


def test_the_saved_sign_in_of_the_test_user_is_used(monkeypatch, capsys):
    # Another account signed in first: it must not be used.
    happened = fake_msal(monkeypatch, ["someone@contoso.com", "Learner@Contoso.com"], {})
    assert sign_in_user.get_token(agent_with("user_device_code", "Prod"), SCOPE, False) == TOKEN
    assert happened["silent"] == ["Learner@Contoso.com"]
    assert capsys.readouterr().out == ""


def test_without_a_saved_sign_in_a_run_never_asks(monkeypatch):
    happened = fake_msal(monkeypatch, [], signed_in_as(TEST_USER))
    with pytest.raises(RuntimeError, match="^sign-in: there is no saved sign-in for the agent's test user"):
        sign_in_user.get_token(agent_with("user_device_code", "Prod"), SCOPE, False)
    assert happened["device_flows"] == 0

    # A saved sign-in that has expired can't be used either, and the run still never asks.
    happened = fake_msal(monkeypatch, [TEST_USER], signed_in_as(TEST_USER))
    happened["expired"] = True
    with pytest.raises(RuntimeError, match="or it has expired; run csfoundryevals signin$"):
        sign_in_user.get_token(agent_with("user_device_code", "Prod"), SCOPE, False)
    assert happened["device_flows"] == 0


def test_a_device_code_sign_in_prints_only_microsofts_message(monkeypatch, capsys):
    happened = fake_msal(monkeypatch, [], signed_in_as(TEST_USER))
    assert sign_in_user.get_token(agent_with("user_device_code", "Prod"), SCOPE, True) == TOKEN
    printed = capsys.readouterr().out
    assert printed == DEVICE_MESSAGE + "\n"
    assert TOKEN not in printed and TEST_USER not in printed
    assert happened["device_flows"] == 1


def test_another_account_is_refused_and_forgotten(monkeypatch, capsys):
    happened = fake_msal(monkeypatch, [], signed_in_as("someone@contoso.com"))
    agent = agent_with("user_device_code", "Prod")
    with pytest.raises(RuntimeError, match="another account than the test user") as caught:
        sign_in_user.get_token(agent, SCOPE, True)
    assert TOKEN not in str(caught.value) and TOKEN not in capsys.readouterr().out
    assert happened["removed"] == ["someone@contoso.com"]

    # The other account's sign-in is gone, so a run can't use it later.
    with pytest.raises(RuntimeError, match="no saved sign-in"):
        sign_in_user.get_token(agent, SCOPE, False)


def test_the_browser_sign_in_suggests_the_test_user(monkeypatch):
    # Entra ID may write the user name in other letter case; it is still the test user.
    happened = fake_msal(monkeypatch, [], signed_in_as("Learner@Contoso.com"))
    assert sign_in_user.get_token(agent_with("user_browser", "Prod"), SCOPE, True) == TOKEN
    assert happened["browser_hints"] == [TEST_USER]
    assert happened["device_flows"] == 0


def test_user_cached_signs_in_with_a_device_code_only_when_asked(monkeypatch):
    # csfoundryevals signin asks, and saves the sign-in that a pipeline's runs (user_cached) use from then on.
    happened = fake_msal(monkeypatch, [], signed_in_as(TEST_USER))
    agent = agent_with("user_cached", "Prod")
    assert sign_in_user.get_token(agent, SCOPE, True) == TOKEN
    assert sign_in_user.get_token(agent, SCOPE, False) == TOKEN
    assert happened["device_flows"] == 1


def test_a_failed_sign_in_gives_microsofts_reason(monkeypatch):
    fake_msal(monkeypatch, [], {"error": "access_denied", "error_description": "The user declined."})
    with pytest.raises(RuntimeError, match="^sign-in: The user declined.$"):
        sign_in_user.get_token(agent_with("user_device_code", "Prod"), SCOPE, True)
    # A device code nobody approved in time: MSAL's last answer is "pending", which says nothing useful.
    pending = {"error": "authorization_pending", "error_description": "AADSTS70016: Authorization is pending."}
    fake_msal(monkeypatch, [], pending)
    with pytest.raises(RuntimeError, match="^sign-in: the device code was not approved in time; start the sign-in"):
        sign_in_user.get_token(agent_with("user_device_code", "Prod"), SCOPE, True)


def test_each_project_agent_and_user_has_its_own_cache_file(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    one = sign_in_user.cache_path(tmp_path / "hr", "quiz", TEST_USER)
    assert one.parent == tmp_path / "csfoundryevals" / "sign-ins"
    assert "@" not in one.name and "learner" not in one.name
    assert one == sign_in_user.cache_path(tmp_path / "hr", "quiz", "LEARNER@contoso.com")
    assert one != sign_in_user.cache_path(tmp_path / "hr", "quiz", "someone@contoso.com")
    assert one != sign_in_user.cache_path(tmp_path / "hr", "faq", TEST_USER)
    assert one != sign_in_user.cache_path(tmp_path / "it", "quiz", TEST_USER)


def test_the_sign_in_host_follows_the_cloud(monkeypatch):
    happened = fake_msal(monkeypatch, [TEST_USER], {})
    for cloud in ["Prod", "High", "Mooncake"]:
        sign_in_user.get_token(agent_with("user_cached", cloud), SCOPE, False)
    assert happened["authorities"] == [
        "https://login.microsoftonline.com/tenant-1",
        "https://login.microsoftonline.us/tenant-1",
        "https://login.partner.microsoftonline.cn/tenant-1",
    ]
    agent = agent_with("user_cached", "Ex")
    with pytest.raises(RuntimeError, match="doesn't know the sign-in host of cloud Ex"):
        sign_in_user.get_token(agent, SCOPE, False)
    agent["authority_host"] = "login.example.ex"
    sign_in_user.get_token(agent, SCOPE, False)
    assert happened["authorities"][-1] == "https://login.example.ex/tenant-1"


def new_project(tmp_path, capsys, auth):
    """A new project in tmp_path whose agent signs in with auth. Gives back its folder."""
    folder = tmp_path / auth
    assert cli.main(["new", str(folder), "--auth", auth]) == 0
    capsys.readouterr()  # what csfoundryevals new printed is not part of the test
    return folder


def forget_after_test(monkeypatch, name):
    """Take a variable out of the environment again after the test, whatever sets it during the test."""
    monkeypatch.setenv(name, "")
    monkeypatch.delenv(name)


def test_csfoundry_signin_saves_the_test_users_sign_in(monkeypatch, tmp_path, capsys):
    happened = fake_msal(monkeypatch, [], signed_in_as(TEST_USER))
    for name in USER_VALUES:
        monkeypatch.setenv(name, USER_VALUES[name])
    folder = new_project(tmp_path, capsys, "user_device_code")

    assert cli.main(["signin", str(folder)]) == 0
    printed = capsys.readouterr().out
    assert DEVICE_MESSAGE in printed
    assert "Signed in for agent agent. Live runs will use this saved sign-in." in printed
    assert TOKEN not in printed and TEST_USER not in printed
    assert happened["authorities"] == ["https://login.microsoftonline.com/tenant-1"]
    assert happened["client_ids"] == ["client-1"]


def test_csfoundry_signin_reads_the_projects_env_file(monkeypatch, tmp_path, capsys):
    # A made-up .env in a new project: on a laptop the env: values come from there.
    happened = fake_msal(monkeypatch, [], signed_in_as(TEST_USER))
    folder = new_project(tmp_path, capsys, "user_device_code")
    lines = ""
    for name in USER_VALUES:
        forget_after_test(monkeypatch, name)
        lines = lines + name + "=" + USER_VALUES[name] + "\n"
    (folder / ".env").write_text(lines, encoding="utf-8")

    assert cli.main(["signin", str(folder)]) == 0
    assert happened["authorities"] == ["https://login.microsoftonline.com/tenant-1"]
    assert TEST_USER not in capsys.readouterr().out


def test_csfoundry_signin_names_its_problems(monkeypatch, tmp_path, capsys):
    fake_msal(monkeypatch, [], signed_in_as("someone@contoso.com"))
    for name in USER_VALUES:
        monkeypatch.setenv(name, USER_VALUES[name])
    folder = new_project(tmp_path, capsys, "user_device_code")

    assert cli.main(["signin", str(folder)]) == 3  # a sign-in problem
    assert cli.main(["signin", str(folder), "--agent", "nobody"]) == 2
    assert cli.main(["signin"]) == 2
    printed = capsys.readouterr().out
    assert "another account than the test user" in printed
    assert "No agent nobody in this project." in printed
    assert "someone@contoso.com" not in printed and TOKEN not in printed


def test_csfoundry_signin_skips_agents_that_sign_in_as_an_app(monkeypatch, tmp_path, capsys):
    happened = fake_msal(monkeypatch, [], signed_in_as(TEST_USER))
    folder = new_project(tmp_path, capsys, "app_secret")

    assert cli.main(["signin", str(folder), "--agent", "agent"]) == 0
    assert "Agent agent signs in with app_secret: there is no user sign-in to save." in capsys.readouterr().out
    assert happened["authorities"] == []  # nothing was signed in
