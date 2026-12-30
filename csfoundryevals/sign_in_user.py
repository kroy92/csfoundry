"""Sign in as the agent's test user (its user setting), for agents set to "Authenticate with Microsoft", and for
sign-in cards answered by SSO (sign_in = "sso", sign_in_cards.py).

The methods (the agent's auth setting):
- user_device_code: the saved sign-in, or else a device code (open a web page, type the code, sign in);
- user_browser: the saved sign-in, or else a browser window (only on a desktop);
- user_cached: only the saved sign-in, for pipelines; csfoundryevals signin saves it once.
The sign-in is saved encrypted (on Windows with DPAPI, so only this Windows account can read it), in one file per
project, agent and user, outside the project folder. Only the test user's account is ever used: a new sign-in
with any other account is refused. Nothing is printed except Microsoft's device-code message.
"""

import hashlib
import os
from pathlib import Path

import msal
from msal_extensions import PersistedTokenCache, build_encrypted_persistence

from csfoundryevals import project
from csfoundryevals.sign_in_methods import SIGN_IN_HOSTS


def get_token(agent, scope, may_ask):
    """A token for scope, for the agent's test user. may_ask=False uses only the saved sign-in."""
    user = project.get_value(agent["user"])
    app = sign_in_app(agent, user, scope)

    # Step 1: the saved sign-in of the test user, never of any other account.
    accounts = app.get_accounts(username=user)
    if len(accounts) > 0:
        result = app.acquire_token_silent([scope], account=accounts[0])
        # MSAL gives back None, or a result without a token, when the saved sign-in can't be used any more.
        if result and "access_token" in result:
            return result["access_token"]
    if not may_ask:
        message = "sign-in: there is no saved sign-in for the agent's test user, or it has expired; "
        raise RuntimeError(message + "run csfoundryevals signin")

    # Step 2: a new sign-in, then make sure it was the test user.
    if agent["auth"] == "user_browser":
        result = app.acquire_token_interactive([scope], login_hint=user)
    else:
        result = device_code_sign_in(app, scope)
    return checked_token(app, result, user)


def device_code_sign_in(app, scope):
    """Sign in with a device code: show Microsoft's message (a web page and a code), then wait for it."""
    flow = app.initiate_device_flow(scopes=[scope])
    if "user_code" not in flow:
        raise RuntimeError("sign-in: the device-code sign-in did not start: " + str(flow.get("error_description")))
    # flush: in a pipeline's log the message must show at once, while csfoundryevals waits for the sign-in.
    print(flow["message"], flush=True)
    return app.acquire_token_by_device_flow(flow)


def checked_token(app, result, user):
    """The token of a new sign-in, if it was the test user's. Another account is refused and forgotten."""
    if "access_token" not in result:
        # When nobody approves a device code in time, MSAL gives back the last thing it heard: still pending.
        if result.get("error") in ["authorization_pending", "expired_token"]:
            raise RuntimeError("sign-in: the device code was not approved in time; start the sign-in again")
        raise RuntimeError("sign-in: " + str(result.get("error_description", result.get("error"))))
    signed_in = result.get("id_token_claims", {}).get("preferred_username", "")
    if signed_in.lower() != user.lower():
        # Forget that account, so a later run can't pick up its saved sign-in either.
        for account in app.get_accounts(username=signed_in):
            app.remove_account(account)
        message = "sign-in: that was another account than the test user (the agent's user setting); "
        raise RuntimeError(message + "sign in again as the test user")
    return result["access_token"]


def sign_in_app(agent, user, scope):
    """The MSAL app that signs the test user in for scope, with its own encrypted cache file."""
    tenant_id = agent.get("tenant_id")
    client_id = agent.get("client_id")
    # With SSO the test client app (not the agent's own app) asks for a token to the Token exchange URL. An
    # Agents SDK agent with SSO needs both: its own app for the chat, the test client app for the card.
    if agent.get("sign_in") == "sso" and scope == project.get_value(agent["sso_scope"]):
        tenant_id = agent["sso_tenant_id"]
        client_id = agent["sso_client_id"]
    authority = "https://" + sign_in_host(agent) + "/" + project.get_value(tenant_id)
    cache = token_cache(cache_path(agent["folder"], agent["name"], user))
    return msal.PublicClientApplication(project.get_value(client_id), authority=authority, token_cache=cache)


def sign_in_host(agent):
    """The sign-in host for the agent's cloud, or the authority_host the project gives."""
    if "authority_host" in agent:
        return agent["authority_host"]
    cloud = agent.get("cloud", "Prod")
    if cloud not in SIGN_IN_HOSTS:
        raise RuntimeError(
            "setup: csfoundryevals doesn't know the sign-in host of cloud " + cloud + "; set authority_host"
        )
    return SIGN_IN_HOSTS[cloud]


def cache_path(project_folder, agent_name, user):
    """The cache file of one project, agent and user, named by a fingerprint that shows no e-mail address."""
    # Outside the project folder, so a saved sign-in is never shared or committed by mistake. The folder keeps the
    # old name, csfoundry, so the sign-ins saved before csfoundry became csfoundryevals are still found.
    root = Path.home() / ".csfoundry"
    if os.environ.get("LOCALAPPDATA"):
        root = Path(os.environ["LOCALAPPDATA"]) / "csfoundry"
    # sha256 turns the text into a fingerprint: the same text always gives the same name.
    key = str(Path(project_folder).resolve()) + "|" + agent_name + "|" + user.lower()
    return root / "sign-ins" / (hashlib.sha256(key.encode("utf-8")).hexdigest()[:24] + ".bin")


def token_cache(path):
    """The encrypted token cache in path (msal-extensions makes its folder when it first saves)."""
    return PersistedTokenCache(build_encrypted_persistence(str(path)))
