"""Tests for checking csfoundryevals.toml: each mistake gives one plain line that says where and what fits."""

from csfoundryevals.check_project import check_settings
from csfoundryevals.sign_in_methods import AUTH_METHODS


def good_settings():
    """A project with a Direct Line agent, an Agents SDK agent with sign-in cards, a judge and Dataverse."""
    return {
        "schema": 1,
        "agents": {
            "policy": {
                "transport": "directline",
                "token_endpoint": "env:POLICY_TOKEN_ENDPOINT",
                "region": "auto",
                "auth": "directline_token_endpoint",
            },
            "orders": {
                "transport": "agents_sdk",
                "environment_id": "env:ORDERS_ENVIRONMENT_ID",
                "schema_name": "env:ORDERS_SCHEMA_NAME",
                "auth": "user_device_code",
                "tenant_id": "env:ORDERS_TENANT_ID",
                "client_id": "env:ORDERS_CLIENT_ID",
                "user": "env:ORDERS_TEST_USER",
                "sign_in": "sso",
                "sso_tenant_id": "env:ORDERS_TENANT_ID",
                "sso_client_id": "env:ORDERS_SSO_CLIENT_ID",
                "sso_scope": "env:ORDERS_SSO_SCOPE",
            },
        },
        "judge": {"endpoint": "env:JUDGE_ENDPOINT", "deployment": "gpt-4.1-mini", "auth": "azure_cli"},
        "dataverse": {"url": "env:DATAVERSE_URL"},
        "limits": {"max_messages_per_minute": 8},
        "privacy": {"keep_private_days": 30},
    }


def test_a_good_project_has_no_problems():
    assert check_settings(good_settings()) == []


def test_unknown_settings_get_a_suggestion():
    settings = good_settings()
    settings["agent"] = {}
    settings["agents"]["policy"]["tokenendpoint"] = "env:X"
    problems = check_settings(settings)
    assert "csfoundryevals.toml: unknown setting 'agent' (did you mean 'agents'?)" in problems
    expected = "csfoundryevals.toml [agents.policy]: unknown setting 'tokenendpoint' (did you mean 'token_endpoint'?)"
    assert expected in problems


def test_ids_and_secrets_must_be_env_names_and_the_value_is_never_shown():
    settings = good_settings()
    settings["agents"]["orders"]["client_id"] = "11111111-2222-3333-4444-555555555555"
    problems = check_settings(settings)
    assert "csfoundryevals.toml [agents.orders]: 'client_id' must be written as env:NAME" in problems[0]
    assert "11111111" not in problems[0]


def test_each_method_needs_its_settings():
    settings = good_settings()
    del settings["agents"]["orders"]["user"]
    problems = check_settings(settings)
    assert "csfoundryevals.toml [agents.orders]: user_device_code needs user" in problems
    assert "csfoundryevals.toml [agents.orders]: sign_in sso needs user" in problems


def test_the_channel_must_fit_the_method():
    settings = good_settings()
    settings["agents"]["policy"]["auth"] = "user_cached"
    settings["agents"]["orders"]["sign_in"] = "token_post"
    settings["agents"]["orders"]["sso_token"] = "env:ORDERS_TOKEN"
    del settings["agents"]["orders"]["schema_name"]
    problems = check_settings(settings)
    text = "\n".join(problems)
    assert "transport directline needs auth directline_token_endpoint or directline_secret" in text
    assert "the Agents SDK needs connection_url, or environment_id and schema_name" in text
    assert 'sign_in = "token_post" needs transport = "directline"' in text


def test_wrong_choices_say_what_fits():
    settings = good_settings()
    settings["agents"]["policy"]["transport"] = "direct_line"
    settings["judge"]["auth"] = "az"
    problems = check_settings(settings)
    assert any("transport: 'direct_line' must be one of: agents_sdk, directline" in p for p in problems)
    assert any("[judge] auth: 'az' must be one of: azure_cli" in p for p in problems)


def test_the_judge_and_dataverse_need_their_address():
    settings = good_settings()
    del settings["judge"]["deployment"]
    settings["judge"]["auth"] = "azure_pipelines"
    settings["judge"]["max_calls_per_run"] = 0
    settings["dataverse"] = {"url": "https://org.crm.dynamics.com"}
    problems = check_settings(settings)
    assert "csfoundryevals.toml [judge]: needs deployment" in problems
    assert "csfoundryevals.toml [judge]: auth azure_pipelines needs service_connection_id" in problems
    assert "csfoundryevals.toml [judge]: max_calls_per_run must be a whole number, 1 or more" in problems
    assert any("[dataverse]: 'url' must be written as env:NAME" in p for p in problems)


def test_limits_and_privacy_settings_need_the_right_kind_of_value():
    settings = good_settings()
    settings["judge"]["max_tokens_per_run"] = 0
    settings["judge"]["timeout_s"] = "soon"
    settings["privacy"] = {"share_chat_text": "yes", "hide_names": "TEST_USER_NAME"}
    problems = check_settings(settings)
    assert "csfoundryevals.toml [judge]: max_tokens_per_run must be a whole number, 1 or more" in problems
    assert (
        "csfoundryevals.toml [judge]: timeout_s must be a number of seconds above 0, like timeout_s = 120" in problems
    )
    assert "csfoundryevals.toml [privacy]: share_chat_text must be true or false" in problems
    assert (
        'csfoundryevals.toml [privacy]: hide_names must be a list of variable names, like ["TEST_USER_NAME"]'
        in problems
    )
    settings["judge"]["max_tokens_per_run"] = 50000
    settings["judge"]["timeout_s"] = 120
    settings["privacy"] = {"share_chat_text": True, "hide_names": ["TEST_USER_NAME"]}
    assert check_settings(settings) == []


def test_tests_that_write_need_a_whole_number_and_a_yes_or_no():
    settings = good_settings()
    settings["agents"]["policy"]["writes_allowed"] = "yes"
    settings["limits"] = {"max_write_tests_per_run": -1}
    problems = check_settings(settings)
    assert "csfoundryevals.toml [agents.policy]: writes_allowed must be true or false" in problems
    assert "csfoundryevals.toml [limits]: max_write_tests_per_run must be a whole number, 0 or more" in problems
    settings["agents"]["policy"]["writes_allowed"] = True
    settings["limits"] = {"max_write_tests_per_run": 2}
    assert check_settings(settings) == []


def test_an_empty_project_needs_an_agent_and_a_schema():
    assert check_settings({}) == [
        "csfoundryevals.toml: needs schema = 1",
        "csfoundryevals.toml: needs at least one agent, like [agents.my_agent]",
    ]


def test_every_method_is_listed_with_what_it_uses():
    assert len(AUTH_METHODS) == 10
    for method in AUTH_METHODS:
        assert AUTH_METHODS[method]["uses"] != ""
