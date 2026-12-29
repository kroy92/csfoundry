# Changelog

## Unreleased

- Labels that pass or fail, like Copilot Studio's Custom test method: an answer rubric's labels can each be a
  table with a `name`, a `description` and `pass`. The judge sees what each label means, the label it picks
  decides, and the test gives no `expected=` (`cf.judge(chat, "scope")`). A replay grades the saved label again
  when `rubrics.toml` changes which labels pass, and `csfoundry check` checks label tables.
- New projects get the ready-made `scope` rubric: answered, declined, overstepped or missed.
- Rubrics with plain-text labels, and every other rubric, give their judge the same words as before, so
  existing projects and recordings don't change.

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
