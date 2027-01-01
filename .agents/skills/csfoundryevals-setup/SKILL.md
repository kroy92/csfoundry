---
name: csfoundryevals-setup
description: Start here to test a Copilot Studio agent with csfoundryevals, which tests agents with short Python tests and judges answers with the Azure AI Evaluation SDK. Plans what to test, makes the test project and gets every sign-in and the judge working. Use when someone wants to test or evaluate an agent with csfoundryevals and has no project yet, or when a sign-in stops working.
---

# Set up csfoundryevals

The six skills, in order: **csfoundryevals-setup** → csfoundryevals-choose-checks → csfoundryevals-explore →
csfoundryevals-write-tests → csfoundryevals-run-tests → csfoundryevals-automate.
This is the first one. It ends when csfoundryevals can sign in to the agent and to the judge.

## Rules

- Run csfoundryevals as `csfoundryevals`, and pytest as `pytest`. If they are not found, use
  `.\.venv\Scripts\csfoundryevals` and `.\.venv\Scripts\pytest`. If neither works, csfoundryevals is not installed:
  send the person to [Start on a new computer](https://github.com/kroy92/csfoundryevals#start-on-a-new-computer).
- Never open, print or copy a `.env` file. Tell the person which names to fill in.
- Ask the person before any live run (`--live`). It talks to the real agent and judge, uses the agent's
  message limit, and costs money. It also needs `CSFOUNDRYEVALS_LIVE=1`.
- In `csfoundryevals.toml`, write IDs, addresses and secrets as `env:NAME`, never as values.
- Some steps only a person can do: publish or share the agent, make app registrations, give consent, sign in.
  List them for the person, then wait.
- After every change to `csfoundryevals.toml`, run `csfoundryevals check <folder>`.
- A project from before csfoundry became csfoundryevals has `csfoundry.toml` instead: use it, and never add a
  `csfoundryevals.toml` beside it.

## Steps

1. **Look for a project.** A csfoundryevals project is a folder with a `csfoundryevals.toml` file, or
   `csfoundry.toml` if it was made before csfoundry became csfoundryevals. If there is one, run
   `csfoundryevals check <folder>`, fix what it reports, and go to step 8.

2. **Ask what to test.** Ask the person:
   - What does the agent do, in one sentence?
   - What are its main tasks?
   - What must it never do? (For example: answer questions off its topic, promise a refund, use a certain tool.)
   - Which tasks must always pass before it can be released?
   - Does it read files people attach (file uploads)? If so, which kinds, and what does it do with them?

3. **Find out how to reach the agent.** Ask the person to look in Copilot Studio at the agent's
   Settings > Security > Authentication, and at "Require secured access". Then pick the sign-in method:

   | The agent in Copilot Studio | Method (`auth`) |
   |---|---|
   | No authentication, "Require secured access" off | `directline_token_endpoint` |
   | No authentication, "Require secured access" on | `directline_secret` |
   | Authenticate with Microsoft | `user_device_code` (on a laptop) or `user_cached` (in a pipeline) |
   | Authenticate manually, with a sign-in card in the chat | `directline_secret`, plus `sign_in` (see the [sign-in guide](https://github.com/kroy92/csfoundryevals/blob/main/docs/sign-in.md)) |
   | Built on the Microsoft Copilot harness (it has no Direct Line) | `user_device_code`, as a signed-in test user; an `app_` method only where the environment allows app-only access |

   Only the Agents SDK (the `user_` and `app_` methods) shows which tools the agent used.

4. **Make the project** in a new folder, named after the agent:

   ```powershell
   csfoundryevals new <folder> --auth <method>
   ```

   It writes `csfoundryevals.toml` (one agent, called `agent`), `rubrics.toml` (ready-made judges to change or copy),
   `tests\test_agent.py`, `.env.example`, `pytest.ini` and `.gitignore`. (`--pipelines` adds an Azure Pipelines
   file; csfoundryevals-automate uses it later.)

5. **Write the plan.** In the project folder, write `test-plan.md` with the answers from step 2, under four
   headings: What the agent does, Main tasks, Must never, Must pass. Add a fifth heading, Check by hand, for
   what csfoundryevals can't test: Teams-only or Microsoft 365 Copilot-only behaviour, and voice
   ([what csfoundryevals can't test](https://github.com/kroy92/csfoundryevals/blob/main/docs/cant-test.md)). Copy the
   one-sentence answer into the agent's `role` in `csfoundryevals.toml`: the agent judges read it as the agent's
   instructions.

6. **List what only the person can do,** then wait until they say it is done:
   - Publish the agent. csfoundryevals talks to the published agent.
   - Share the agent with the test user or app, if the method uses one.
   - For a test user or an app: make the app registration and give consent (the [sign-in guide](https://github.com/kroy92/csfoundryevals/blob/main/docs/sign-in.md) lists what each method needs).
   - Copy `.env.example` to `.env` in the project folder and fill in every value.

7. **Set up the judge.** The judge scores answers a rule can't check. In `csfoundryevals.toml`, under `[judge]`:
   - `endpoint` as `env:JUDGE_ENDPOINT`: the address of an Azure OpenAI or Microsoft Foundry resource;
   - `deployment`: the name of a model deployment in it;
   - for a reasoning model, `reasoning_model = true` and `api_version = "2025-04-01-preview"` (the SDK's own
     default is too old for them);
   - `auth = "azure_cli"` on a laptop: the person runs `az login` once;
   - `max_calls_per_run` and `max_tokens_per_run`, the most judge calls and tokens one run may use;
   - for the safety judges only, `project = "env:FOUNDRY_PROJECT_ENDPOINT"`, the Foundry project's endpoint.

   Keep `[limits] max_messages_per_minute` at 8 or lower on a trial environment. `csfoundryevals new` also writes
   `[defaults] severity` and `[triage] critical_phrases`: the words in a judge's reason that make a low score a
   likely defect. Change them to fit the agent.

   **Only if the agent needs them:**
   - It saves data (a ticket, a record) in Dataverse: add `[dataverse]` with `url = "env:DATAVERSE_URL"`, read
     only. A test that changes data runs live only with `writes_allowed = true` on a test agent, within
     `[limits] max_write_tests_per_run` (0 unless you raise it). Use a test environment whose data can be thrown
     away.
   - To read generative answer events, set `app_id` in `[app_insights]`. Use one question per chat.
     The query identifies the chat. It cannot tie an event to a particular reply, even after recording
     again. A required live `expect_answer_outcome` stops with code 4. An optional one shows `n/a`.
   - Its replies may say the test user's display name: name the variable that holds it in
     `[privacy] hide_names`, so it is hidden from everything saved.

8. **Check that it all works,** without chatting:

   ```powershell
   csfoundryevals check <folder>
   csfoundryevals doctor <folder>
   csfoundryevals signin <folder>
   csfoundryevals check <folder> --preflight
   ```

   `csfoundryevals signin` is only for the `user_` methods: it shows a device code, and the person signs in as the
   test user. `doctor` shows which values are set, never the values. If the preflight ends with exit code 3, a
   sign-in failed: the [sign-in guide](https://github.com/kroy92/csfoundryevals/blob/main/docs/sign-in.md) says what
   each method needs.

Done when `csfoundryevals check <folder> --preflight` ends with exit code 0.

## When you finish

Tell the person, in a few short lines:

- What you did, and which files changed.
- Next: **csfoundryevals-choose-checks**, to choose how to test each task from what the agent is built from.
- To improve this step: if the Copilot Studio skills are installed, `detect-mode` can read the agent's sign-in
  setting for you. [How csfoundryevals works](https://github.com/kroy92/csfoundryevals/blob/main/docs/how-csfoundry-works.md) explains a run step by step.
- What only they can do now, if anything.
