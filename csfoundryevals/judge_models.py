"""The judge models that answer your own rubric judges (rubric_judges.py): the [judge] table in csfoundryevals.toml (an
Azure OpenAI deployment), or a named judge in a [judges.<name>] table, which can also be a GPT or Claude model on
an Azure AI Foundry resource. A rubric picks one with judge = "<name>".

    [judges.claude]
    provider = "foundry_claude"      # azure_openai (the default), foundry_gpt or foundry_claude
    endpoint = "env:FOUNDRY_RESOURCE_ENDPOINT"
    deployment = "<the model's deployment name>"
    auth = "azure_cli"               # or managed_identity, azure_pipelines, or api_key with api_key = "env:..."
    reasoning_effort = "high"        # for a GPT reasoning model: low, medium or high

The SDK's own judges can't use these: its evaluators take only an Azure OpenAI or OpenAI model.
"""

from azure.identity import get_bearer_token_provider

from csfoundryevals import project, sign_in_app

PROVIDERS = ["azure_openai", "foundry_gpt", "foundry_claude"]
EFFORTS = ["minimal", "low", "medium", "high"]
COGNITIVE_SERVICES_SCOPE = "https://cognitiveservices.azure.com/.default"
FOUNDRY_SCOPE = "https://ai.azure.com/.default"
# The Azure OpenAI API version when the table names none: one that answers in JSON and has reasoning models.
API_VERSION = "2025-04-01-preview"
# The longest answer a judge may write, in tokens: a form with a reason for each step fits easily.
MAX_ANSWER_TOKENS = 4000


def table_of(settings, name):
    """The settings of the judge called name: "" is the [judge] table."""
    if name == "":
        return settings["judge"]
    return settings["judges"][name]


def ask(table, system, user):
    """Ask a judge model. The system text says how to judge; the user text holds what to judge. Gives back (its
    answer, {"prompt_tokens": ..., "completion_tokens": ...})."""
    if table.get("provider", "azure_openai") == "foundry_claude":
        return ask_claude(table, system, user)
    return ask_gpt(table, system, user)


def token_provider(table, scope):
    """A function that gives a fresh Entra ID token for the judge's sign-in, whenever the client needs one."""
    return get_bearer_token_provider(sign_in_app.credential_for(table), scope)


def gpt_client(table):
    """An OpenAI client for a GPT judge: Azure OpenAI, or a Foundry resource's OpenAI route (foundry_gpt)."""
    # openai is imported only when a run calls a judge, like the SDK's evaluators.
    import openai

    endpoint = project.get_value(table["endpoint"]).rstrip("/")
    version = table.get("api_version", API_VERSION)
    on_foundry = table.get("provider", "azure_openai") == "foundry_gpt"
    if table.get("auth", "azure_cli") == "api_key":
        key = project.get_secret(table["api_key"])
        if on_foundry:
            return openai.OpenAI(base_url=endpoint + "/openai/v1/", api_key=key)
        return openai.AzureOpenAI(azure_endpoint=endpoint, api_version=version, api_key=key)
    if on_foundry:
        # Given a function as its key, the OpenAI client asks it for a fresh token whenever it needs one.
        return openai.OpenAI(base_url=endpoint + "/openai/v1/", api_key=token_provider(table, FOUNDRY_SCOPE))
    provider = token_provider(table, COGNITIVE_SERVICES_SCOPE)
    return openai.AzureOpenAI(azure_endpoint=endpoint, api_version=version, azure_ad_token_provider=provider)


def ask_gpt(table, system, user):
    """Ask a GPT model for an answer in JSON."""
    options = {"model": table["deployment"], "response_format": {"type": "json_object"}}
    options["messages"] = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    if table.get("reasoning_effort"):
        options["reasoning_effort"] = table["reasoning_effort"]
    # timeout_s: how long one call may take (the client's own default is 10 minutes).
    if table.get("timeout_s"):
        options["timeout"] = table["timeout_s"]
    response = gpt_client(table).chat.completions.create(**options)
    usage = {"prompt_tokens": response.usage.prompt_tokens, "completion_tokens": response.usage.completion_tokens}
    answer = response.choices[0].message.content
    if answer is None:
        answer = ""
    return answer, usage


def ask_claude(table, system, user):
    """Ask a Claude model on an Azure AI Foundry resource."""
    # anthropic is imported only when a run calls a Claude judge.
    import anthropic

    url = project.get_value(table["endpoint"]).rstrip("/") + "/anthropic"
    if table.get("auth", "azure_cli") == "api_key":
        client = anthropic.AnthropicFoundry(base_url=url, api_key=project.get_secret(table["api_key"]))
    else:
        client = anthropic.AnthropicFoundry(base_url=url, azure_ad_token_provider=token_provider(table, FOUNDRY_SCOPE))
    options = {"model": table["deployment"], "max_tokens": MAX_ANSWER_TOKENS, "system": system}
    options["messages"] = [{"role": "user", "content": user}]
    if table.get("timeout_s"):
        options["timeout"] = table["timeout_s"]
    response = client.messages.create(**options)
    text = ""
    for part in response.content:
        if part.type == "text":
            text = text + part.text
    usage = {"prompt_tokens": response.usage.input_tokens, "completion_tokens": response.usage.output_tokens}
    return text, usage
