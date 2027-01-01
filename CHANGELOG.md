# Changelog

## 0.3.2 (2027-01-02)

- A judge now includes the question and earlier replies when a wait continues an answer. Waits and sign-ins
  with no question before them keep judging the latest step, as before. Rubrics that read
  both the chat and the latest step need both boundaries. If an old call cannot prove which material it
  graded, replay stops with code 2 and a rejudge omits the comparison. Unaffected calls still replay.
  Review the affected test and back up its recording. Only with approval for paid calls, set
  `CSFOUNDRYEVALS_LIVE=1` and run `pytest --rejudge --record` with that test's node name. Nothing refreshes automatically.
- New Application Insights checks need a verified link to the reply. The current query lacks one, so a
  required live shop outcome stops with code 4. A reply without a conversation id, or an answer without a
  complete table, also leaves evidence missing. A read timeout has the same effect. Required checks
  stop with 4 and optional ones show `n/a`. Recording again or rejudging cannot tie an event to a reply.
- Safety rubrics reject empty or repeated categories. Grade files accept a UTF-8 byte-order mark and require
  three columns throughout. A quote left open or a very long cell stops the run with code 2 and adds no grades.
- A replay uses the current rubric pass mark or safety limit unless the test sets its own threshold.
  Missing scores stay ungraded. Rejudge reports explain changed inputs, reordered calls and missing verdicts.
  A card step that sends nothing leaves the transcript unchanged and gives step judges `n/a`.
  An older judge call after a local button can shift later verdicts. If the recording lacks the
  turn positions needed to check them, replay stops with 2. Use the same targeted refresh as for waits.
- In a built-in evaluation, Invalid alone or alongside Pass gives code 4. Fail with Invalid gives
  1. Error with Fail gives 4. A case with no method results also stops with 4.
- A recording path clash stops access with code 2, including in parallel runs. Plain pytest tests
  can share names. A skipped or interrupted test keeps its old recording. A skipped teardown preserves
  the test's own result.
- An empty `grades.csv` or a duplicate test and judge pair gives code 2. The file is optional.
  A valid header with no rows contributes no grades.
- The **Captured on** column in Markdown and HTML keeps the original recording date through rejudging.
  Undated recordings show `unknown`. Unsaved live chats and new built-in evaluations show `live`.
- A judge call now keeps the agent's role for `task_adherence`, `intent_resolution` and `tool_call_accuracy`,
  which read it as the chat's first message. It keeps a rubric's files in order, repeats included. A replay
  with another role, or files in another order, stops with code 2. An older call whose judge reads the role
  or files can't show them, so it stops with code 2 too. The judge and the recording now use the same
  copy of each file. The three affected shop recordings included here already have the role.
- A turn of a whole chat that could not be judged is no longer triaged, so it can't fail a critical test.
- A replay that grades a whole chat with a new threshold shows that threshold in its verdict, in the reports,
  the results and the history. The recording keeps its own threshold.
- A `content_safety` rubric no longer rates only the first 10,000 characters of a longer message. The
  check shows `n/a`, and a critical one stops with code 4. No call is made, and no saved pass is reused.
  When an optional check skips a long reply, later checks need enough evidence to match their saved calls.
- `cf.answer_cards` fails when the latest reply has no card that asks something, unless its
  `stop_when_text` already matches. It checks each reply, including the first, before sending an answer.
- An optional `expect_answer_outcome` (`critical=False`) shows `n/a` for a failed connection, a timeout,
  throttling or a service error, as it does for a read timeout. Sign-in and setup problems still stop it.
- The maintainers' `csfoundryevals-fix-loop` skill is no longer in the package. `csfoundryevals skills`
  doesn't write it into projects.

## 0.3.1 (2026-12-30)

A fix for projects coming from csfoundry: use it instead of 0.3.0.

- A test user's saved sign-in is found again after the upgrade. csfoundryevals keeps the sign-ins where csfoundry
  saved them, in `%LOCALAPPDATA%\csfoundry\sign-ins` (`~/.csfoundry/sign-ins` without `LOCALAPPDATA`). 0.3.0 looked
  in a new `csfoundryevals` folder, so it asked for every sign-in again, and a pipeline's `user_cached` agent
  stopped with exit code 3.

## 0.3.0 (2026-12-30)

csfoundry is now csfoundryevals, like its sister csevals, and a sixth skill chooses the checks and judges
for an agent. Every old name still works, so a project made with csfoundry 0.2.0 or older needs no change, and
its recordings replay as before.

- The new names: the package `csfoundryevals` (`import csfoundryevals as cf`), the command `csfoundryevals`, the
  settings file `csfoundryevals.toml`, the live switch `CSFOUNDRYEVALS_LIVE=1`, and the skills
  `csfoundryevals-*`. The repository is kroy92/csfoundryevals; GitHub sends the old address there.
- The old names still work: `import csfoundry as cf` and `python -m csfoundry` (a small `csfoundry` package hands
  everything over), the `csfoundry` command, `csfoundry.toml` (if a folder has both files, `csfoundryevals.toml`
  wins), and `CSFOUNDRY_LIVE=1`. The messages name the settings file the project really has.
- Upgrade: pip installs csfoundryevals as a new package, so first `pip uninstall -y csfoundry`, then install
  csfoundryevals. If both are installed, a run stops at once with exit code 2 and says how to fix it, because the
  old package's pytest plugin would load too. Then `csfoundryevals skills <folder>` writes the new skills and
  deletes the six old `csfoundry-*` skill folders, and no others.
- To move a project to the new names when you like: rename `csfoundry.toml` to `csfoundryevals.toml`, write
  `import csfoundryevals as cf` in its tests, and set `CSFOUNDRYEVALS_LIVE` in its pipeline. New projects' pipelines
  name their variable group `csfoundryevals-tests`.
- A sixth skill, csfoundryevals-choose-checks, between csfoundryevals-setup and csfoundryevals-explore. It reads
  what the agent is built from, cloned with Microsoft's tools (the Copilot Studio skills' `clone-agent`, or the
  Copilot Studio extension for VS Code), and chooses the checks, judges and rubrics for each task with
  Microsoft's guidance: fixed answers, answers from documents (RAG), tools, chats of several steps, cards,
  sign-in, handoff and refusals. It writes the design into `test-plan.md`, under How to test each task.
- The docs catch up with 0.2.0: how a run works, troubleshooting (each new message), sign-in, security and the
  sample agents. The csfoundryevals-run-tests skill says what "judge the test again" and a built-in evaluation's
  exit code 4 mean.

## 0.2.0 (2026-12-30)

Labels that pass or fail for your own judges, judges that judge any agent's chats right, and replays and checks
that never pass without the evidence for it. Projects upgrade without changing a test; older recordings replay
as before.

- Labels that pass or fail, like Copilot Studio's Custom test method: an answer rubric's labels can each be a
  table with a `name`, a `description` and `pass`. The judge sees what each label means, the label it picks
  decides, and the test gives no `expected=` (`cf.judge(chat, "scope")`). A replay grades the saved label again
  when `rubrics.toml` changes which labels pass, and `csfoundry check` checks label tables.
- New projects get the ready-made `scope` rubric: answered, declined, overstepped or missed.
- Rubrics with plain-text labels, and every other rubric, give their judge the same words as before, so
  existing projects and recordings don't change.

Fixes, for any agent's chats:

- A whole chat: a reply that comes in a later `cf.wait_for_text` is judged with what was sent before it, and its
  citations are that reply's sources. Before, it was added to the previous answer.
- After `cf.sign_in`, a judge looks at the step that asked for the sign-in: the question sent before the sign-in
  card, and the agent's answer after the sign-in. Before, the judge took the sign-in itself ("[sign in with SSO]",
  or the typed validation code) as the question, and a whole chat named the real question as unanswered. The
  checks still look at the latest step.
- A whole chat: a message the agent gave no reply to judge is named in the check's reason ("No reply to judge
  for: ..."). A chat where no turn could be judged is n/a, not a pass. Turn verdicts that don't match the chat's
  turns (an old recording of a chat now split into turns differently, say) stop the test with "judge the test
  again with pytest --rejudge --record".
- When a step got no reply to judge, `relevance`, `coherence` and `fluency` fail with "The agent sent no reply to
  judge.", calling nothing. Before, the SDK stopped the test with "Response string cannot be empty".
- `cf.judge` gives back the result as its check graded it: a replay's new `threshold=` or `expected=`, and for a
  whole chat the chat's verdict at the top (the SDK puts its last turn's there).
- A whole chat's tokens are every turn's, added up. Before, only one turn's were counted. Live runs and rejudges
  now report and limit the true count, so raise `[judge] max_tokens_per_run` if a run now stops on it.

Fixes, so that a test never passes without the evidence for it:

- `expect_tool_args` passes only when one call of the tool has all the arguments. Before, a ticket for Tea and
  another for a damaged Coffee passed as a ticket for a damaged Tea. Its failure lists each call's arguments.
- `csfoundry builtin-eval`: a run that ended other than Completed, or that gave no results, and a test case
  without any method's result, end with exit code 4 (a service problem), never as a pass.
- At a test's end, each chat is checked for an On Error reply in the turns the test's own `expect_no_error`
  didn't look at. Before, one `expect_no_error` anywhere in the test skipped the check for every chat.
- A replay stops with "record the test again" when the test now sends other card values or event values, opens a
  chat in another locale, or asks Dataverse another query (compared as written, before {chat_started} and the
  other values go in). Before, only a message's text, a turn's type and name, and the files were compared.
- A replay stops with "judge the test again" when a judge would now be given something else besides the chat: a
  new `expected=`, or a rubric's new steps, labels, kind, scenario, expected outcome, role or files. A new
  threshold, a rubric's pass mark, and which labels pass still need no new call.
- Replays compare masked IDs as just `<id>`, since their numbers depend on the order a run hid them in.
- Recordings made before this version have no locale, Dataverse query or judge input saved: they replay as
  before, and the new comparisons start with the next recording.

## 0.1.0 (2026-12-29)

The first version, built as the code-first sister of csevals.

- Tests are pytest functions (`import csfoundry as cf`): steps for chats, cards and sign-in cards, plain checks,
  and judges from the Azure AI Evaluation SDK. Every run replays the recordings unless `--live` (or `--rejudge`)
  and `CSFOUNDRY_LIVE=1` say otherwise.
- Ten ways to sign in (Direct Line, a test user, an app), and three ways to answer a sign-in card.
- Every check and judge runs, and a test fails at its end with each failed check listed; `critical=False`,
  not-applicable judges, and exit codes that say what to fix first.
- Your own judges in `rubrics.toml` (steps or an answer), on Azure OpenAI or GPT or Claude on Foundry, and Azure
  AI Content Safety; ready-made rubrics in every new project.
- Tool checks over the whole chat, a pass share for expected tools, checks of your own (`cf.check`,
  `cf.trace_of`), and external variables at the start of a chat.
- Tests that change data (`cf.writes`) within limits, and checks of what a chat saved in Dataverse
  (`cf.expect_rows`, `cf.expect_no_rows`, `cf.expect_balanced`).
- Repeats and flaky tests, known defects, severity, and the triage of judged scores.
- Proved live on the public sample agents: a sign-in card answered by single sign-on (CSE-Secure), a Direct Line
  secret, `csfoundry builtin-eval` and `cf.expect_answer_outcome` (Application Insights). csfoundry's CI and the
  example's nightly live run (`pipelines/example-live.yml`) run in Azure DevOps.
- The preflight checks Dataverse and Application Insights only for tests that use them, so a pipeline can run
  only some tests live. `csfoundry selftest` works in a fresh checkout, and a device code nobody approved in time
  says so.
- Files attached to a message, as a chat window sends them: `cf.send(chat, text, files=[...])`. Direct Line
  uploads them, the Agents SDK sends them inside the message, and recordings keep only each file's name, type,
  size and sha256.
- Reports in `share/` (no chat text unless shared) and `private/`, the history and trend, JUnit, calibration
  against a person's grades, and `csfoundry report` to write or compare runs.
- Azure Pipelines (`csfoundry new --pipelines`), Copilot Studio's own evaluation (`csfoundry builtin-eval`), and
  generative answers' outcomes from Application Insights.
- Parallel runs with `pytest -n N`, sharing the judges' budget and the message pacing.
- `csfoundry check` reads the test files, and `csfoundry selftest` runs csfoundry's own tests.
- Five skills for Claude Code, Codex and GitHub Copilot.
