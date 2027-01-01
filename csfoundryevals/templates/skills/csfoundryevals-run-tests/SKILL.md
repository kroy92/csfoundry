---
name: csfoundryevals-run-tests
description: Runs csfoundryevals tests on a Copilot Studio agent - free replays first, live runs or rejudges (new judges on the recorded chats) when asked - reads the exit code and the report, and fixes or logs each failure; before a release, writes the go or no-go. Use when tests are written, after a change to the agent or the judge, or when a run has failed.
---

# Run csfoundryevals tests

The six skills, in order: csfoundryevals-setup → csfoundryevals-choose-checks → csfoundryevals-explore →
csfoundryevals-write-tests → **csfoundryevals-run-tests** → csfoundryevals-automate.
This is the fifth one.

## Rules

- Run csfoundryevals as `csfoundryevals`, and pytest as `pytest`. If they are not found, use
  `.\.venv\Scripts\csfoundryevals` and `.\.venv\Scripts\pytest`. If neither works, csfoundryevals is not installed:
  send the person to [Start on a new computer](https://github.com/kroy92/csfoundryevals#start-on-a-new-computer).
- Never open, print or copy a `.env` file. Tell the person which names to fill in.
- Ask the person before any live run (`--live`). It talks to the real agent and judge, uses the agent's
  message limit, and costs money. Ask before a rejudge (`--rejudge`) too: it calls only the judge, which also
  costs money. Both need `CSFOUNDRYEVALS_LIVE=1`.
- In `csfoundryevals.toml`, write IDs, addresses and secrets as `env:NAME`, never as values.
- Some steps only a person can do: publish or share the agent, make app registrations, give consent, sign in.
  List them for the person, then wait.
- After every change to `csfoundryevals.toml`, run `csfoundryevals check <folder>`.
- A project from before csfoundry became csfoundryevals has `csfoundry.toml` instead: use it, and never add a
  `csfoundryevals.toml` beside it.

## Steps

1. **Replay every test.** This is free and calls nothing: `csfoundryevals run <folder>`.

2. **Check why a recording is missing.** A required `expect_answer_outcome` needs one question per chat.
   Even then, the current Application Insights query cannot tie a result to the reply. Recording again
   cannot supply that link. Keep the required check and report the gap. For other tests with
   "this test has no recording yet", ask first, then run the selected test from the project folder.

   ```powershell
   $env:CSFOUNDRYEVALS_LIVE = "1"
   pytest tests/test_returns.py::test_return_an_item --live --record
   ```

3. **Run live** only when the person says yes. A live run checks every sign-in first (the preflight), then
   chats with the real agent and asks the judge: `csfoundryevals run <folder> --live`. Add `--record` to save the
   new chats as the recordings. Many tests run faster in workers, from the project folder: `pytest --live -n 3`.
   They share `[limits] max_messages_per_minute`, so the agent's message limit holds.

4. **Read the exit code,** the number the run ends with:

   | Code | It means | Do this |
   |---|---|---|
   | 0 | Every test passed (a known defect that showed doesn't count) | Go to step 8 |
   | 1 | The agent failed a check or a judge, a likely defect showed in a critical test, or a known defect didn't show | Go to step 5 |
   | 2 | A mistake in `csfoundryevals.toml` or in a test, like a missing recording; a test that now sends something else than its recording (text, card values, an event's value, a file, the locale or a Dataverse query); or a judge that would now be given something else (a new `expected=`, rubric, scenario, file, file order or agent's role), or an older call that can't show the role or files its judge reads | Fix it. "record the test again": ask first, then record it live. "judge the test again": ask first, then `pytest <the test> --rejudge --record`, which calls only the judges |
   | 3 | A sign-in failed, or a variable is not set | Use csfoundryevals-setup |
   | 4 | A service problem or missing or ambiguous evidence for a required check | Read the reason. For throttling, lower `[limits] max_messages_per_minute`. Retry a temporary outage later with approval. For `MessageSizeTooBig`, attach smaller files (4 MB per Direct Line message). Check missing built-in verdicts in Copilot Studio. |
   | 5 | The judges' budget ran out | Raise `[judge] max_calls_per_run` or `max_tokens_per_run`, or run fewer tests |

   When there are several problems, the code is the first one to fix. The shop example's required
   telemetry check stops with 4 on new unlinked evidence. Waiting, rejudging and recording again
   cannot prove which reply produced an event. Older recordings carry a warning. Optional checks
   show `n/a` for missing evidence or a service that can't be read. A sign-in or setup problem
   still stops the test.

5. **Look at each failing test.** The run's folder is the newest one in `runs\`. Read:
   - the test's lines in pytest's output: which check failed, what was expected, what was found;
   - `share\summary.md`, the tests that did not pass, with their reasons, and what a person should look at:
     flaky tests, known defects, likely defects and judged scores that need review;
   - `private\report.html`, each test's checks and judges, and its chat as a timeline. Share only the `share\`
     folder: it has no chat text unless the project says `[privacy] share_chat_text = true`.
   To see what changed since an earlier run: `csfoundryevals report <run folder> --compare <earlier run folder>`.

6. **Decide what it is, then act:**
   - The test is wrong: fix it (csfoundryevals-write-tests), then replay.
   - The agent is wrong: write a short note for the agent's owner with the test's name, what was expected and
     what the agent did. Keep the test as it is: it fails until the agent is fixed. If the owner logs it as a bug
     that won't be fixed soon, add `cf.known_defect("BUG-12: ...")` at the test's start: its failure then doesn't
     fail the run, and its pass does, so the mark is removed once the bug is fixed.
   - It passes only sometimes: ask first, then run it a few times live, like
     `csfoundryevals run <folder> --live --repeat 3`. The reports list it as flaky when its repeats disagree. Make the
     check less strict, or use a judge.
   - A judged score marked "likely defect" (`[triage] critical_phrases` in the judge's reason): read the reason.
     It fails only a test whose severity is critical (`cf.severity("critical")`).

7. **If a judge looks wrong:** read its whole question and answer in `private\judge_calls\` in the run's
   folder. Try another `threshold=` on the replay, which reuses the saved score and calls nothing. Remember
   that `task_adherence` can't see tool calls.

   To try another judge deployment, judge model or SDK version on the same chats, ask first, then rejudge:
   `csfoundryevals run <folder> --rejudge`. The chats come from the recordings, so the agent is not called; only the
   judge is. `summary.md` shows each judge's verdict in the recording and in this run, side by side. If the new
   verdicts are better, keep them: add `--record`, and only the judge results in the recordings change.

   To know how far to trust a judge, ask the person to grade some of its verdicts in the project's `grades.csv`
   (columns `test`, `judge`, `grade`, where grade is pass or fail). The reports then show how often each judge
   agrees with them.

8. **Before a release:** run live once more on the version that will be published. Compare the results with
   the Must pass list in `test-plan.md`, then write the decision, go or no-go and why, in `signoff.md`, with the
   run folder's name. To set Copilot Studio's own evaluation beside it, ask first, then run a test set of the
   agent's Evaluation tab: `csfoundryevals builtin-eval <folder> --agent <name> --testset "<name>" --live`
   ([built-in evaluation](https://github.com/kroy92/csfoundryevals/blob/main/docs/builtin-eval.md)).

Done when the run ends with exit code 0, or every failure is fixed or written down.

## When you finish

Tell the person, in a few short lines:

- What you did, and which files changed.
- Next: **csfoundryevals-write-tests**, to fix or add tests, **csfoundryevals-explore** after the agent changes,
  or **csfoundryevals-automate**, to run the tests in Azure Pipelines once they pass.
- To improve this step: [How csfoundryevals works](https://github.com/kroy92/csfoundryevals/blob/main/docs/how-csfoundry-works.md) explains every part of a run. For a pipeline, pytest's own
  `--junitxml=results.xml` writes results a pipeline can show. If the Copilot Studio skills are installed, the
  Copilot Studio Advisor and Author can help fix the agent itself.
- What only they can do now, if anything.
