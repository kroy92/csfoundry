# CI guide (Azure Pipelines)

Two kinds of pipeline use csfoundryevals: csfoundryevals' own checks, and the pipeline of a repository that tests
its agent.

## csfoundryevals itself

`pipelines/csfoundry-ci.yml` runs on every pull request to main and on main itself, on Windows and Linux: lint and
format, the offline tests (nothing is called), the example project checked and replayed, and the wheel installed
in a clean folder, where it makes a project with `csfoundryevals new --pipelines` and checks it. Packages come only from
the approved feed (`PIP_INDEX_URL`), which answers without a sign-in, so Microsoft-hosted agents can use it.

```powershell
az pipelines create --name "csfoundryevals CI" --repository csfoundryevals --repository-type tfsgit --branch main --yml-path pipelines/csfoundry-ci.yml --org https://dev.azure.com/<organization> --project <project>
```

## A repository that tests its agent

`csfoundryevals new <folder> --pipelines` writes `azure-pipelines.yml` into the project. It names every variable the
project uses, because Azure Pipelines gives a script its secret variables only when they are named. Set the names
marked "yours" in it.

| Stage | When | What it does |
|---|---|---|
| replay | Every pull request | Installs csfoundryevals, runs `csfoundryevals check`, and replays every test. Each test shows in the Tests tab (`share/junit.xml`). No secrets, nothing is called. |
| live | Nightly, or started by hand | `csfoundryevals check --preflight`, then `csfoundryevals run --live`. Each test shows in the Tests tab, and the run's `share` folder (never `private`) is kept as an artifact. |

- **Where csfoundryevals comes from.** The `csfoundrySource` variable: its repository at a version you have tried. The
  packages it needs come only from the approved feed.
- **Check the evidence.** A required `expect_answer_outcome` needs one question per chat (code 2 otherwise).
  Current Application Insights events cannot prove which reply they describe, so the live shop check stops
  with code 4. A passing replay of older evidence does not prove a live match. Optional checks show `n/a`.
  Skips and interruptions keep the old recording. A skipped teardown preserves the test's result.
- **Run the full replay in CI.** Files with the same name in different folders or parameters such as
  `a/b` and `a:b` can give two tests the same recording path. Rename one test, file or parameter.
  Two plain pytest tests can share names. Collection catches direct clashes. A helper can open the first
  chat, so each worker also checks before using a recording. If a chat test shares a path with a plain
  test, give them distinct names too. The runner cannot know in advance whether the other test will
  use a helper. A path filter or `-k` can hide the other
  test. Select each recording test once and leave out `--dist=each`, which asks every worker
  to run every test. A live repeat without recording can still run the same test again.
- **The variables.** Keep the project's IDs and secrets in a variable group linked to Key Vault (`csfoundryevals-tests`
  in the file).
- **Attached files.** A replay compares the sha256 of each file a test attaches with its recording, so the files
  need the same bytes on a Linux agent as where they were recorded: mark their folder binary in
  `.gitattributes` (`files/** binary`).
- **One live run at a time.** The live stage is a deployment job to an environment. Give that environment an
  **Exclusive lock** check (Pipelines > Environments > Approvals and checks), so two runs never share the agent's
  message limits. Tests that change data run live only within `[limits] max_write_tests_per_run`.
- **What is published.** The run's `share` folder: `summary.md`, `report.html`, `run.json`, `results.json` and
  `junit.xml`, with no chat text unless `[privacy] share_chat_text = true`. The chats and the judge calls stay in
  `private` on the agent.

| The agent's sign-in | What the live stage needs |
|---|---|
| Direct Line (`directline_token_endpoint`, `directline_secret`) | Any agent pool; the token endpoint or secret as a secret variable. |
| A signed-in test user (`user_cached`) | A self-hosted Windows agent whose service account ran `csfoundryevals signin` once; the saved sign-in is encrypted for that account. |
| An app (`app_azure_pipelines`) | Any agent pool; a service connection with workload identity federation, its ids as variables. No stored secret. |
| The judge, Dataverse and Application Insights (`auth = "azure_pipelines"`) | The same kind of service connection, with only the roles they need. |

### What a real live run taught (the example's `pipelines/example-live.yml`)

The example project runs live every night in Azure DevOps, as `pipelines/example-live.yml`. It follows the live stage
above, and it showed these:

- **Pull requests in Azure Repos.** Azure Repos ignores a pipeline's `pr:` trigger: a pull request runs the replay
  only through a build-validation branch policy on main (Repos > Branches > main > Branch policies). GitHub uses the
  trigger.
- **The judge without `azure_pipelines` settings.** Keep `auth = "azure_cli"` in `csfoundryevals.toml` and run the live
  step inside the `AzureCLI@2` task with the service connection: it signs the Azure CLI in, and the judge's sign-in
  works as it does on a laptop. The service connection can use a user-assigned managed identity with a federated
  credential, given only the judge's roles (Cognitive Services OpenAI User on the judge's resource, and Foundry User
  for the safety judges' project).
- **Only some tests live.** From the project's folder, `python -m pytest tests/test_policy.py tests/test_classic.py
  --live` runs just those files; the preflight then checks only the agents and services they use. The example runs
  its Direct Line agents only, because the Agents SDK agents need a saved user sign-in on a self-hosted agent.
- **The first run asks for permission** to use the variable group, the service connection and the environment.
  Permit them once on the run's page, or beforehand (Pipelines > the resource > Pipeline permissions).
- **The environment's message limit is shared.** The Exclusive lock keeps two pipeline runs apart, but people
  testing the agents at the same time share the environment's limit too. Their messages can get the night's run
  throttled: exit code 4, a service problem, not the agent's failure.

Each pipeline run starts with an empty `runs` folder, so the trend in its report has one row. Keep the trend with
the reports artifacts, or run live from one self-hosted agent whose workspace is kept.

To try the steps of a live run on your own computer first:

```powershell
csfoundryevals doctor examples\shop
csfoundryevals check examples\shop --preflight
csfoundryevals run examples\shop
```
