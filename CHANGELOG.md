# Changelog

## Unreleased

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
