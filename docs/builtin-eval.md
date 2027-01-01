# Copilot Studio's own evaluation, next to csfoundryevals

`csfoundryevals builtin-eval` runs a test set of Copilot Studio's built-in evaluation (the agent's **Evaluation** tab)
through the Power Platform API. Its results become a csfoundryevals run, with the usual reports and a row in the trend.

## Set up once

1. An app registration for the evaluation API, for example `csfoundryevals evaluation` (**Single tenant**):
   - **Authentication** > **Add a platform** > **Mobile and desktop applications** > `http://localhost`, and
     **Allow public client flows**: Yes.
   - **API permissions** > **Add a permission** > **APIs my organization uses** > **Power Platform API** >
     **Delegated permissions**: `CopilotStudio.MakerOperations.Read` and `CopilotStudio.MakerOperations.ReadWrite`.
     Then **Grant admin consent**.
2. The maker who runs the evaluations (`user` below) must be able to edit the agent.
3. To show each test case's question, `[dataverse]` in `csfoundryevals.toml` (read only): csfoundryevals reads it
   from the test case's row. Without it, the test cases are called Q1, Q2 and so on.
4. A test set. Write one from the recorded one-message chats with the agent (a message with files is left out:
   a test set's row can't carry a file):

```powershell
csfoundryevals builtin-eval examples\shop --agent policy --export policy-testset.csv
```

   The CSV has one row per distinct question and leaves `expectedResponse` blank. Review the questions
   and fill in the references for methods that need them. The export leaves out the agent's recorded reply.
   Running the test set asks the agent again. The API does not return the new answer text, so a person's
   grade for the recorded answer cannot be used to grade this run.

   In Copilot Studio: the agent > **Evaluation** > **Create a test set** > upload the file. Give it a name, choose
   its test methods (like **General quality**, which needs no expected answer), and **Save**.

## csfoundryevals.toml

```toml
# For csfoundryevals builtin-eval.
[agents.policy.builtin_eval]
environment_id = "env:POLICY_ENVIRONMENT_ID"
bot_id = "env:POLICY_BOT_ID"                 # the agent's id, in its address: .../bots/<id>/...
tenant_id = "env:POLICY_TENANT_ID"
client_id = "env:POLICY_EVAL_CLIENT_ID"      # the app from step 1
user = "env:POLICY_MAKER"
```

## Run it

```powershell
$env:CSFOUNDRYEVALS_LIVE = "1"
csfoundryevals builtin-eval examples\shop --agent policy --testset "csfoundryevals smoke" --live
```

The first time it shows a device code: sign in as the maker. The sign-in is saved like a test user's. Then
csfoundryevals finds the test set by its name, runs it on the agent's draft (`--published` runs the published agent),
reads the run every 20 seconds until it has finished, and makes a run named `builtin-eval::<question>` for each
test case. Each method is required. Invalid, missing and unknown results show as `n/a`. A case with no
methods, only unavailable results, or a Pass alongside an Invalid stops with exit code 4 and a reason.
A Fail alongside an Invalid remains a failure (exit code 1). An Error takes priority even over a Fail
and stops the case as a service problem (exit code 4). A run that did not complete or returned no cases
also ends with exit code 4.

csfoundryevals' own run on CSE-Policy's draft (2026-12-29) gave two passes, one failure (General quality's abstention
and relevance) and one test stopped by a method's Error, with no reason given: exit code 4, as designed.

What csevals learned with the same API: the published agent may fail every case with "SystemError" while the
draft passes, so csfoundryevals runs the draft unless asked; the API gives no question and no answer text, only each
test case's id and the methods' results; and Microsoft's limits are one run at a time and 20 runs per agent a day,
each using Copilot Credits.
