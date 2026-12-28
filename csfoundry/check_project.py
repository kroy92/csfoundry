"""Check csfoundry.toml: known settings, allowed values, env:NAME for every ID and secret, and what each sign-in
method needs. Every problem is one line of plain text: where, what is wrong, and what would fit.

This is also where the ways an agent signs in are listed: what each one needs and what it signs in with.
"""

import difflib

TOP_KEYS = ["schema", "agents", "judge", "dataverse", "limits", "privacy", "run", "judges", "content_safety"]
TOP_KEYS = TOP_KEYS + ["defaults", "triage"]
# [run] keep_going = false stops a test at its first failed check (every check and judge runs by default).
RUN_KEYS = ["keep_going"]
AGENT_KEYS = ["role", "transport", "cloud", "agent_type", "environment_id", "schema_name", "connection_url"]
AGENT_KEYS = AGENT_KEYS + ["custom_cloud", "token_endpoint", "region", "locale", "turn_timeout_s", "quiet_s", "auth"]
AGENT_KEYS = AGENT_KEYS + ["tenant_id", "client_id", "user", "authority_host", "secret", "certificate"]
AGENT_KEYS = AGENT_KEYS + ["service_connection_id", "sign_in", "sso_tenant_id", "sso_client_id", "sso_scope"]
AGENT_KEYS = AGENT_KEYS + ["sso_token", "writes_allowed"]
JUDGE_KEYS = ["endpoint", "deployment", "api_version", "reasoning_model", "auth", "api_key", "tenant_id"]
JUDGE_KEYS = JUDGE_KEYS + ["client_id", "service_connection_id", "project", "max_calls_per_run", "reasoning_effort"]
JUDGE_KEYS = JUDGE_KEYS + ["max_tokens_per_run", "timeout_s"]
DATAVERSE_KEYS = ["url", "auth", "tenant_id", "client_id", "service_connection_id"]
LIMIT_KEYS = ["max_messages_per_minute", "max_write_tests_per_run"]
PRIVACY_KEYS = ["keep_private_days", "share_chat_text", "hide_names"]

TRANSPORTS = ["agents_sdk", "directline"]
USER_NEEDS = ["tenant_id", "client_id", "user"]
# Every way an agent signs in (its auth setting): the settings it needs, and what it signs in with. user_
# methods sign in the agent's test user (sign_in_user.py), app_ methods the agent's app (sign_in_app.py), and
# directline_ methods get a Direct Line token (no sign-in).
AUTH_METHODS = {
    "user_device_code": {"needs": USER_NEEDS, "uses": "MSAL: a device code once, then the saved sign-in"},
    "user_browser": {"needs": USER_NEEDS, "uses": "MSAL: a browser window once, then the saved sign-in"},
    "user_cached": {"needs": USER_NEEDS, "uses": "MSAL: only the sign-in that csfoundry signin saved"},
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
CLOUDS = ["Prod", "FirstRelease", "Gov", "GovFR", "High", "DoD", "Mooncake", "Ex", "Rx", "Other"]
AGENT_TYPES = ["published", "prebuilt"]
# How bad a test's failure is (outcomes.py).
SEVERITIES = ["critical", "major", "minor"]
# How the judge and Dataverse sign in (sign_in_app.py). Only the judge may use an API key.
SERVICE_SIGN_IN = ["azure_cli", "managed_identity", "azure_pipelines"]
JUDGE_SIGN_IN = SERVICE_SIGN_IN + ["api_key"]

# These name an agent, a user, an address or a secret, so they must come from environment variables.
MUST_USE_ENV = ["environment_id", "schema_name", "connection_url", "token_endpoint", "tenant_id", "client_id"]
MUST_USE_ENV = MUST_USE_ENV + ["user", "secret", "certificate", "service_connection_id", "sso_tenant_id"]
MUST_USE_ENV = MUST_USE_ENV + ["sso_client_id", "sso_scope", "sso_token", "endpoint", "api_key", "project", "url"]


def did_you_mean(word, known_words):
    """Suggest the closest known word, like " (did you mean 'agents'?)", or "" if none is close."""
    close = difflib.get_close_matches(word, known_words, n=1)
    if len(close) == 0:
        return ""
    return " (did you mean '" + close[0] + "'?)"


def check_keys(where, table, known_keys, problems):
    """Add a problem for each key in table that csfoundry does not know."""
    for key in table:
        if key not in known_keys:
            problems.append(where + ": unknown setting '" + key + "'" + did_you_mean(key, known_keys))


def check_choice(where, value, choices, problems):
    """Add a problem if value is missing or not one of the allowed choices."""
    allowed = ", ".join(choices)
    if value is None:
        problems.append(where + ": missing; it must be one of: " + allowed)
    elif value not in choices:
        message = where + ": '" + str(value) + "' must be one of: " + allowed
        problems.append(message + did_you_mean(str(value), choices))


def check_env(where, table, problems):
    """IDs, addresses and secrets must be written as env:NAME. The value itself is never shown."""
    for key in MUST_USE_ENV:
        if key in table and not str(table[key]).startswith("env:"):
            problems.append(where + ": '" + key + "' must be written as env:NAME (IDs and secrets stay out of files)")


def table_at(where, data, key, problems):
    """Return data[key] if it is a table. A missing one gives an empty table; anything else is a problem."""
    value = data.get(key, {})
    if not isinstance(value, dict):
        problems.append(where + ": '" + key + "' must be a table, like [" + key + "]")
        return {}
    return value


def check_settings(settings):
    """Every problem in a project's csfoundry.toml, as a list of lines (empty when it is right)."""
    problems = []
    where = "csfoundry.toml"
    check_keys(where, settings, TOP_KEYS, problems)
    if settings.get("schema") != 1:
        problems.append(where + ": needs schema = 1")

    agents = table_at(where, settings, "agents", problems)
    if len(agents) == 0:
        problems.append(where + ": needs at least one agent, like [agents.my_agent]")
    for name in agents:
        if not isinstance(agents[name], dict):
            problems.append(where + ": agent '" + name + "' must be a table, like [agents." + name + "]")
        else:
            check_agent(where + " [agents." + name + "]", agents[name], problems)

    if "judge" in settings:
        check_judge(where + " [judge]", table_at(where, settings, "judge", problems), problems)
    if "dataverse" in settings:
        check_dataverse(where + " [dataverse]", table_at(where, settings, "dataverse", problems), problems)
    limits = table_at(where, settings, "limits", problems)
    check_keys(where + " [limits]", limits, LIMIT_KEYS, problems)
    most = limits.get("max_write_tests_per_run", 0)
    if not isinstance(most, int) or most < 0:
        problems.append(where + " [limits]: max_write_tests_per_run must be a whole number, 0 or more")
    check_privacy(where + " [privacy]", table_at(where, settings, "privacy", problems), problems)
    check_outcomes(where, settings, problems)
    run_table = table_at(where, settings, "run", problems)
    check_keys(where + " [run]", run_table, RUN_KEYS, problems)
    if not isinstance(run_table.get("keep_going", True), bool):
        problems.append(where + " [run]: keep_going must be true or false")
    return problems


def check_privacy(where, privacy, problems):
    """[privacy]: share_chat_text is true or false, and hide_names lists the environment variables whose values
    (like a test user's display name) are hidden from everything printed or saved."""
    check_keys(where, privacy, PRIVACY_KEYS, problems)
    if not isinstance(privacy.get("share_chat_text", False), bool):
        problems.append(where + ": share_chat_text must be true or false")
    names = privacy.get("hide_names", [])
    if not isinstance(names, list):
        problems.append(where + ': hide_names must be a list of variable names, like ["TEST_USER_NAME"]')


def check_outcomes(where, settings, problems):
    """[defaults] severity (critical, major or minor) and [triage] critical_phrases (a list of texts)."""
    defaults = table_at(where, settings, "defaults", problems)
    check_keys(where + " [defaults]", defaults, ["severity"], problems)
    check_choice(where + " [defaults] severity", defaults.get("severity", "major"), SEVERITIES, problems)
    triage = table_at(where, settings, "triage", problems)
    check_keys(where + " [triage]", triage, ["critical_phrases"], problems)
    if not isinstance(triage.get("critical_phrases", []), list):
        problems.append(where + ' [triage]: critical_phrases must be a list, like ["even though", "should have"]')


def check_agent(where, agent, problems):
    """Check one agent: its settings, its channel, and what its sign-in method needs."""
    check_keys(where, agent, AGENT_KEYS, problems)
    check_choice(where + " transport", agent.get("transport"), TRANSPORTS, problems)
    check_choice(where + " auth", agent.get("auth"), list(AUTH_METHODS), problems)
    check_choice(where + " cloud", agent.get("cloud", "Prod"), CLOUDS, problems)
    check_choice(where + " agent_type", agent.get("agent_type", "published"), AGENT_TYPES, problems)
    if agent.get("cloud") == "Other" and "custom_cloud" not in agent:
        problems.append(where + ': cloud = "Other" needs custom_cloud, the host of its Power Platform API')
    if "sign_in" in agent:
        check_choice(where + " sign_in", agent["sign_in"], list(SIGN_IN), problems)
    if not isinstance(agent.get("writes_allowed", False), bool):
        problems.append(where + ": writes_allowed must be true or false")
    check_env(where, agent, problems)
    check_sign_in(where, agent, problems)
    check_channel(where, agent, problems)


def check_sign_in(where, agent, problems):
    """The settings a sign-in method and a sign_in need, and a known sign-in host for a user's sign-in."""
    method = str(agent.get("auth"))
    if method in AUTH_METHODS:
        for key in AUTH_METHODS[method]["needs"]:
            if key not in agent:
                problems.append(where + ": " + method + " needs " + key)
    mode = agent.get("sign_in")
    if mode in SIGN_IN:
        for key in SIGN_IN[mode]["needs"]:
            if key not in agent:
                problems.append(where + ": sign_in " + mode + " needs " + key)
    # csfoundry knows the sign-in host of the main clouds; for the others the project has to give it.
    cloud = agent.get("cloud", "Prod")
    signs_in_user = method.startswith("user_") or mode == "sso"
    if signs_in_user and cloud not in SIGN_IN_HOSTS and "authority_host" not in agent:
        problems.append(where + ": cloud " + cloud + " needs authority_host, the host users sign in at")


def check_channel(where, agent, problems):
    """The channel and the sign-in method must match, and each channel needs its address."""
    method = str(agent.get("auth"))
    transport = agent.get("transport")
    if transport == "directline" and not method.startswith("directline_"):
        problems.append(where + ": transport directline needs auth directline_token_endpoint or directline_secret")
    if transport == "agents_sdk" and method.startswith("directline_"):
        problems.append(where + ": auth " + method + ' needs transport = "directline"')
    if method == "directline_token_endpoint" and "token_endpoint" not in agent:
        problems.append(where + ": auth directline_token_endpoint needs token_endpoint")
    # The region is found from the token endpoint's address, so a secret alone can't find it.
    if agent.get("region") == "auto" and "token_endpoint" not in agent:
        problems.append(where + ': region = "auto" needs token_endpoint')
    has_ids = "environment_id" in agent and "schema_name" in agent
    if transport == "agents_sdk" and "connection_url" not in agent and not has_ids:
        problems.append(where + ": the Agents SDK needs connection_url, or environment_id and schema_name")
    # After a token is posted the agent's answer is read without sending anything, and only Direct Line can
    # do that.
    if agent.get("sign_in") == "token_post" and transport != "directline":
        problems.append(where + ': sign_in = "token_post" needs transport = "directline"')


def check_judge(where, judge, problems):
    """The judge: its model's address and deployment, and a sign-in with what it needs."""
    check_keys(where, judge, JUDGE_KEYS, problems)
    for key in ["endpoint", "deployment"]:
        if key not in judge:
            problems.append(where + ": needs " + key)
    check_choice(where + " auth", judge.get("auth", "azure_cli"), JUDGE_SIGN_IN, problems)
    check_env(where, judge, problems)
    check_service_sign_in(where, judge, problems)
    for key in ["max_calls_per_run", "max_tokens_per_run"]:
        most = judge.get(key, 1)
        if not isinstance(most, int) or most < 1:
            problems.append(where + ": " + key + " must be a whole number, 1 or more")
    timeout = judge.get("timeout_s", 1)
    if not isinstance(timeout, (int, float)) or timeout <= 0:
        problems.append(where + ": timeout_s must be a number of seconds above 0, like timeout_s = 120")


def check_dataverse(where, dataverse, problems):
    """Dataverse, read only: its address and a sign-in with what it needs."""
    check_keys(where, dataverse, DATAVERSE_KEYS, problems)
    if "url" not in dataverse:
        problems.append(where + ": needs url, like https://org1234.crm.dynamics.com")
    check_choice(where + " auth", dataverse.get("auth", "azure_cli"), SERVICE_SIGN_IN, problems)
    check_env(where, dataverse, problems)
    check_service_sign_in(where, dataverse, problems)


def check_service_sign_in(where, table, problems):
    """azure_pipelines needs its service connection's ids; api_key needs the key."""
    auth = table.get("auth", "azure_cli")
    if auth == "azure_pipelines":
        for key in ["tenant_id", "client_id", "service_connection_id"]:
            if key not in table:
                problems.append(where + ": auth azure_pipelines needs " + key)
    if auth == "api_key" and "api_key" not in table:
        problems.append(where + ": auth api_key needs api_key")
