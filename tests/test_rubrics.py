"""Your own judges' settings: rubrics.toml (rubrics.py), the checks of it and of the named judges and Content
Safety (check_judges.py), and how each judge model is made and signed in (judge_models.py). Made-up clients stand
in for openai's and anthropic's, so nothing is called."""

from pathlib import Path
from types import SimpleNamespace

import anthropic
import openai

import csfoundryevals
from csfoundryevals import check_judges, judge_models, rubrics, sign_in_app

TEMPLATE = Path(csfoundryevals.__file__).parent / "templates" / "project"
JUDGE = {"endpoint": "env:JUDGE_ENDPOINT", "deployment": "gpt-4.1-mini"}


def test_a_projects_rubrics_are_read_with_their_defaults(tmp_path):
    assert rubrics.read_rubrics(tmp_path) == ({}, "")
    (tmp_path / "rubrics.toml").write_text("schema = 1\npass_mark = 0.8\n[metric.flow]\nsteps = ['Greets.']\n")
    data, problem = rubrics.read_rubrics(tmp_path)
    assert problem == ""
    flow = rubrics.metric(data, "flow")
    assert flow["kind"] == "steps"
    assert flow["reads"] == ["question", "reply"]
    assert flow["pass_mark"] == 0.8
    assert flow["judge"] == ""
    assert rubrics.metric(data, "relevance") is None
    (tmp_path / "rubrics.toml").write_text("schema = 1\n[metric.flow\n")
    assert rubrics.read_rubrics(tmp_path)[1].startswith("rubrics.toml is not valid TOML: ")


def test_the_ready_made_rubrics_pass_their_checks():
    data, problem = rubrics.read_rubrics(TEMPLATE)
    assert problem == ""
    assert check_judges.problems_of({"judge": JUDGE}, data) == []
    for name in ["answer_quality", "meaning_match", "language", "tone", "scope", "conversation_completeness"]:
        assert rubrics.metric(data, name) is not None
    for name in ["knowledge_retention", "topic_adherence", "role_adherence", "goal_accuracy"]:
        assert rubrics.metric(data, name) is not None
    assert rubrics.metric(data, "citation_faithfulness")["reads"] == ["reply", "sources"]
    assert rubrics.metric(data, "tool_use")["reads"] == ["question", "tools", "reply"]
    # scope's labels pass or fail, like Copilot Studio's Custom test method; tone's plain labels don't.
    assert rubrics.passing_labels(rubrics.metric(data, "scope")) == ["answered", "declined"]
    assert rubrics.passing_labels(rubrics.metric(data, "tone")) is None


def test_mistakes_in_labels_that_pass_or_fail_say_what_to_change():
    data = {"schema": 1, "metric": {}}
    # Plain labels are checked as they always were: not at all.
    data["metric"]["tone"] = {"kind": "answer", "steps": ["Pick one."], "labels": ["polite", "rude"]}
    data["metric"]["scope"] = {"kind": "steps", "reads": ["reply", "expected"], "steps": ["Decide."]}
    data["metric"]["scope"]["labels"] = [{"name": "Answered", "pass": "yes"}]
    data["metric"]["scope"]["labels"].append({"name": "answered", "colour": "red", "pass": False})
    data["metric"]["mixed"] = {"kind": "answer", "steps": ["Decide."], "labels": ["polite", {"name": "rude"}]}
    data["metric"]["alone"] = {"kind": "answer", "steps": ["Decide."], "labels": [{"name": " ", "pass": True}]}
    example = '{ name = "declined", description = "The reply politely says it can\'t help.", pass = true }'
    assert check_judges.problems_of({"judge": JUDGE}, data) == [
        'rubrics.toml [metric.scope]: only a rubric of kind = "answer" has labels that pass or fail',
        "rubrics.toml [metric.scope]: its labels say which ones pass, so it can't read expected (the judge would "
        "see it)",
        "rubrics.toml [metric.scope] label 'Answered': needs pass = true or pass = false",
        "rubrics.toml [metric.scope] label: unknown setting 'colour'",
        "rubrics.toml [metric.scope]: the label 'answered' is there twice",
        "rubrics.toml [metric.scope]: no label has pass = true, so nothing could pass",
        "rubrics.toml [metric.mixed]: write every label as text, or every label as a table, like " + example,
        "rubrics.toml [metric.alone]: each label needs a name, like " + example,
        "rubrics.toml [metric.alone]: needs at least two labels, so the judge has a choice",
    ]


def test_mistakes_in_rubrics_and_judges_say_what_to_change():
    data = {"schema": 1, "pass_mark": 1.5, "metric": {}}
    data["metric"]["relevance"] = {"steps": ["x"]}
    data["metric"]["flow"] = {"kind": "story", "reads": ["chats"], "judge": "claud"}
    data["metric"]["safe"] = {"kind": "content_safety", "categories": ["Rudeness"], "max_severity": 9}
    settings = {"judge": JUDGE, "judges": {"claude": {"provider": "foundry_claud", "endpoint": "https://x"}}}
    settings["judges"]["claude"]["reasoning_effort"] = "max"
    problems = check_judges.problems_of(settings, data)
    assert problems == [
        "csfoundryevals.toml [judges.claude]: 'endpoint' must be written as env:NAME "
        "(IDs and secrets stay out of files)",
        "csfoundryevals.toml [judges.claude] provider: 'foundry_claud' must be one of: azure_openai, foundry_gpt, "
        "foundry_claude (did you mean 'foundry_claude'?)",
        "csfoundryevals.toml [judges.claude]: needs deployment, the model's deployment name",
        "csfoundryevals.toml [judges.claude] reasoning_effort: 'max' must be one of: minimal, low, medium, high",
        "rubrics.toml: pass_mark must be more than 0 and at most 1, like 0.75",
        "rubrics.toml [metric.relevance]: relevance is a built-in judge's name, so give this rubric another one",
        "rubrics.toml [metric.flow] kind: 'story' must be one of: steps, answer, content_safety",
        "rubrics.toml [metric.flow]: needs steps, the list of steps its judge follows",
        "rubrics.toml [metric.flow]: reads has no 'chats' (did you mean 'chat'?)",
        "rubrics.toml [metric.flow]: csfoundryevals.toml has no [judges.claud] (did you mean 'claude'?)",
        "rubrics.toml [metric.safe]: needs a [content_safety] table in csfoundryevals.toml, "
        "with the service's endpoint",
        "rubrics.toml [metric.safe]: categories has no 'Rudeness'",
        "rubrics.toml [metric.safe]: max_severity must be a whole number from 0 to 6",
    ]


MADE = []


def made_up_client(**options):
    """A made-up openai or anthropic client: it keeps how it was made, and answers with a canned response."""
    MADE.append(options)
    usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5, input_tokens=11, output_tokens=6)
    message = SimpleNamespace(content='{"score": 9, "reason": "Fine."}')
    reply = SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)
    text = SimpleNamespace(type="text", text='{"answer": "English", "reason": "Fine."}')
    claude = SimpleNamespace(content=[text], usage=usage)
    return SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=answer_with(reply))),
        messages=SimpleNamespace(create=answer_with(claude)),
    )


def answer_with(response):
    """A made-up create(): it keeps what it was asked, and gives back the response."""

    def create(**options):
        MADE.append(options)
        return response

    return create


def made_up_credential(table):
    return "made-up credential"


def made_up_tokens(credential, scope):
    return "tokens for " + scope


def test_each_kind_of_judge_model_is_made_and_signed_in(monkeypatch):
    MADE.clear()
    monkeypatch.setattr(openai, "AzureOpenAI", made_up_client)
    monkeypatch.setattr(openai, "OpenAI", made_up_client)
    monkeypatch.setattr(anthropic, "AnthropicFoundry", made_up_client)
    monkeypatch.setattr(sign_in_app, "credential_for", made_up_credential)
    monkeypatch.setattr(judge_models, "get_bearer_token_provider", made_up_tokens)
    monkeypatch.setenv("JUDGE_ENDPOINT", "https://judge.example.com/")
    monkeypatch.setenv("JUDGE_KEY", "made-up-key")
    assert judge_models.ask(JUDGE, "Judge it.", "The chat.") == (
        '{"score": 9, "reason": "Fine."}',
        {"prompt_tokens": 10, "completion_tokens": 5},
    )
    keyed = dict(JUDGE, auth="api_key", api_key="env:JUDGE_KEY", provider="foundry_gpt", reasoning_effort="low")
    # timeout_s: how long one call may take.
    keyed["timeout_s"] = 30
    judge_models.ask(keyed, "Judge it.", "The chat.")
    claude = {"provider": "foundry_claude", "endpoint": "env:JUDGE_ENDPOINT", "deployment": "claude", "timeout_s": 45}
    assert judge_models.ask(claude, "Judge it.", "The chat.")[0] == '{"answer": "English", "reason": "Fine."}'
    cognitive = "tokens for https://cognitiveservices.azure.com/.default"
    asked = [{"role": "system", "content": "Judge it."}, {"role": "user", "content": "The chat."}]
    assert MADE == [
        {
            "azure_endpoint": "https://judge.example.com",
            "api_version": "2025-04-01-preview",
            "azure_ad_token_provider": cognitive,
        },
        {"model": "gpt-4.1-mini", "response_format": {"type": "json_object"}, "messages": asked},
        {"base_url": "https://judge.example.com/openai/v1/", "api_key": "made-up-key"},
        {
            "model": "gpt-4.1-mini",
            "response_format": {"type": "json_object"},
            "messages": asked,
            "reasoning_effort": "low",
            "timeout": 30,
        },
        {
            "base_url": "https://judge.example.com/anthropic",
            "azure_ad_token_provider": "tokens for https://ai.azure.com/.default",
        },
        {"model": "claude", "max_tokens": 4000, "system": "Judge it.", "messages": [asked[1]], "timeout": 45},
    ]
