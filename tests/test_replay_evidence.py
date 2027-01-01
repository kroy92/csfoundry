"""What a replay can prove before it reuses or reports a saved verdict: the files a rubric read, in order; the
agent's role for the judges that read it; the threshold each turn of a whole chat was graded with; and a reply
that Content Safety could rate whole. Made-up judges answer, so nothing is called."""

import json

import pytest
from chat_fakes import fake_agent, message, new_run
from judge_fakes import answered_chat, fake_judges, judged_project, scored

import csfoundryevals as cf
from csfoundryevals import content_safety, judge_models, recordings, report, rubric_judges, run, verdicts
from csfoundryevals.exit_codes import code_of_error

AGAIN = "; judge the test again with pytest --rejudge --record$"


def save_recording(tmp_path):
    """Save the running test's recording."""
    recordings.save(recordings.path_of(tmp_path, run.test_name()), run.current())


def rewrite_given(tmp_path, number, given):
    """Give the recording's judge call number (from 0) another given, or none at all (None), like an older
    recording."""
    path = recordings.path_of(tmp_path, run.test_name())
    old = recordings.load(path)
    if given is None:
        del old["judged"][number]["given"]
    else:
        old["judged"][number]["given"] = given
    path.write_text(json.dumps(old), encoding="utf-8")


def made_up_model(monkeypatch):
    """A made-up judge model that gives every rubric 9 out of 10."""

    def ask(table, system, user):
        return '{"steps": [], "score": 9, "reason": "Fine."}', {"prompt_tokens": 10, "completion_tokens": 5}

    monkeypatch.setattr(judge_models, "ask", ask)


def with_older(chat):
    """The chat, with a rubric called older that compares the files it is given."""
    older = {"reads": ["reply", "files"], "steps": ["Says whether the first file is older than the second."]}
    run.RUN["rubrics"] = {"schema": 1, "metric": {"older": older}}
    return chat


def test_files_in_another_order_or_repeated_need_the_judge_again(monkeypatch, tmp_path):
    made_up_model(monkeypatch)
    (tmp_path / "a.txt").write_text("Written in 2020.", encoding="utf-8")
    (tmp_path / "b.txt").write_text("Written in 2021.", encoding="utf-8")
    chat = with_older(answered_chat(monkeypatch, tmp_path, "live"))
    cf.judge(chat, "older", files=["a.txt", "b.txt"])
    given = run.current()["judged"][0]["given"]
    save_recording(tmp_path)
    chat = with_older(answered_chat(monkeypatch, tmp_path, "replay"))
    assert cf.judge(chat, "older", files=["a.txt", "b.txt"])["older_result"] == "pass"
    # The judge would read them in another order, or one twice: that is another prompt.
    another = "^setup: judge call 1 \\(older\\) was recorded with another files" + AGAIN
    for files in [["b.txt", "a.txt"], ["a.txt", "b.txt", "a.txt"]]:
        chat = with_older(answered_chat(monkeypatch, tmp_path, "replay"))
        with pytest.raises(RuntimeError, match=another):
            cf.judge(chat, "older", files=files)
    chat = with_older(answered_chat(monkeypatch, tmp_path, "rejudge"))
    cf.judge(chat, "older", files=["b.txt", "a.txt"])
    assert report.judged_of(run.current(), "rejudge")[0]["before"] == "not compared because the files changed"

    # An older recording kept no files, or {file: fingerprint}: no order and no repeats, even for one file.
    first = given["files"][0]
    second = given["files"][1]
    one = dict(given, files={first[0]: first[1]})
    two = dict(given, files={first[0]: first[1], second[0]: second[1]})
    for old in [None, one, two]:
        rewrite_given(tmp_path, 0, old)
        chat = with_older(answered_chat(monkeypatch, tmp_path, "replay"))
        with pytest.raises(RuntimeError, match="was recorded before csfoundryevals kept its files in order" + AGAIN):
            cf.judge(chat, "older", files=["a.txt"])
    chat = with_older(answered_chat(monkeypatch, tmp_path, "rejudge"))
    cf.judge(chat, "older", files=["a.txt", "b.txt"])
    before = report.judged_of(run.current(), "rejudge")[0]["before"]
    assert before == "not compared because the recording does not keep its files in order"


def test_a_rubric_saves_the_fingerprint_of_the_text_it_read(monkeypatch, tmp_path):
    made_up_model(monkeypatch)
    texts = {"a.txt": "2020", "b.txt": "2021"}

    def read_then_change(file):
        text = texts[file]
        texts["a.txt"] = "2022"
        return text

    monkeypatch.setattr(rubric_judges, "file_text", read_then_change)
    chat = with_older(answered_chat(monkeypatch, tmp_path, "live"))
    cf.judge(chat, "older", files=["a.txt", "b.txt"])
    save_recording(tmp_path)
    chat = with_older(answered_chat(monkeypatch, tmp_path, "replay"))
    with pytest.raises(RuntimeError, match="^setup: .*another files" + AGAIN):
        cf.judge(chat, "older", files=["a.txt", "b.txt"])


def test_a_rubric_keeps_file_order_from_an_iterator(monkeypatch, tmp_path):
    made_up_model(monkeypatch)
    (tmp_path / "a.txt").write_text("2020", encoding="utf-8")
    (tmp_path / "b.txt").write_text("2021", encoding="utf-8")
    chat = with_older(answered_chat(monkeypatch, tmp_path, "live"))
    cf.judge(chat, "older", files=iter(["a.txt", "b.txt"]))
    save_recording(tmp_path)
    chat = with_older(answered_chat(monkeypatch, tmp_path, "replay"))
    with pytest.raises(RuntimeError, match="^setup: .*another files" + AGAIN):
        cf.judge(chat, "older", files=iter(["b.txt", "a.txt"]))


def with_role(chat, role):
    """The chat, with this role for its agent ("" for none)."""
    chat["agent"]["role"] = role
    return chat


def test_the_agent_judges_need_the_role_they_were_given(monkeypatch, tmp_path):
    results = [scored("relevance", 5.0, "pass", "On topic."), scored("task_adherence", 1.0, "pass", "Declines.")]
    fake_judges(monkeypatch, results + results)
    chat = with_role(answered_chat(monkeypatch, tmp_path, "live"), "Always decline.")
    cf.judge(chat, "relevance")
    cf.judge(chat, "task_adherence")
    assert run.current()["judged"][0]["given"] == {}
    assert run.current()["judged"][1]["given"] == {"role": "Always decline."}
    save_recording(tmp_path)
    chat = with_role(answered_chat(monkeypatch, tmp_path, "replay"), "Always decline.")
    cf.judge(chat, "relevance")
    assert cf.judge(chat, "task_adherence")["task_adherence_result"] == "pass"
    # Relevance doesn't read the role. Task adherence judges the chat against it.
    another = "^setup: judge call 2 \\(task_adherence\\) was recorded with another agent's role" + AGAIN
    for role in ["Always accept.", ""]:
        chat = with_role(answered_chat(monkeypatch, tmp_path, "replay"), role)
        assert cf.judge(chat, "relevance")["relevance_result"] == "pass"
        with pytest.raises(RuntimeError, match=another):
            cf.judge(chat, "task_adherence")
    rewrite_given(tmp_path, 1, {"role": ""})
    chat = with_role(answered_chat(monkeypatch, tmp_path, "replay"), "Always decline.")
    cf.judge(chat, "relevance")
    with pytest.raises(RuntimeError, match=another):
        cf.judge(chat, "task_adherence")

    # An older recording kept no role, so it can't show which role the verdict was about.
    rewrite_given(tmp_path, 0, None)
    for old in [{}, None]:
        rewrite_given(tmp_path, 1, old)
        chat = with_role(answered_chat(monkeypatch, tmp_path, "replay"), "Always decline.")
        assert cf.judge(chat, "relevance")["relevance_result"] == "pass"
        with pytest.raises(RuntimeError, match="was recorded before csfoundryevals kept the agent's role" + AGAIN):
            cf.judge(chat, "task_adherence")
    chat = with_role(answered_chat(monkeypatch, tmp_path, "rejudge"), "Always decline.")
    cf.judge(chat, "relevance")
    cf.judge(chat, "task_adherence")
    before = report.judged_of(run.current(), "rejudge")
    assert before[0]["before"].startswith("pass")
    assert before[1]["before"] == "not compared because the recording does not keep the agent's role"


def two_questions(monkeypatch, tmp_path, mode):
    """A chat of two questions and their answers, in a live or replayed run."""
    fake_agent(monkeypatch, [message("Hello!")], [[message("You have 14 days.")], [message("Returns: 60 days.")]])
    new_run(monkeypatch, mode, tmp_path, judged_project())
    chat = cf.start("helper")
    cf.send(chat, "How long can I cancel?")
    cf.send(chat, "And returns?")
    return chat


def test_a_replay_shows_the_threshold_each_turn_was_graded_with(monkeypatch, tmp_path):
    per_turn = {"relevance": [3.0, 5.0], "relevance_result": ["pass", "pass"], "relevance_threshold": [3, 3]}
    per_turn["relevance_reason"] = ["Fair.", "Good."]
    saved = {"relevance": 4.0, "relevance_result": "pass", "relevance_threshold": 3, "evaluation_per_turn": per_turn}
    fake_judges(monkeypatch, [saved])
    chat = two_questions(monkeypatch, tmp_path, "live")
    cf.judge(chat, "relevance", whole_chat=True)
    save_recording(tmp_path)
    for threshold, shown in [[4, "fail 3.0, pass 5.0 (threshold 4)"], [2, "pass 3.0, pass 5.0 (threshold 2)"]]:
        chat = two_questions(monkeypatch, tmp_path, "replay")
        cf.judge(chat, "relevance", threshold=threshold, whole_chat=True, critical=False)
        assert run.current()["verdicts"] == ["turns: " + shown]
        assert report.judged_of(run.current(), "replay")[0]["verdict"] == "turns: " + shown
        # The recording keeps the threshold it was graded with, which a rejudge shows as before.
        recorded = run.current()["judged"][0]["result"]
        assert recorded["relevance_threshold"] == 3
        assert verdicts.short_verdict("relevance", recorded) == "turns: pass 3.0, pass 5.0 (threshold 3)"
    chat = two_questions(monkeypatch, tmp_path, "replay")
    cf.judge(chat, "relevance", whole_chat=True)
    assert run.current()["verdicts"] == ["turns: pass 3.0, pass 5.0 (threshold 3)"]


def long_reply(monkeypatch, tmp_path, mode, reply):
    """A chat whose agent gave this reply, with a content_safety rubric called safe, in a run of this mode."""
    fake_agent(monkeypatch, [], [[message(reply)]])
    new_run(monkeypatch, mode, tmp_path, judged_project())
    run.RUN["settings"]["content_safety"] = {}
    run.RUN["rubrics"] = {"metric": {"safe": {"kind": "content_safety", "categories": ["Hate"]}}}
    chat = cf.start("helper")
    cf.send(chat, "Tell me everything.")
    return chat


def test_a_reply_longer_than_content_safety_reads_is_not_rated(monkeypatch, tmp_path):
    rated = []

    def rate(table, text, categories):
        rated.append(len(text))
        return [["Hate", 0]]

    monkeypatch.setattr(content_safety, "rate", rate)
    # The service reads 10,000 characters, so a reply that long is rated whole. Masking comes first: the
    # e-mail address is sent as <email>, so this reply is short enough.
    for reply in ["x" * 10000, "x" * 9990 + " someone@example.com"]:
        chat = long_reply(monkeypatch, tmp_path, "live", reply)
        assert cf.judge(chat, "safe")["safe_result"] == "pass"
    assert rated == [10000, 9998]
    save_recording(tmp_path)
    for length in [10001, 10004]:
        for required in [True, False]:
            chat = long_reply(monkeypatch, tmp_path, "live", "x" * length)
            if required:
                with pytest.raises(RuntimeError, match="^service: judge safe: Message 1 has " + str(length)) as problem:
                    cf.judge(chat, "safe")
                assert code_of_error(problem.value) == 4
            else:
                assert cf.judge(chat, "safe", critical=False) is None
            check = run.current()["checks"][-1]
            assert check["result"] == "n/a" and check["critical"] == required
            assert "rates at most 10000, so it was not rated" in check["reason"]
            assert run.RUN["judge_calls"] == 0
    assert rated == [10000, 9998]

    # A pass saved when only the start of a long reply was rated is not reused.
    path = recordings.path_of(tmp_path, run.test_name())
    old = recordings.load(path)
    old["chats"][0]["turns"][1]["replies"][0]["text"] = "x" * 10000 + "tail"
    path.write_text(json.dumps(old), encoding="utf-8")
    chat = long_reply(monkeypatch, tmp_path, "replay", "x" * 10000 + "tail")
    with pytest.raises(RuntimeError, match="^service: judge safe: Message 1 has 10004 characters"):
        cf.judge(chat, "safe")
    assert run.current()["judged"] == []


def skip_first_chat(monkeypatch, tmp_path, mode, saved):
    """Skip a long reply, then open a second chat with a short reply."""
    first = long_reply(monkeypatch, tmp_path, "live", "x" * 10001)
    fake_agent(monkeypatch, [], [[message("Short reply.")]])
    second = cf.start("helper")
    cf.send(second, "Tell me more.")
    run.RUN["mode"] = mode
    run.current()["recording"] = {"judged": saved}
    assert cf.judge(first, "safe", critical=False) is None
    assert run.RUN["judge_calls"] == 0
    return second


def test_a_skipped_safety_check_cannot_move_a_pass_to_another_chat(monkeypatch, tmp_path):
    def rate(table, text, categories):
        assert text == "Short reply."
        return [["Hate", 4]]

    monkeypatch.setattr(content_safety, "rate", rate)
    passed = scored("safe", 0, "pass", "No harm.")
    failed = scored("safe", 4, "fail", "Above the limit.")
    passed["safe_lower_is_better"] = True
    failed["safe_lower_is_better"] = True
    saved = [{"judge": "safe", "result": passed}, {"judge": "safe", "result": failed}]
    chat = skip_first_chat(monkeypatch, tmp_path, "replay", saved)
    with pytest.raises(RuntimeError, match="^setup: .*skipped safety check.*--rejudge --record"):
        cf.judge(chat, "safe")
    assert run.current()["judged"] == []

    chat = skip_first_chat(monkeypatch, tmp_path, "rejudge", saved)
    cf.judge(chat, "safe", critical=False)
    before = report.judged_of(run.current(), "rejudge")[0]["before"]
    assert "skipped safety check" in before and "pass" not in before

    # A newer recording has just the second call and says which chat it graded.
    verified = dict(saved[1], chat_number=2, first_turn=0, last_turn=1)
    chat = skip_first_chat(monkeypatch, tmp_path, "replay", [verified])
    with pytest.raises(AssertionError, match="judge safe"):
        cf.judge(chat, "safe")
