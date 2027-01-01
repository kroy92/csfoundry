"""Running without a person: csfoundryevals new --pipelines (cli.py), Copilot Studio's own evaluation
(builtin_eval.py), and the generative answers' outcome from Application Insights (app_insights.py). Made-up
services answer, so nothing is called."""

import json
from datetime import datetime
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
EARLIER = {"timestamp": "2026-12-23T10:14:00Z", "result": "Answered", "message": "..."}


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
    case = finished["testCasesResults"][0]
    case["metricsResults"] = [{"type": "Quality", "result": {"status": "Invalid"}}]
    fake_evaluation_api(monkeypatch, [testsets, {"runId": "run-1"}, finished])
    assert builtin_eval.from_options(tmp_path, settings, words) == 4
    share = sorted((tmp_path / "runs").glob("*/share/results.json"))[-1].parent
    result = json.loads((share / "results.json").read_text(encoding="utf-8"))[0]
    assert result["result"] == "stopped" and result["code"] == 4
    assert "Quality" in result["reason"] and "Invalid" in result["reason"]
    assert result["reason"] in (share / "summary.md").read_text(encoding="utf-8")


def test_each_builtin_method_needs_a_verdict():
    passed = {"type": "Quality", "result": {"status": "Pass"}}
    failed = {"type": "Quality", "result": {"status": "Fail"}}
    invalid = {"type": "Meaning", "result": {"status": "Invalid"}}
    error = {"type": "Meaning", "result": {"status": "Error", "errorReason": "Timeout"}}
    case = {"testCaseId": "question"}
    finished = {"testCasesResults": [case]}
    for metrics in [None, [], [{"result": None}], [{"result": {"status": "Unknown"}}], [invalid], [passed, invalid]]:
        case["metricsResults"] = metrics
        result = builtin_eval.results_of(finished, {})[0]
        assert result["code"] == 4 and result["result"] == "stopped"
        assert result["reason"]
        if metrics:
            assert result["checks"][-1]["result"] == "n/a"
    for metrics in [[failed, invalid], [invalid, failed]]:
        case["metricsResults"] = metrics
        result = builtin_eval.results_of(finished, {})[0]
        assert result["result"] == "failed" and result["code"] == 1
    for metrics in [[invalid, failed, error], [failed, error], [error, failed]]:
        case["metricsResults"] = metrics
        result = builtin_eval.results_of(finished, {})[0]
        assert result["code"] == 4 and "Timeout" in result["reason"]
    case["metricsResults"] = [passed]
    assert builtin_eval.results_of(finished, {})[0]["code"] == 0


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
    monkeypatch.setattr(app_insights.masking, "HIDDEN_VALUES", [])
    monkeypatch.setattr(app_insights.masking, "ALIASES", {})

    def send_time():
        return datetime.fromisoformat("2026-12-23T10:15:00Z").timestamp()

    def post(address, headers, json, timeout):
        asked.append(json["query"])
        answer = planned.pop(0)
        # A planned dictionary is Application Insights' whole answer, to try a broken one.
        if isinstance(answer, dict):
            return SimpleNamespace(status_code=200, text="", json=json_giving(answer))
        rows = []
        for event in answer:
            rows.append([event.get("timestamp"), event.get("result")])
        columns = [{"name": "timestamp"}, {"name": "result"}]
        body = {"tables": [{"name": "PrimaryResult", "columns": columns, "rows": rows}]}
        return SimpleNamespace(status_code=200, text="", json=json_giving(body))

    monkeypatch.setattr(app_insights.requests, "post", post)
    monkeypatch.setattr(app_insights.time, "time", send_time)
    monkeypatch.setenv("INSIGHTS_APP_ID", "made-up-app")
    fake_azure_sign_in(monkeypatch)
    return asked


def question_for_telemetry(tmp_path, monkeypatch, mode="live"):
    """Start an exchange with a known send time and conversation."""
    new_run(monkeypatch, mode, tmp_path, SETTINGS)
    reply = message("Please wait.")
    reply["conversation"] = {"id": "conversation-7"}
    fake_agent(monkeypatch, [message("Hi")], [[reply], [message("Done.")]])
    chat = cf.start("helper")
    cf.send(chat, "Is it free?")
    return chat


def test_the_answer_outcome_comes_from_application_insights_and_replays(tmp_path, monkeypatch):
    asked = fake_app_insights(monkeypatch, [[EARLIER], [EARLIER, FILTERED], [FILTERED]])
    waits = []
    monkeypatch.setattr(app_insights.time, "sleep", waits.append)
    path = recordings.path_of(tmp_path, run.test_name())
    for mode in ["live", "replay"]:
        chat = question_for_telemetry(tmp_path, monkeypatch, mode)
        run.RUN["keep_going"] = True
        cf.expect_answer_outcome(chat, "filtered", critical=False)
        with pytest.raises(RuntimeError, match="^service: .*link"):
            cf.expect_answer_outcome(chat, "Answered", wait_s=0)
        for check in run.current()["checks"]:
            assert check["result"] == "n/a" and "link" in check["reason"]
        if mode == "live":
            recordings.save(path, run.current())
    assert waits == [30]
    assert 'tostring(customDimensions.conversationId) == "conversation-7"' in asked[0]
    assert app_insights.masking.mask_text("conversation-7") == "<conversation>"
    assert "conversation-7" not in path.read_text(encoding="utf-8")
    assert recordings.load(path)["app_insights"][0]["events"] == []

    assert len(asked) == 3
    with pytest.raises(RuntimeError, match="^setup: Application Insights read 3 is not in the recording"):
        cf.expect_answer_outcome(chat, "filtered")


def test_an_older_event_cannot_pass_a_required_check_even_on_replay(tmp_path, monkeypatch):
    asked = fake_app_insights(monkeypatch, [[EARLIER]])
    for mode in ["live", "replay"]:
        chat = question_for_telemetry(tmp_path, monkeypatch, mode)
        cf.wait_for_text(chat, "Done")
        with pytest.raises(RuntimeError, match="^service: expect_answer_outcome.*before"):
            cf.expect_answer_outcome(chat, "Answered", wait_s=0)
        assert run.current()["checks"][-1]["result"] == "n/a"
        assert run.current()["checks"][-1]["critical"]
        if mode == "live":
            recordings.save(recordings.path_of(tmp_path, run.test_name()), run.current())
    chat = question_for_telemetry(tmp_path, monkeypatch, "replay")
    with pytest.raises(RuntimeError, match="^setup: expect_answer_outcome.*different chat or turn"):
        cf.expect_answer_outcome(chat, "Answered")
    assert len(asked) == 1


def test_an_event_cannot_be_assigned_to_a_second_send_by_time_or_result(tmp_path, monkeypatch):
    asked = fake_app_insights(monkeypatch, [[FILTERED]])
    chat = question_for_telemetry(tmp_path, monkeypatch)
    cf.send(chat, "Is it free?")
    cf.expect_answer_outcome(chat, "Filtered", wait_s=0, critical=False)
    check = run.current()["checks"][-1]
    assert check["result"] == "n/a" and not check["critical"]
    with pytest.raises(RuntimeError, match="^setup: expect_answer_outcome.*one question"):
        cf.expect_answer_outcome(chat, "Answered", wait_s=0)
    assert asked == []


def test_closing_keeps_the_question_but_an_event_can_compete(tmp_path, monkeypatch):
    asked = fake_app_insights(monkeypatch, [[FILTERED]])
    chat = question_for_telemetry(tmp_path, monkeypatch)
    cf.end(chat)
    with pytest.raises(RuntimeError, match="^service: .*verified link"):
        cf.expect_answer_outcome(chat, "Filtered", wait_s=0)
    observed = run.current()["app_insights"][0]
    assert observed["question_turn"] == 1 and observed["turn"] == 2
    chat = question_for_telemetry(tmp_path, monkeypatch)
    cf.event(chat, "Continue")
    with pytest.raises(RuntimeError, match="^service: .*another reply"):
        cf.expect_answer_outcome(chat, "Filtered", wait_s=0)
    assert len(asked) == 1


def test_a_missing_or_ambiguous_result_does_not_grade_the_agent(tmp_path, monkeypatch):
    fake_app_insights(
        monkeypatch, [[FILTERED, FILTERED], [{"result": "Filtered"}], [{"timestamp": FILTERED["timestamp"]}]]
    )
    chat = question_for_telemetry(tmp_path, monkeypatch)
    for reason in ["Several events", "timestamp", "no Result"]:
        with pytest.raises(RuntimeError, match="^service: expect_answer_outcome.*" + reason):
            cf.expect_answer_outcome(chat, "Filtered", wait_s=0)


def test_an_unusable_telemetry_answer_is_missing_evidence(tmp_path, monkeypatch):
    columns = [{"name": "timestamp"}, {"name": "result"}]
    short_row = {"tables": [{"columns": columns, "rows": [[FILTERED["timestamp"]]]}]}
    for critical in [True, False]:
        asked = fake_app_insights(monkeypatch, [{"tables": []}, short_row])
        for broken, reason in [("conversation", "conversation id"), ("tables", "table"), ("row", "table")]:
            chat = question_for_telemetry(tmp_path, monkeypatch)
            if broken == "conversation":
                chat["turns"][1]["replies"][0]["conversation"] = None
            if critical:
                with pytest.raises(RuntimeError, match="^service: expect_answer_outcome.*" + reason):
                    cf.expect_answer_outcome(chat, "Filtered", wait_s=0)
            else:
                cf.expect_answer_outcome(chat, "Filtered", wait_s=0, critical=False)
            check = run.current()["checks"][-1]
            assert check["result"] == "n/a" and check["critical"] == critical and reason in check["reason"]
        assert len(asked) == 2


def test_telemetry_polling_stays_within_a_short_wait(tmp_path, monkeypatch):
    asked = fake_app_insights(monkeypatch, [[]])
    chat = question_for_telemetry(tmp_path, monkeypatch)
    # The first query took two seconds. The clock passed the deadline while sleeping.
    waits = []

    def now():
        return 2 * len(asked) + 2 * len(waits)

    monkeypatch.setattr(app_insights, "time", SimpleNamespace(monotonic=now, sleep=waits.append))
    cf.expect_answer_outcome(chat, "Filtered", wait_s=3, critical=False)
    assert waits == [0.5] and len(asked) == 1
    assert run.current()["checks"][-1]["result"] == "n/a"


def test_telemetry_does_not_poll_after_spending_the_wait(tmp_path, monkeypatch):
    asked = fake_app_insights(monkeypatch, [[]])
    chat = question_for_telemetry(tmp_path, monkeypatch)

    def now():
        return 2 * len(asked)

    monkeypatch.setattr(app_insights, "time", SimpleNamespace(monotonic=now))
    cf.expect_answer_outcome(chat, "Filtered", wait_s=1, critical=False)
    assert len(asked) == 1
    assert run.current()["checks"][-1]["result"] == "n/a"


def test_a_short_wait_reads_again_without_proving_attribution(tmp_path, monkeypatch):
    waits = []

    def now():
        return sum(waits)

    for budget in [20, 30]:
        asked = fake_app_insights(monkeypatch, [[], [FILTERED]])
        chat = question_for_telemetry(tmp_path, monkeypatch)
        waits.clear()

        with monkeypatch.context() as clock:
            clock.setattr(app_insights, "time", SimpleNamespace(monotonic=now, sleep=waits.append))
            with pytest.raises(RuntimeError, match="^service: .*verified link"):
                cf.expect_answer_outcome(chat, "Filtered", wait_s=budget)
        assert len(asked) == 2 and 1 <= sum(waits) < budget


def test_older_telemetry_still_reads_the_last_event_in_order(tmp_path, monkeypatch):
    new_run(monkeypatch, "replay", tmp_path, SETTINGS)
    previous = {"events": [EARLIER, FILTERED], "waited_s": 30}
    run.current()["recording"] = {"app_insights": [previous]}
    cf.expect_answer_outcome({}, "Filtered")
    check = run.current()["checks"][-1]
    assert check["result"] == "pass" and "legacy" in check["reason"].lower()
    previous = {"chat": 1, "turn": 1, "events": [FILTERED], "unavailable": ""}
    run.current()["recording"]["app_insights"].append(previous)
    cf.expect_answer_outcome({"number": 1, "turns": [{}, {}]}, "Filtered")
    assert "unverified" in run.current()["checks"][-1]["reason"]
