---
name: csfoundryevals-automate
description: Runs csfoundryevals tests for a Copilot Studio agent in Azure Pipelines - a replay on every pull request and a live run every night - and keeps the tests and their sign-ins up to date. Use when the tests pass and should run without a person.
---

# Automate csfoundryevals tests

The six skills, in order: csfoundryevals-setup → csfoundryevals-choose-checks → csfoundryevals-explore →
csfoundryevals-write-tests → csfoundryevals-run-tests → **csfoundryevals-automate**. This is the last one.

## Rules

- Run csfoundryevals as `csfoundryevals`. If it is not found, use `.\.venv\Scripts\csfoundryevals`. If neither
  works, csfoundryevals is not installed: send the person to
  [Start on a new computer](https://github.com/kroy92/csfoundryevals#start-on-a-new-computer).
- Never open, print or copy a `.env` file. Tell the person which names to fill in.
- Ask the person before any live run (`--live`). It talks to the real agent and judge, uses the agent's message
  limit, and costs money.
- In `csfoundryevals.toml`, write IDs, addresses and secrets as `env:NAME`, never as values.
- Some steps only a person can do: make service connections, variable groups, environments and agent pools, and
  sign in. List them for the person, then wait.
- After every change to `csfoundryevals.toml`, run `csfoundryevals check <folder>`.
- A project from before csfoundry became csfoundryevals has `csfoundry.toml` instead: use it, and never add a
  `csfoundryevals.toml` beside it.

## Steps

1. **Write the pipeline.** A new project gets one with `csfoundryevals new <folder> --pipelines`. For a project that
   exists, make one in an empty folder the same way and copy its `azure-pipelines.yml` across. It has two stages:
   - every pull request replays the recordings, offline and free, and shows each test in the Tests tab;
   - every night, and when started by hand, the preflight runs, then the tests run live, and only the run's
     `share` folder is kept.
   Set the names marked "yours": the variable group, the project's folder, csfoundryevals' version, the environment.
   Files the tests attach must keep their bytes on a Linux agent too (each recording keeps their sha256): mark
   their folder binary in `.gitattributes` (`files/** binary`).

2. **Pick a sign-in that needs no person:**
   - Direct Line: the token endpoint or the secret, as a secret variable;
   - an app: `app_azure_pipelines`, through a service connection, with no stored secret;
   - a test user: `user_cached`, on a self-hosted Windows agent where someone ran `csfoundryevals signin` once as the
     agent's service account.

   The judge and Dataverse sign in with `auth = "azure_pipelines"`.

   - In Azure Repos, pull requests run the replay only through a build-validation branch policy on main: the
     `pr:` trigger works for GitHub only.
   - To keep the judge's `auth = "azure_cli"`, run the live steps inside `AzureCLI@2` with the service
     connection. To run only some tests live, run `python -m pytest <test files> --live` from the project's
     folder: the preflight checks only what they use.

3. **List what only the person can do,** then wait: the service connection, a variable group linked to Key Vault
   with every variable in `.env.example`, the environment, and for `user_cached` the agent pool.

4. **One live run at a time:** give the pipeline's environment an Exclusive lock check, so two runs never share
   the agent's message limit. People testing the agent at the same time share it too, and can get a night's run
   throttled (exit code 4). Tests that change data run live only within `[limits] max_write_tests_per_run`.
   Cap what a night may spend on judges with `[judge] max_calls_per_run` and `max_tokens_per_run`; a run that
   reaches either ends with exit code 5.

5. **Keep the reports:** the pipeline publishes the run's `share` folder (no chat text unless the project says
   `[privacy] share_chat_text = true`). Never publish `private`.

6. **Keep the tests up to date:**
   - When the agent changes, record the changed tests again (csfoundryevals-run-tests, step 2).
   - For each new bug, add a test that would have caught it (csfoundryevals-write-tests); mark a bug that won't be
     fixed soon with `cf.known_defect`.
   - Remove the tests of features that are gone.

7. **Look after access:** renew test-user sign-ins before they expire (`csfoundryevals signin`), rotate secrets, and
   check that each identity still has only the roles it needs.

8. **When the project ends:** remove the test apps, secrets, test users and test data, and delete old run
   folders.

Done when the pull-request replay passes and a nightly run ends with an exit code the pipeline shows.

## When you finish

Tell the person, in a few short lines:

- What you did, and which files changed.
- Next: **csfoundryevals-run-tests**, when a nightly run fails. **csfoundryevals-write-tests**, for new tests.
- To improve this step: the [CI guide](https://github.com/kroy92/csfoundryevals/blob/main/docs/ci.md) has every setting.
  If a pipeline sign-in fails (exit code 3), use **csfoundryevals-setup**.
- What only they can do now, if anything.
