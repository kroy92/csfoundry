"""Stand-ins for every sign-in, so no test reaches Microsoft Entra ID or a sign-in page: MSAL's
PublicClientApplication for the test user's sign-in (like MSAL it keeps the accounts that signed in, and finds them
by user name in any letter case), and azure-identity credentials for apps, the judge and Dataverse.
"""

from types import SimpleNamespace

from azure.core.exceptions import ClientAuthenticationError

from csfoundryevals import sign_in_app, sign_in_user

TEST_USER = "learner@contoso.com"
TOKEN = "made-up-access-token-1"
DEVICE_MESSAGE = "To sign in, use a web browser to open the page https://microsoft.com/devicelogin and enter "
DEVICE_MESSAGE = DEVICE_MESSAGE + "the code ABCD1234 to authenticate."
# What MSAL gives back when a saved sign-in can't be refreshed any more (unused for too long).
EXPIRED = {"error": "invalid_grant", "error_description": "AADSTS700082: The refresh token has expired."}


def signed_in_as(username):
    """What MSAL gives back after signing in as username: a token, and the claims that name the account."""
    return {"access_token": TOKEN, "id_token_claims": {"preferred_username": username}}


def agent_with(auth, cloud):
    """A made-up agent that signs in with this method, in this cloud (its env: values come from fake_msal)."""
    agent = {"name": "helper", "folder": "made-up-project", "transport": "agents_sdk", "cloud": cloud}
    agent["auth"] = auth
    agent["tenant_id"] = "env:SIGNIN_TENANT"
    agent["client_id"] = "env:SIGNIN_CLIENT"
    agent["user"] = "env:SIGNIN_USER"
    return agent


def accounts_named(accounts, username):
    """The saved accounts with this user name, in any letter case (all of them when username is None)."""
    found = []
    for account in accounts:
        if username is None or account["username"].lower() == username.lower():
            found.append(account)
    return found


def fake_app(happened, accounts, new_sign_in):
    """A fake MSAL app over the saved accounts. A new sign-in gives back new_sign_in."""

    def get_accounts(username=None):
        return accounts_named(accounts, username)

    def acquire_token_silent(scopes, account):
        happened["silent"].append(account["username"])
        happened["scopes"].append(scopes)
        if happened["expired"]:
            return EXPIRED
        return {"access_token": TOKEN}

    def initiate_device_flow(scopes):
        happened["device_flows"] = happened["device_flows"] + 1
        happened["scopes"].append(scopes)
        return {"user_code": "ABCD1234", "message": DEVICE_MESSAGE}

    def sign_in(scopes=None, login_hint=None):
        # Like MSAL, a sign-in that worked is saved, whichever account it was.
        if "id_token_claims" in new_sign_in:
            accounts.append({"username": new_sign_in["id_token_claims"]["preferred_username"]})
        if login_hint is not None:
            happened["browser_hints"].append(login_hint)
        return new_sign_in

    def acquire_token_by_device_flow(flow):
        return sign_in()

    def remove_account(account):
        happened["removed"].append(account["username"])
        accounts.remove(account)

    app = SimpleNamespace(get_accounts=get_accounts, acquire_token_silent=acquire_token_silent)
    app.initiate_device_flow = initiate_device_flow
    app.acquire_token_by_device_flow = acquire_token_by_device_flow
    app.acquire_token_interactive = sign_in
    app.remove_account = remove_account
    return app


def fake_msal(monkeypatch, saved, new_sign_in):
    """Use a fake MSAL. saved: user names already signed in; new_sign_in: what a new sign-in gives back.
    A test sets happened["expired"] to True when the saved sign-ins have expired."""
    happened = {"authorities": [], "silent": [], "device_flows": 0, "browser_hints": [], "removed": []}
    happened["client_ids"] = []
    happened["scopes"] = []
    happened["expired"] = False
    accounts = []
    for username in saved:
        accounts.append({"username": username})

    def make_app(client_id, authority=None, token_cache=None):
        happened["client_ids"].append(client_id)
        happened["authorities"].append(authority)
        return fake_app(happened, accounts, new_sign_in)

    def no_cache(path):
        return None

    monkeypatch.setattr(sign_in_user, "msal", SimpleNamespace(PublicClientApplication=make_app))
    monkeypatch.setattr(sign_in_user, "token_cache", no_cache)  # no file and no DPAPI in the tests
    monkeypatch.setenv("SIGNIN_TENANT", "tenant-1")
    monkeypatch.setenv("SIGNIN_CLIENT", "client-1")
    monkeypatch.setenv("SIGNIN_USER", TEST_USER)
    return happened


def working_credential(table):
    """A stand-in for sign_in_app.credential_for: its credential gives the token "token-1"."""

    def get_token(scope):
        return SimpleNamespace(token="token-1")

    return SimpleNamespace(get_token=get_token)


def refused_credential(table):
    """A stand-in for sign_in_app.credential_for: its credential is refused, as Entra ID refuses one."""

    def get_token(scope):
        raise ClientAuthenticationError("AADSTS7000215: Invalid client secret provided.\nTrace ID: made-up")

    return SimpleNamespace(get_token=get_token)


def fake_azure_sign_in(monkeypatch):
    """Every azure-identity credential (an app's, the judge's and Dataverse's) gives the token "token-1"."""
    monkeypatch.setattr(sign_in_app, "credential_for", working_credential)
