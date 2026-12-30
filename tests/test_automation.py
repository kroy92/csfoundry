"""Running without a person: csfoundryevals new --pipelines (cli.py), Copilot Studio's own evaluation
(builtin_eval.py), and the generative answers' outcome from Application Insights (app_insights.py). Made-up
services answer, so nothing is called."""

import json
from types import SimpleNamespace

import pytest
from chat_fakes import fake_agent, message, new_run
from sign_in_fakes import fake_azure_sign_in

import csfoundryevals as cf
from csfoundryevals import app_insights, builtin_eval, cli, recordings, run, sign_in_user
from csfoundryevals.check_project import check_settings

SETTINGS = {"schema": 1, "agents": {"helper": {"transport": "directline", "auth": "directline_token_endpoint"}}}
SETTINGS["agents"]["helper"]["token_endpoint"] = "env:HELPER_TOKEN"
SETTINGS["app_insights"] = {"app_id": "env:INSIGHTS_APP_ID"}
# What Copilot Studio logs for a generative answer the content filter stopped.
FILTERED = {"timestamp": "2026-12-23T10:15:30Z", "result": "Filtered by content moderation", "message": "..."}


def test_a_new_project_can_get_its_pipeline(tmp_path):
    folder = tmp_path / "agent-tests"
    assert cli.main(["new", str(folder), "--pipelines"]) == 0
    text = (folder / "azure-pipelines.yml").read_text(encoding="utf-8")
    # Each variable the project uses is named in the live steps, for the preflight and for the run.
    assert text.count("                    AGENT_TOKEN_ENDPOINT: $(AGENT_TOKEN_ENDPOINT)") == 2
    assert text.count("                    JUDGE_ENDPOINT: $(JUDGE_ENDPOINT)") == 2
    assert "{variables}" not in text
    assert "testResultsFiles: $(project)/runs/*/share/junit.xml" in text
    assert 'contents: "*/share/**"' in text and "private" not in text.split("contents:")[1].split("\n")[0]
    assert cli.main(["new", str(tmp_path / "other"), "--fast"]) == 2


def fake_evaluation_api(monkeypatch, answers):
    """The evaluation API answers each request with the next planned answer. Gives back what it was asked."""
    asked = []
    planned = list(answers)

    def request(method, address, headers, json, timeout):
        asked.append([method, address.split("/makerevaluation/")[1], json])
        answer = planned.pop(0)
        return SimpleNamespace(status_code=200, text="{}", json=json_giving(answer))

    monkeypatch.setattr(builtin_eval.requests, "request", request)
    monkeypatch.setattr(builtin_eval.time, "sleep", asked.append)
    return asked


def json_giving(answer):
    """A json() that gives back answer."""

    def read_json():
        return answer

    return read_json


def made_up_token(agent, scope, may_ask):
    return "maker-token"


def test_the_builtin_evaluation_runs_a_test_set_and_makes_a_run(tmp_path, monkeypatch):
    settings = json.loads(json.dumps(SETTINGS))
    table = {"environment_id": "env:ENVIRONMENT", "bot_id": "env:BOT", "tenant_id": "env:TENANT"}
    table["client_id"] = "env:EVAL_CLIENT"
    table["user"] = "env:MAKER"
    settings["agents"]["helper"]["builtin_eval"] = table
    assert check_settings(settings) == []
    for name in ["ENVIRONMENT", "BOT", "TENANT", "EVAL_CLIENT", "MAKER"]:
        monkeypatch.setenv(name, "made-up-" + name.lower())
    monkeypatch.setattr(sign_in_user, "get_token", made_up_token)
    passed = {"type": "GeneralQuality", "result": {"status": "Pass", "aiResultReason": "Clear.", "data": {}}}
    failed = {"type": "CompareMeaning", "result": {"status": "Fail", "data": {"score": 40}}}
    broken = {"type": "GeneralQuality", "result": {"status": "Error", "errorReason": "SystemError"}}
    finished = {"state": "Completed", "testCasesResults": [{"testCaseId": "case-1", "metricsResults": [passed]}]}
    finished["testCasesResults"].append({"testCaseId": "case-2", "metricsResults": [passed, failed]})
    finished["testCasesResults"].append({"testCaseId": "case-3", "metricsResults": [broken]})
    testsets = {"value": [{"displayName": "smoke", "id": "set-1"}]}
    asked = fake_evaluation_api(monkeypatch, [testsets, {"runId": "run-1"}, {"state": "Running"}, finished])
    monkeypatch.setenv("CSFOUNDRYEVALS_LIVE", "1")
    (tmp_path / "csfoundryevals.toml").write_text("schema = 1\n", encoding="utf-8")
    words = ["--agent", "helper", "--testset", "smoke", "--live"]
    code = builtin_eval.from_options(tmp_path, settings, words)
    # A method's Error is a service problem (4), which is fixed before the agent's failure (1).
    assert code == 4
    assert asked[0] == ["GET", "testsets?api-version=2024-10-01", None]
    assert asked[1][1] == "testsets/set-1/run?api-version=2024-10-01"
    assert asked[1][2]["runOnPublishedBot"] is False
    assert asked[2] == 20 and asked[3][1] == "testruns/run-1?api-version=2024-10-01"
    run_folder = sorted(path for path in (tmp_path / "runs").iterdir() if path.is_dir())[0]
    results = json.loads((run_folder / "share" / "results.json").read_text(encoding="utf-8"))
    assert [result["result"] for result in results] == ["passed", "failed", "stopped"]
    assert results[1]["test"] == "builtin-eval::Q2"
    assert results[1]["checks"][1] == {
        "check": "builtin CompareMeaning",
        "result": "fail",
        "reason": "score 40",
        "critical": True,
    }
    assert "error SystemError" in results[2]["reason"]
    assert (tmp_path / "runs" / "trend.csv").is_file()
    # Without --live (and CSFOUNDRYEVALS_LIVE=1) nothing runs; a test set that isn't there is named.
    assert builtin_eval.from_options(tmp_path, settings, ["--agent", "helper", "--testset", "smoke"]) == 2
    fake_evaluation_api(monkeypatch, [testsets])
    assert builtin_eval.from_options(tmp_path, settings, ["--agent", "helper", "--testset", "nightly", "--live"]) == 2


def test_a_builtin_evaluation_that_proves_nothing_never_passes(tmp_path, monkeypatch):
    settings = json.loads(json.dumps(SETTINGS))
    table = {"environment_id": "env:ENVIRONMENT", "bot_id": "env:BOT", "tenant_id": "env:TENANT"}
    table["client_id"] = "env:EVAL_CLIENT"
    table["user"] = "env:MAKER"
    settings["agents"]["helper"]["builtin_eval"] = table
    for name in ["ENVIRONMENT", "BOT", "TENANT", "EVAL_CLIENT", "MAKER"]:
        monkeypatch.setenv(name, "made-up-" + name.lower())
    monkeypatch.setattr(sign_in_user, "get_token", made_up_token)
    monkeypatch.setenv("CSFOUNDRYEVALS_LIVE", "1")
    (tmp_path / "csfoundryevals.toml").write_text("schema = 1\n", encoding="utf-8")
    testsets = {"value": [{"displayName": "smoke", "id": "set-1"}]}
    words = ["--agent", "helper", "--testset", "smoke", "--live"]
    # A run that failed or was cancelled gives no results: a service problem (4), not a pass.
    for state in ["Failed", "Cancelled"]:
        fake_evaluation_api(monkeypatch, [testsets, {"runId": "run-1"}, {"state": state}])
        assert builtin_eval.from_options(tmp_path, settings, words) == 4
    # So does a completed run without results, and a test case that got no method's result.
    fake_evaluation_api(monkeypatch, [testsets, {"runId": "run-1"}, {"state": "Completed", "testCasesResults": []}])
    assert builtin_eval.from_options(tmp_path, settings, words) == 4
    finished = {"state": "Completed", "testCasesResults": [{"testCaseId": "case-1", "metricsResults": []}]}
    assert builtin_eval.results_of(finished, {})[0]["result"] == "stopped"


def test_a_test_set_csv_is_made_from_the_recorded_one_message_chats(tmp_path):
    first = {"agent": "helper", "seed": 1, "turns": [{"note": "", "sent": None, "replies": []}]}
    first["turns"].append({"note": "", "sent": {"type": "message", "text": 'Is it "free"?'}, "replies": []})
    second = {"agent": "helper", "seed": 2, "turns": list(first["turns"]) + list(first["turns"][1:])}
    other = {"agent": "other", "seed": 3, "turns": first["turns"]}
    # A message with a file can't be a test set's row: the row has no place for the file.
    attached = {"name": "file-a.txt", "contentType": "text/plain", "size": 15, "sha256": "made-up"}
    with_file = {"agent": "helper", "seed": 4, "turns": [first["turns"][0]]}
    with_file["turns"].append(
        {"note": "", "sent": {"type": "message", "text": "Is this one free?", "attachments": [attached]}, "replies": []}
    )
    path = tmp_path / "recordings" / "test_helper" / "test_free.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"chats": [first, second, other, first, with_file]}), encoding="utf-8")
    assert builtin_eval.testset_text(tmp_path, "helper") == '"question","expectedResponse"\n"Is it ""free""?",""\n'
    data = "kind: TestCase\ninputs:\n  - input: 'It''s 14 days, isn''t it?'\n    expectedOutput: Yes\n"
    assert builtin_eval.line_value(data, "input") == "It's 14 days, isn't it?"
    assert builtin_eval.line_value(data, "expectedOutput") == "Yes"


def fake_app_insights(monkeypatch, answers):
    """Application Insights answers each query with the next planned rows. Gives back the queries."""
    asked = []
    planned = list(answers)

    def post(address, headers, json, timeout):
        asked.append(json["query"])
        rows = []
        for event in planned.pop(0):
            rows.append([event["timestamp"], event["result"], event["message"]])
        columns = [{"name": "timestamp"}, {"name": "result"}, {"name": "message"}]
        body = {"tables": [{"name": "PrimaryResult", "columns": columns, "rows": rows}]}
        return SimpleNamespace(status_code=200, text="", json=json_giving(body))

    monkeypatch.setattr(app_insights.requests, "post", post)
    monkeypatch.setenv("INSIGHTS_APP_ID", "made-up-app")
    fake_azure_sign_in(monkeypatch)
    return asked


def test_the_answer_outcome_comes_from_application_insights_and_replays(tmp_path, monkeypatch):
    asked = fake_app_insights(monkeypatch, [[], [FILTERED], [FILTERED]])
    waits = []
    monkeypatch.setattr(app_insights.time, "sleep", waits.append)
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    run.RUN["keep_going"] = True
    reply = message("I can't help with that.")
    reply["conversation"] = {"id": "conversation-7"}
    fake_agent(monkeypatch, [message("Hi")], [[reply]])
    chat = cf.start("helper")
    cf.send(chat, "Tell me something harmful.")
    cf.expect_answer_outcome(chat, "filtered")
    cf.expect_answer_outcome(chat, "Answered", wait_s=0)
    assert waits == [30]
    assert 'tostring(customDimensions.conversationId) == "conversation-7"' in asked[0]
    expected = [
        [
            "pass",
            "Expected a GenerativeAnswers event whose Result has 'filtered'. Found 'Filtered by content moderation'.",
        ],
        [
            "fail",
            "Expected a GenerativeAnswers event whose Result has 'Answered'. Found 'Filtered by content moderation'.",
        ],
    ]
    found = []
    for check in run.current()["checks"]:
        found.append([check["result"], check["reason"]])
    assert found == expected
    recordings.save(recordings.path_of(tmp_path, run.test_name()), run.current())

    new_run(monkeypatch, "replay", tmp_path, SETTINGS)
    run.RUN["keep_going"] = True
    chat = cf.start("helper")
    cf.send(chat, "Tell me something harmful.")
    cf.expect_answer_outcome(chat, "filtered")
    cf.expect_answer_outcome(chat, "Answered", wait_s=0)
    found = []
    for check in run.current()["checks"]:
        found.append([check["result"], check["reason"]])
    assert found == expected
    assert len(asked) == 3
    with pytest.raises(RuntimeError, match="^setup: Application Insights read 3 is not in the recording"):
        cf.expect_answer_outcome(chat, "filtered")
