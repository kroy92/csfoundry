"""The preflight (preflight.py): before a live run's first chat, each problem stops it with its own exit code.
Fakes answer for MSAL, azure-identity, Direct Line and the judge's service, so nothing is called and no chat is
ever opened."""

from types import SimpleNamespace

import requests
from directline_fakes import fake_service
from sign_in_fakes import TEST_USER, fake_azure_sign_in, fake_msal, refused_credential, signed_in_as

from csfoundryevals import cli, masking, preflight, project, sign_in_app

SETTINGS_TEXT = """schema = 1

[agents.helper]
transport = "agents_sdk"
environment_id = "env:AGENT_ENVIRONMENT_ID"
schema_name = "env:AGENT_SCHEMA_NAME"
auth = "user_device_code"
tenant_id = "env:AGENT_TENANT_ID"
client_id = "env:AGENT_CLIENT_ID"
user = "env:AGENT_USER"

[judge]
endpoint = "env:JUDGE_ENDPOINT"
deployment = "gpt-4.1-mini"

[dataverse]
url = "env:DATAVERSE_URL"
"""
VALUES = {
    "AGENT_ENVIRONMENT_ID": "environment-1",
    "AGENT_SCHEMA_NAME": "cr123_helper",
    "AGENT_TENANT_ID": "tenant-1",
    "AGENT_CLIENT_ID": "client-1",
    "AGENT_USER": TEST_USER,
    "JUDGE_ENDPOINT": "https://judge.example.com/",
    "DATAVERSE_URL": "https://org1.crm.example.com",
}
MODELS = "https://judge.example.com/openai/v1/models"
NOT_SAVED = "Agent helper: sign-in: there is no saved sign-in for the agent's test user, or it has expired; "
NOT_SAVED = NOT_SAVED + "run csfoundryevals signin"
REFUSED = "sign-in: AADSTS7000215: Invalid client secret provided."


def fake_judge_service(monkeypatch, status, text):
    """The judge's service answers with this status and text (None: it can't be reached). Gives back what it
    was asked: [address, headers] for each request."""
    asked = []

    def get(url, headers, timeout):
        asked.append([url, headers])
        if status is None:
            raise requests.ConnectionError("made-up: the network is down")
        return SimpleNamespace(status_code=status, text=text)

    monkeypatch.setattr(preflight, "requests", SimpleNamespace(get=get, RequestException=requests.RequestException))
    return asked


def ready_project(monkeypatch, tmp_path):
    """A project in tmp_path whose variables are set, whose test user's sign-in is saved, and whose judge and
    Dataverse take their sign-in. Gives back its settings and what happened."""
    (tmp_path / "csfoundryevals.toml").write_text(SETTINGS_TEXT, encoding="utf-8")
    settings, problem = project.read_project(tmp_path)
    for name in VALUES:
        monkeypatch.setenv(name, VALUES[name])
    happened = fake_msal(monkeypatch, [TEST_USER], {})
    fake_azure_sign_in(monkeypatch)
    happened["judge_asked"] = fake_judge_service(monkeypatch, 200, "{}")
    return settings, happened


def on_directline(settings, more):
    """Put the agent on Direct Line (in memory), with its token endpoint and more settings."""
    agent = {"transport": "directline", "auth": "directline_token_endpoint", "token_endpoint": "env:FAQ_TOKEN_ENDPOINT"}
    for key in more:
        agent[key] = more[key]
    settings["agents"]["helper"] = agent


def test_a_ready_project_passes_and_no_chat_is_opened(monkeypatch, tmp_path, capsys):
    settings, happened = ready_project(monkeypatch, tmp_path)
    assert preflight.preflight(settings, tmp_path, False) == []
    assert happened["silent"] == [TEST_USER]  # the saved sign-in gave a token

    assert cli.main(["check", str(tmp_path), "--preflight"]) == 0
    assert "Preflight OK" in capsys.readouterr().out


def test_variables_not_set_stop_the_run_with_3(monkeypatch, tmp_path, capsys):
    settings, happened = ready_project(monkeypatch, tmp_path)
    missing = ["AGENT_TENANT_ID", "JUDGE_ENDPOINT", "DATAVERSE_URL"]
    for name in missing:
        monkeypatch.delenv(name)
    # The agent, the judge and Dataverse each name a variable, in the order of the file.
    problems = []
    for name in missing:
        problems.append([3, "The environment variable " + name + " is not set."])
    assert preflight.preflight(settings, tmp_path, False) == problems
    assert happened["silent"] == []  # no sign-in is tried until every variable is set
    assert cli.main(["check", str(tmp_path), "--preflight"]) == 3
    assert "JUDGE_ENDPOINT is not set" in capsys.readouterr().out

    # On a laptop the values come from the project's .env file. (monkeypatch takes them out after the test.)
    lines = ""
    for name in missing:
        lines = lines + name + "=" + VALUES[name] + "\n"
    (tmp_path / ".env").write_text(lines, encoding="utf-8")
    assert cli.main(["check", str(tmp_path), "--preflight"]) == 0

    # A sign-in can read a variable by itself, like the judge's Azure Pipelines sign-in SYSTEM_ACCESSTOKEN.
    settings["judge"]["auth"] = "azure_pipelines"
    monkeypatch.delenv("SYSTEM_ACCESSTOKEN", raising=False)
    message = "The environment variable SYSTEM_ACCESSTOKEN is not set."
    assert preflight.preflight(settings, tmp_path, False) == [[3, message]]


def test_a_user_sign_in_that_is_not_saved_gives_3(monkeypatch, tmp_path):
    settings, happened = ready_project(monkeypatch, tmp_path)
    happened = fake_msal(monkeypatch, [], signed_in_as(TEST_USER))
    assert preflight.preflight(settings, tmp_path, False) == [[3, NOT_SAVED]]  # nobody there to ask
    assert happened["device_flows"] == 0

    # With a person at the keyboard the sign-in is asked for now, before the first chat.
    assert preflight.preflight(settings, tmp_path, True) == []
    assert happened["device_flows"] == 1

    # user_cached is for pipelines: it never asks, even with a person there.
    happened = fake_msal(monkeypatch, [], signed_in_as(TEST_USER))
    settings["agents"]["helper"]["auth"] = "user_cached"
    assert preflight.preflight(settings, tmp_path, True) == [[3, NOT_SAVED]]
    assert happened["device_flows"] == 0


def test_direct_line_problems_give_4_or_3_before_any_conversation(monkeypatch, tmp_path):
    settings, happened = ready_project(monkeypatch, tmp_path)
    failures = {}
    for number in [1, 2, 3, 4]:
        failures["get token " + str(number)] = 503
    service = fake_service(monkeypatch, {}, failures)
    on_directline(settings, {})
    # The token endpoint failed four times: a service problem.
    failed = 'Agent helper: service: the service failed (503): {"error": {"code": "MadeUp"}}'
    assert preflight.preflight(settings, tmp_path, False) == [[4, failed]]
    assert "post conversations" not in service["calls"]

    # A wrong Direct Line secret is refused: a sign-in problem.
    service = fake_service(monkeypatch, {}, {})
    monkeypatch.setenv("FAQ_DIRECTLINE_SECRET", "wrong-secret")
    on_directline(settings, {"auth": "directline_secret", "secret": "env:FAQ_DIRECTLINE_SECRET"})
    refused = "Agent helper: sign-in: the agent refused the sign-in (403); sign in again or check its access: "
    assert preflight.preflight(settings, tmp_path, False) == [[3, refused + '{"error": {"code": "TokenExpired"}}']]
    assert service["calls"] == ["post generate"]


def test_sign_in_cards_that_cant_be_answered_give_3(monkeypatch, tmp_path):
    settings, happened = ready_project(monkeypatch, tmp_path)
    fake_service(monkeypatch, {}, {})
    on_directline(settings, {"sign_in": "manual"})
    message = "Agent helper: manual sign-in needs a person at the keyboard"
    assert preflight.preflight(settings, tmp_path, False) == [[3, message]]
    assert preflight.preflight(settings, tmp_path, True) == []

    # SSO needs the test user's saved sign-in (csfoundryevals signin); the preflight never asks for it.
    happened = fake_msal(monkeypatch, [], signed_in_as(TEST_USER))
    monkeypatch.setenv("AGENT_SSO_SCOPE", "api://auth-app-1/sso")
    sso = {"sign_in": "sso", "sso_scope": "env:AGENT_SSO_SCOPE", "user": "env:AGENT_USER"}
    sso["sso_tenant_id"] = "env:AGENT_TENANT_ID"
    sso["sso_client_id"] = "env:AGENT_CLIENT_ID"
    on_directline(settings, sso)
    assert preflight.preflight(settings, tmp_path, True) == [[3, NOT_SAVED]]
    assert happened["device_flows"] == 0


def test_a_mistake_in_the_settings_gives_2_before_the_preflight(monkeypatch, tmp_path, capsys):
    settings, happened = ready_project(monkeypatch, tmp_path)
    settings_file = tmp_path / "csfoundryevals.toml"
    settings_file.write_text(SETTINGS_TEXT.replace("schema = 1", "schema = 2"), encoding="utf-8")
    assert cli.main(["check", str(tmp_path), "--preflight"]) == 2
    assert happened["silent"] == []  # the preflight did not start
    assert "needs schema = 1" in capsys.readouterr().out


def test_refused_app_judge_and_dataverse_sign_ins_give_3(monkeypatch, tmp_path):
    settings, happened = ready_project(monkeypatch, tmp_path)
    settings["agents"]["helper"]["auth"] = "app_secret"
    settings["agents"]["helper"]["secret"] = "env:AGENT_SECRET"
    monkeypatch.setenv("AGENT_SECRET", "made-up-app-secret")
    monkeypatch.setattr(sign_in_app, "credential_for", refused_credential)

    assert preflight.preflight(settings, tmp_path, False) == [
        [3, "Agent helper: " + REFUSED],
        [3, "Judge: " + REFUSED],
        [3, "Dataverse: " + REFUSED],
    ]
    # Tests that read nothing from Dataverse don't need its sign-in, or its variable (a pipeline may run only them).
    monkeypatch.delenv("DATAVERSE_URL")
    assert preflight.preflight(settings, tmp_path, False, None, []) == [
        [3, "Agent helper: " + REFUSED],
        [3, "Judge: " + REFUSED],
    ]


def test_a_judge_service_that_refuses_the_sign_in_gives_3(monkeypatch, tmp_path):
    settings, happened = ready_project(monkeypatch, tmp_path)
    # The judge's service was asked for its models, with the judge's sign-in: a request that costs nothing.
    assert preflight.preflight(settings, tmp_path, False) == []
    assert happened["judge_asked"] == [[MODELS, {"Authorization": "Bearer token-1"}]]

    # Entra ID gave a token, but in another tenant than the judge's (the Azure CLI's default account).
    refusal = '{"error": {"code": "BadRequest", "message": "Token tenant does not match resource tenant."}}'
    fake_judge_service(monkeypatch, 400, refusal)
    refused = "Judge: sign-in: the judge's service refused the sign-in (400): " + refusal
    assert preflight.preflight(settings, tmp_path, False) == [[3, refused]]

    # A judge's service that fails, or can't be reached, is a service problem.
    fake_judge_service(monkeypatch, 503, "Service Unavailable")
    failed = "Judge: service: the service failed (503): Service Unavailable"
    assert preflight.preflight(settings, tmp_path, False) == [[4, failed]]
    fake_judge_service(monkeypatch, None, "")
    unreached = "Judge: connection: could not reach the judge's endpoint"
    assert preflight.preflight(settings, tmp_path, False) == [[4, unreached]]


def test_a_rejudge_checks_only_the_judge(monkeypatch, tmp_path):
    settings, happened = ready_project(monkeypatch, tmp_path)
    # A rejudge replays the chats, so the agent's variables and sign-in are not needed.
    monkeypatch.delenv("AGENT_TENANT_ID")
    assert preflight.judge_preflight(settings) == []
    assert happened["silent"] == [] and happened["device_flows"] == 0
    assert happened["judge_asked"] == [[MODELS, {"Authorization": "Bearer token-1"}]]
    monkeypatch.delenv("JUDGE_ENDPOINT")
    assert preflight.judge_preflight(settings) == [[3, "The environment variable JUDGE_ENDPOINT is not set."]]
    del settings["judge"]
    message = "A rejudge calls the judge, but csfoundryevals.toml has no [judge] table."
    assert preflight.judge_preflight(settings) == [[2, message]]


def test_the_judge_and_dataverse_sign_in_for_their_own_service(monkeypatch, tmp_path):
    settings, happened = ready_project(monkeypatch, tmp_path)
    scopes = []

    def credential_for(table):
        def get_token(scope):
            scopes.append(scope)
            return SimpleNamespace(token="token-1")

        return SimpleNamespace(get_token=get_token)

    monkeypatch.setattr(sign_in_app, "credential_for", credential_for)
    assert preflight.preflight(settings, tmp_path, False) == []
    assert scopes == ["https://cognitiveservices.azure.com/.default", "https://org1.crm.example.com/.default"]


def test_a_judge_with_an_api_key_sends_it_and_hides_it(monkeypatch, tmp_path):
    settings, happened = ready_project(monkeypatch, tmp_path)
    monkeypatch.setattr(masking, "HIDDEN_VALUES", [])
    settings["judge"]["auth"] = "api_key"
    settings["judge"]["api_key"] = "env:JUDGE_KEY"
    monkeypatch.setenv("JUDGE_KEY", "made-up-judge-key")
    asked = fake_judge_service(monkeypatch, 200, "{}")
    assert preflight.preflight(settings, tmp_path, False) == []
    assert asked == [[MODELS, {"api-key": "made-up-judge-key"}]]
    assert masking.mask_text("made-up-judge-key") == "<secret>"
