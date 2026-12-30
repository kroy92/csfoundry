# Security notes

What csfoundryevals keeps safe, how each sign-in method can go wrong, and what limits it.

## What csfoundryevals never does

| Rule | How |
|---|---|
| No IDs or secrets in project files | `csfoundryevals check` refuses an agent's id, a user, a secret, a certificate, a token endpoint or an address written as a value: they must be `env:NAME`. The values come from the project's `.env` (git-ignored) or the pipeline's variables. |
| Nothing secret printed or saved | Everything printed or saved goes through `masking.py`: a GUID becomes `<id-1>`, a sign-in token `<token>`, an e-mail address `<email>`, a secret read with `env:` `<secret>`, the test users and the names in `[privacy] hide_names` `<test user>`. A sign-in card's secure address (`sasUrl`) and a user's Entra id (`aadObjectId`) are dropped. |
| No chat text in shared reports | `runs/<run>/share/` has the checks, the scores and the reasons, but not the chats, unless `[privacy] share_chat_text = true`. The chats and the judge calls are in `runs/<run>/private/`, deleted after `[privacy] keep_private_days`. |
| No attached file in recordings | A file a test attaches (`cf.send(..., files=[...])`) is kept in turns, recordings and reports as its name, type, size and sha256 only. The file itself stays in the project, and the agent gets it only in a live run. |
| No live call by mistake | A live run or a rejudge needs both `--live` (or `--rejudge`) and `CSFOUNDRYEVALS_LIVE=1`; so does `csfoundryevals builtin-eval`. Plain `pytest` and `csfoundryevals selftest` call nothing. |
| No change made twice | A message that may have reached the agent is never sent again. |
| No writes by surprise | The side-effect checks and `cf.read_rows` only read (GET). A test that changes data says so (`cf.writes`), runs live only within `[limits] max_write_tests_per_run` (0 unless the project says) and only with agents that have `writes_allowed = true`. |
| No judge reads a secret | A judge gets the chat masked, as the recordings keep it, and every judge call is saved masked. |
| Only what a replay needs, masked | Besides the chats, a recording keeps, masked, each Dataverse query as the test wrote it and what a judge was given besides the chat (its expected answer, a rubric's settings, scenario and role), so a replay can tell when they change. A file given to a judge (`files=`) is kept as its sha256 only. |

## Threat notes per sign-in method

| `auth` | What csfoundryevals holds | What could go wrong | What limits it |
|---|---|---|---|
| `user_device_code`, `user_browser` | The test user's saved sign-in (MSAL), encrypted for this Windows account (DPAPI), in `%LOCALAPPDATA%\csfoundry\sign-ins` (the old name, so sign-ins saved before the rename still work), outside the project | Anyone running as this Windows account can use the test user's access. A device code sent to you by someone else signs you in for them. | A test user with access to the test agents only. Start device codes only yourself (`csfoundryevals signin`). A sign-in by another account is refused and forgotten. |
| `user_cached` | The same saved sign-in, on a pipeline's self-hosted Windows agent | The agent machine's service account can use it; it expires when unused. | A dedicated agent pool. The preflight stops with exit code 3 and "run csfoundryevals signin" when it has expired; nothing asks for a sign-in unattended. |
| `app_secret` | A client secret in a secret variable | A leaked secret works from anywhere until it expires. | Short expiry; the app has only the agent's API permission; `<secret>` in all output. Prefer the methods below. |
| `app_certificate` | A PEM file with the private key | Whoever can read the file can sign in as the app. | Keep it outside the repository, readable only by the run's account. |
| `app_managed_identity`, `app_workload_identity`, `app_azure_pipelines` | No stored secret | Anyone who can run a pipeline with that service connection or identity. | Limit the service connection to the pipelines that need it, with the fewest roles. |
| `directline_token_endpoint` | Nothing secret: the token endpoint of an agent with secured access off | Anyone who finds the address can chat with the agent. | Only for test agents without private data. It is still `env:` and never printed. |
| `directline_secret` | The Direct Line secret in a secret variable | The secret lets anyone chat with the agent as any user id. | A secret variable; `<secret>` in all output; rotate it (the channel has two secrets). |
| `sign_in = "sso"` | The test user's token for the agent's Token exchange URL | A token sent to the wrong place. | It is sent only when the card asks for exactly `sso_scope`; otherwise no token is sent at all. |
| `sign_in = "token_post"` | A provider's token in a secret variable | Posted to the wrong card. | It goes only to the card's own secure address, which is never saved. |
| `sign_in = "manual"` | Nothing: a person signs in and types the code | Not repeatable, and needs a person. | Refused unless a person is at the keyboard (`pytest -s` in a terminal). |

The judge, Dataverse and Application Insights sign in with azure-identity (`azure_cli` on a laptop, a pipeline
identity in CI), or the judge with an API key from a secret variable. Give each identity only what it needs: the
judge's the role to call its model (and the Foundry project for the safety judges), Dataverse's read access to the
tables the checks read, Application Insights' Monitoring Reader on that resource.

`csfoundryevals builtin-eval` signs a maker in (a saved sign-in, like `user_device_code`) with an app that has only the
delegated `CopilotStudio.MakerOperations` permissions, and reads the test cases' questions from Dataverse (GET).

## How it is tested

The offline tests (`csfoundryevals selftest`) cover each rule: masking (`tests/test_masking.py`), the shared and
private reports (`tests/test_report.py`), the refused and expired sign-ins (`tests/test_sign_in_user.py`,
`tests/test_preflight.py`), the limits on tests that change data (`tests/test_side_effects.py`), the judges
getting the chat masked (`tests/test_judges.py`), and attached files kept as fingerprints only (`tests/test_chat.py`). Before every push, the recordings are scanned for GUIDs, tokens
and e-mail addresses.
