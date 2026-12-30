"""The sign-in step (sign_in_cards.py) with a made-up agent (chat_fakes.py) and a fake MSAL (sign_in_fakes.py):
SSO, a posted token and a manual sign-in, live and replayed. Nothing reaches Entra ID or a sign-in page."""

from types import SimpleNamespace

import pytest
from chat_fakes import SETTINGS, fake_agent, message, new_run
from sign_in_fakes import TEST_USER, TOKEN, fake_msal

import csfoundryevals as cf
from csfoundryevals import masking, recordings, run, sign_in_cards

SCOPE = "api://auth-app-1/sso"  # the agent's Token exchange URL
SIGN_IN_BUTTON = {"type": "signin", "title": "Sign in", "value": "https://token.example/signin?code=made-up"}
SAS_URL = "https://token.example/api/post?sig=made-up-secret"


def oauth_card(more):
    """A reply with an OAuth card, as an agent set to "Authenticate manually" sends it, plus more content."""
    content = {"text": "Please sign in", "connectionName": "EntraID", "buttons": [SIGN_IN_BUTTON]}
    for key in more:
        content[key] = more[key]
    return {
        "type": "message",
        "attachments": [{"contentType": "application/vnd.microsoft.card.oauth", "content": content}],
    }


SSO_CARD = oauth_card({"tokenExchangeResource": {"id": "exchange-1", "uri": SCOPE}})
POST_CARD = oauth_card({"tokenPostResource": {"sasUrl": SAS_URL}})


def settings_with(sign_in):
    """The made-up project, with the agent's sign_in setting and what it needs."""
    agent = dict(SETTINGS["agents"]["helper"])
    agent["sign_in"] = sign_in
    agent["user"] = "env:SIGNIN_USER"
    agent["sso_scope"] = "env:HELPER_SSO_SCOPE"
    agent["sso_tenant_id"] = "env:SIGNIN_TENANT"
    agent["sso_client_id"] = "env:SIGNIN_CLIENT"
    agent["sso_token"] = "env:HELPER_SSO_TOKEN"
    return {"schema": 1, "agents": {"helper": agent}}


def test_sso_sends_the_saved_token_and_a_replay_needs_none(monkeypatch, tmp_path):
    msal = fake_msal(monkeypatch, [TEST_USER], {})
    monkeypatch.setenv("HELPER_SSO_SCOPE", SCOPE)
    monkeypatch.setattr(masking, "HIDDEN_VALUES", [])
    happened = fake_agent(monkeypatch, [SSO_CARD], [[message("You are signed in.")]])
    new_run(monkeypatch, "live", tmp_path, settings_with("sso"))
    chat = cf.start("helper")
    cf.sign_in(chat)

    value = {"id": "exchange-1", "connectionName": "EntraID", "token": TOKEN}
    assert happened["sent"] == [{"type": "invoke", "name": "signin/tokenExchange", "value": value}]
    assert msal["scopes"] == [[SCOPE]]
    saved = recordings.path_of(tmp_path, run.test_name())
    recordings.save(saved, run.current())
    assert TOKEN not in saved.read_text(encoding="utf-8")  # the recording keeps <token>

    # A replay signs nothing in: no variable is read and MSAL is not asked.
    monkeypatch.delenv("HELPER_SSO_SCOPE")
    new_run(monkeypatch, "replay", tmp_path, settings_with("sso"))
    chat = cf.start("helper")
    cf.sign_in(chat)
    cf.expect_text_any(chat, ["signed in"])
    assert len(msal["silent"]) == 1


def test_sso_problems_are_sign_in_problems(monkeypatch, tmp_path):
    fake_msal(monkeypatch, [TEST_USER], {})
    monkeypatch.setenv("HELPER_SSO_SCOPE", SCOPE)
    refusal = {"type": "invokeResponse", "value": {"status": 412, "body": {"failureDetail": "made-up detail"}}}
    happened = fake_agent(monkeypatch, [SSO_CARD], [[refusal]])
    new_run(monkeypatch, "live", tmp_path, settings_with("sso"))
    chat = cf.start("helper")
    with pytest.raises(RuntimeError, match="^sign-in: the SSO token exchange did not work: the agent answered 412"):
        cf.sign_in(chat)

    # The token goes only to the agent's own Token exchange URL, never to another address a card names.
    other = oauth_card({"tokenExchangeResource": {"id": "exchange-1", "uri": "api://somewhere-else/sso"}})
    happened = fake_agent(monkeypatch, [other], [])
    chat = cf.start("helper")
    with pytest.raises(RuntimeError, match="^sign-in: the card asks for a token to another address than sso_scope"):
        cf.sign_in(chat)
    assert happened["sent"] == []


def test_a_token_is_posted_to_the_cards_secure_address(monkeypatch, tmp_path):
    monkeypatch.setenv("HELPER_SSO_TOKEN", "made-up-oauth-token")
    posted = []

    def post(url, json, timeout):
        posted.append([url, json])
        return SimpleNamespace(status_code=200)

    monkeypatch.setattr(sign_in_cards, "requests", SimpleNamespace(post=post, RequestException=OSError))
    happened = fake_agent(monkeypatch, [POST_CARD], [[message("Thanks, you are signed in.")]])
    new_run(monkeypatch, "live", tmp_path, settings_with("token_post"))
    chat = cf.start("helper")
    cf.sign_in(chat)

    assert posted == [[SAS_URL, {"token": "made-up-oauth-token"}]]
    assert happened["sent"] == []  # nothing is sent in the chat: the agent's answer is waited for
    assert happened["waited_for"] == [""]
    assert masking.mask_text("made-up-oauth-token") == "<secret>"


def test_a_manual_sign_in_needs_a_person(monkeypatch, tmp_path):
    happened = fake_agent(monkeypatch, [oauth_card({})], [[message("Signed in.")]])
    new_run(monkeypatch, "live", tmp_path, settings_with("manual"))
    chat = cf.start("helper")
    # pytest keeps the keyboard to itself here, as a pipeline would: nobody can type the code.
    with pytest.raises(
        RuntimeError, match=r"^sign-in: manual sign-in needs a person at the keyboard \(run pytest with -s\)$"
    ):
        cf.sign_in(chat)

    def isatty():
        return True

    def typed(prompt):
        return " 123456 "

    monkeypatch.setattr(sign_in_cards, "sys", SimpleNamespace(stdin=SimpleNamespace(isatty=isatty)))
    monkeypatch.setattr("builtins.input", typed)
    monkeypatch.setattr(masking, "HIDDEN_VALUES", [])
    chat = cf.start("helper")
    cf.sign_in(chat)
    assert happened["sent"] == [{"type": "message", "text": "123456"}]
    assert masking.mask_text("code 123456") == "code <validation code>"


def test_no_card_or_no_sign_in_setting(monkeypatch, tmp_path):
    happened = fake_agent(monkeypatch, [message("Hello!")], [])
    new_run(monkeypatch, "live", tmp_path, settings_with("sso"))
    chat = cf.start("helper")
    cf.sign_in(chat, only_if_asked=True)  # over the Agents SDK an agent remembers a sign-in
    with pytest.raises(AssertionError, match="^sign_in: expected a sign-in card in the agent's latest reply"):
        cf.sign_in(chat)

    fake_agent(monkeypatch, [SSO_CARD], [])
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    chat = cf.start("helper")
    with pytest.raises(
        RuntimeError, match=r"^setup: agent helper has no sign_in setting \(sso, token_post or manual\)"
    ):
        cf.sign_in(chat)
    assert happened["sent"] == []
