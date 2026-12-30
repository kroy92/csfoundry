"""Every way an agent signs in (its auth setting): the settings each one needs, and what it signs in with. user_
methods sign in the agent's test user (sign_in_user.py), app_ methods the agent's app (sign_in_app.py), and
directline_ methods get a Direct Line token (no sign-in). Also the ways a sign-in card can be answered
(sign_in_cards.py), and the sign-in host of each cloud. check_project.py checks a project's settings against them.
"""

USER_NEEDS = ["tenant_id", "client_id", "user"]
AUTH_METHODS = {
    "user_device_code": {"needs": USER_NEEDS, "uses": "MSAL: a device code once, then the saved sign-in"},
    "user_browser": {"needs": USER_NEEDS, "uses": "MSAL: a browser window once, then the saved sign-in"},
    "user_cached": {"needs": USER_NEEDS, "uses": "MSAL: only the sign-in that csfoundryevals signin saved"},
    "app_secret": {
        "needs": ["tenant_id", "client_id", "secret"],
        "uses": "azure-identity ClientSecretCredential",
    },
    "app_certificate": {
        "needs": ["tenant_id", "client_id", "certificate"],
        "uses": "azure-identity CertificateCredential",
    },
    "app_managed_identity": {"needs": [], "uses": "azure-identity ManagedIdentityCredential"},
    "app_workload_identity": {
        "needs": ["tenant_id", "client_id"],
        "uses": "azure-identity WorkloadIdentityCredential",
    },
    "app_azure_pipelines": {
        "needs": ["tenant_id", "client_id", "service_connection_id"],
        "uses": "azure-identity AzurePipelinesCredential",
    },
    "directline_token_endpoint": {"needs": [], "uses": "a Direct Line token from the agent's token endpoint"},
    "directline_secret": {
        "needs": ["secret"],
        "uses": "a Direct Line token made from the Direct Line secret",
    },
}
# Every way the agent's sign-in cards can be answered (its sign_in setting, sign_in_cards.py).
SIGN_IN = {
    "sso": {
        "needs": ["sso_tenant_id", "sso_client_id", "sso_scope", "user"],
        "uses": "SSO token exchange with the test user's saved sign-in",
    },
    "token_post": {
        "needs": ["sso_token"],
        "uses": "the token in sso_token, posted to the card's secure address",
    },
    "manual": {"needs": [], "uses": "a person signs in and types the validation code (never unattended)"},
}
# The Microsoft Entra ID sign-in host of each cloud. GCC ("Gov") signs in worldwide; GCC High and DoD do not.
SIGN_IN_HOSTS = {
    "Prod": "login.microsoftonline.com",
    "FirstRelease": "login.microsoftonline.com",
    "Gov": "login.microsoftonline.com",
    "High": "login.microsoftonline.us",
    "DoD": "login.microsoftonline.us",
    "Mooncake": "login.partner.microsoftonline.cn",
}
