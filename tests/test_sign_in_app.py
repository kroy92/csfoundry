"""Signing in as an app, the judge or Dataverse (sign_in_app.py): each method builds its credential. Nothing
reaches Microsoft Entra ID."""

from types import SimpleNamespace

import pytest
from azure.identity import (
    AzureCliCredential,
    AzurePipelinesCredential,
    ClientSecretCredential,
    ManagedIdentityCredential,
    WorkloadIdentityCredential,
)
from sign_in_fakes import fake_azure_sign_in, refused_credential

from csfoundryevals import masking, sign_in_app

SECRET = "made-up-app-secret-123"
PIPELINE_TOKEN = "made-up-pipeline-token"
APP_CREDENTIALS = [
    "ClientSecretCredential",
    "CertificateCredential",
    "WorkloadIdentityCredential",
    "ManagedIdentityCredential",
    "AzurePipelinesCredential",
    "AzureCliCredential",
]


def app_agent(auth, more):
    """A made-up agent that signs in as an app with this method, plus more settings."""
    agent = {"name": "hr", "auth": auth, "tenant_id": "env:APP_TENANT", "client_id": "env:APP_CLIENT"}
    for key in more:
        agent[key] = more[key]
    return agent


def set_app_values(monkeypatch, tmp_path):
    """Made-up values for every variable the app methods read."""
    monkeypatch.setenv("APP_TENANT", "tenant-1")
    monkeypatch.setenv("APP_CLIENT", "client-1")
    monkeypatch.setenv("APP_SECRET", SECRET)
    monkeypatch.setenv("APP_CERTIFICATE", "C:/certificates/hr.pem")
    monkeypatch.setenv("APP_CONNECTION", "connection-1")
    monkeypatch.setenv("SYSTEM_ACCESSTOKEN", PIPELINE_TOKEN)
    token_file = tmp_path / "federated-token.txt"
    token_file.write_text("made-up-federated-token", encoding="utf-8")
    monkeypatch.setenv("AZURE_FEDERATED_TOKEN_FILE", str(token_file))


def test_each_method_builds_its_credential(monkeypatch, tmp_path):
    set_app_values(monkeypatch, tmp_path)
    kinds = {
        "app_secret": ClientSecretCredential,
        "app_managed_identity": ManagedIdentityCredential,
        "app_workload_identity": WorkloadIdentityCredential,
        "app_azure_pipelines": AzurePipelinesCredential,
    }
    more = {"secret": "env:APP_SECRET", "service_connection_id": "env:APP_CONNECTION"}
    for auth in kinds:
        assert isinstance(sign_in_app.agent_credential(app_agent(auth, more)), kinds[auth])
    # The judge and Dataverse sign in with the Azure CLI's account when their auth setting says nothing else.
    assert isinstance(sign_in_app.credential_for({}), AzureCliCredential)


def test_each_method_gives_its_credential_the_right_values(monkeypatch, tmp_path):
    # Stand-ins keep what each credential was built with; a real CertificateCredential reads its file at once.
    set_app_values(monkeypatch, tmp_path)
    made = []

    def build(*args, **kwargs):
        made.append([list(args), kwargs])
        return SimpleNamespace()

    for name in APP_CREDENTIALS:
        monkeypatch.setattr(sign_in_app, name, build)
    sign_in_app.agent_credential(app_agent("app_secret", {"secret": "env:APP_SECRET"}))
    sign_in_app.agent_credential(app_agent("app_certificate", {"certificate": "env:APP_CERTIFICATE"}))
    sign_in_app.agent_credential(app_agent("app_workload_identity", {}))
    sign_in_app.agent_credential({"name": "hr", "auth": "app_managed_identity"})
    sign_in_app.agent_credential(app_agent("app_azure_pipelines", {"service_connection_id": "env:APP_CONNECTION"}))
    sign_in_app.credential_for({"auth": "azure_cli", "tenant_id": "env:APP_TENANT"})

    pipelines = {"tenant_id": "tenant-1", "client_id": "client-1", "service_connection_id": "connection-1"}
    pipelines["system_access_token"] = PIPELINE_TOKEN
    assert made == [
        [["tenant-1", "client-1", SECRET], {}],
        [["tenant-1", "client-1"], {"certificate_path": "C:/certificates/hr.pem"}],
        [[], {"tenant_id": "tenant-1", "client_id": "client-1"}],
        [[], {}],  # a system-assigned managed identity needs no settings
        [[], pipelines],
        [[], {"subscription": "tenant-1"}],  # the Azure CLI's account in that tenant
    ]


def test_secrets_are_hidden_from_everything_printed(monkeypatch, tmp_path):
    set_app_values(monkeypatch, tmp_path)
    monkeypatch.setattr(masking, "HIDDEN_VALUES", [])  # what this test hides is forgotten after it
    sign_in_app.agent_credential(app_agent("app_secret", {"secret": "env:APP_SECRET"}))
    sign_in_app.agent_credential(app_agent("app_azure_pipelines", {"service_connection_id": "env:APP_CONNECTION"}))
    assert masking.mask_text(SECRET + " and " + PIPELINE_TOKEN) == "<secret> and <secret>"


def test_a_token_or_the_reason_there_is_none(monkeypatch):
    agent = app_agent("app_secret", {"secret": "env:APP_SECRET"})
    scope = "https://api.powerplatform.com/.default"
    fake_azure_sign_in(monkeypatch)
    assert sign_in_app.app_token(agent, scope) == "token-1"
    assert sign_in_app.service_token({"auth": "azure_cli"}, sign_in_app.COGNITIVE_SERVICES_SCOPE) == "token-1"

    # Only the first line of azure-identity's message is kept: it says what went wrong.
    monkeypatch.setattr(sign_in_app, "credential_for", refused_credential)
    with pytest.raises(RuntimeError, match=r"^sign-in: AADSTS7000215: Invalid client secret provided\.$"):
        sign_in_app.app_token(agent, scope)
    with pytest.raises(RuntimeError, match=r"^sign-in: AADSTS7000215"):
        sign_in_app.service_token({"auth": "azure_cli"}, scope)
