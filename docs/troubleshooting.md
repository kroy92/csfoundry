# Troubleshooting

Every run ends with an exit code (README.md) and says what went wrong, in pytest's output and in
`runs/<run>/share/summary.md`. Find the code, then the message. Codes 2 to 5 are problems with the test or a
service, never the agent's failure; 1 is the agent's failure.

## 2: a mistake in the settings or a test

| Message | What to do |
|---|---|
| `The settings have problems:` and lines like `csfoundry.toml [agents.policy]: unknown setting 'tokn_endpoint' (did you mean 'token_endpoint'?)` | Fix that setting, then run `csfoundry check <folder>`. It also reads the test files: unknown `cf.` names, agents and judges. |
| `A live run calls the real agents and judges, so it needs CSFOUNDRY_LIVE=1 as well as --live` | Set `$env:CSFOUNDRY_LIVE = "1"` in this terminal, or the pipeline's variable. |
| `setup: this test has no recording yet; record it with pytest --live --record` | Record the test once, live. |
| `setup: turn N sends ..., but the recording sent ...; record the test again ...` | The test changed: record it again. When both sides name the same file with another `sha256`, the file itself changed (its line endings too): put it back, or record again, and mark the files binary in `.gitattributes` (`files/** binary`). |
| `setup: the file files/a.pdf is not in the project's folder` | Put the file there, or fix its path in `files=`: paths start at the project's folder. |
| `setup: this test changes data (...), but the run has reached [limits] max_write_tests_per_run = N` | Run fewer such tests, or raise the limit if the test data allows it. |
| `setup: this test changes data (cf.writes), but agent X has no writes_allowed = true` | Set `writes_allowed = true` on that agent, only if it is a test agent whose data can be thrown away. |
| `setup: the card can't be sent: ...` | A box rule of the card (required, pattern, range): the test fills it in wrongly, as a chat window would refuse. |
| `--repeat runs each test again against the real agents, so it needs --live, and not --record` | Use `--repeat` only with `--live`. |

## 3: a sign-in or the preflight

| Message | What to do |
|---|---|
| `The preflight found problems:` and `... is not set` | Add the variable to the project's `.env` (copy `.env.example`) or the pipeline's variables. `csfoundry doctor` lists them all. |
| `sign-in: there is no saved sign-in for the agent's test user, or it has expired; run csfoundry signin` | Run `csfoundry signin <folder>`. In a pipeline (`user_cached`), run it on the agent machine as its service account. |
| `sign-in: that was another account than the test user` | Sign in again with the account in the agent's `user` setting. |
| `sign-in: the agent refused the sign-in (401)` or `(403)` | Share the agent with the test user or the app, check the app's API permission and admin consent, and publish the agent. |
| `sign-in: AADSTS...` | Microsoft Entra ID's own message: its code says what to fix (AADSTS7000215 is a wrong secret). |
| `sign-in: the judge's service refused the sign-in (...)` with "Token tenant does not match resource tenant" | The Azure CLI signed in to another tenant: `az login --tenant <the judge's tenant>`, or set the judge's `tenant_id`. |
| `sign-in: the SSO token exchange did not work: ...` (412) | The agent could not swap the test user's token. Set its service provider to "Microsoft Entra ID V2 with client secrets", check that the Token exchange URL is the scope in `sso_scope`, and publish again ([sign-in.md](sign-in.md)). |
| `sign-in: manual sign-in needs a person at the keyboard (run pytest with -s)` | Run it yourself in a terminal with `pytest -s`, or answer the card with `sso` or `token_post`. |

## 4: csfoundry could not talk to the agent, the judge or a service

| Message | What to do |
|---|---|
| `throttled: too many requests (429)`, or `service: the agent was throttled (...), so the test stopped` | The environment's message limit was reached (trial and developer environments allow about 10 generative answers a minute). Lower `[limits] max_messages_per_minute` (it holds across `-n` workers), or wait and run again. |
| `timeout: the agent did not finish its reply in time` | Raise the agent's `turn_timeout_s`, or the step's `timeout_s=` for a slow tool. |
| `not found: no agent answers at this address (404)` | Check the environment id and schema name, the connection URL, or the token endpoint; publish the agent. |
| the same 404 (or 405) with an app sign-in, while a signed-in user reaches the agent | App-only access isn't open: the agent must be set to No authentication and shared with the app, and the environment must allow app-only (S2S) access ("App-only S2S access is not enabled for this environment"). |
| `service: the service failed (5xx)` | A problem on the service's side: run again later. |
| `connection: could not reach ...` | Check the network, a proxy, or the address in the settings. |
| `refused: the service refused the request (400): ... MessageSizeTooBig ...` | Direct Line takes at most 4 MB of files in one message: attach smaller or fewer files. |
| `judge: relevance failed: ...` | The judge failed: check its deployment, its quota and `csfoundry check --preflight`. |
| a built-in evaluation method with `error SystemError` | Copilot Studio's own evaluation failed on that case; it often does on the published agent, so run the draft (leave out `--published`). |

## 5: the judges' budget

| Message | What to do |
|---|---|
| `budget: the judge's N calls for this run are used up ([judge] max_calls_per_run)` | Raise `max_calls_per_run`, or run fewer tests or judges. |
| `budget: the judges have used N tokens in this run ([judge] max_tokens_per_run = M)` | Raise `max_tokens_per_run`, or run fewer tests or judges. |

## 1: a test did not pass

Read the test's lines in pytest's output: every failed check, with what was expected and what was found. Then
`share/summary.md`, and `private/report.html` for each test's checks, judges and chat timeline. Every question a
judge was asked, and its whole answer, is in `private/judge_calls/`, linked from the private report.

- A score below full marks is marked "needs review", a likely defect fails only a critical test.
- A test whose repeats disagree is flaky (`--repeat`).
- A known defect that passes fails the run: the bug may be fixed, so remove `cf.known_defect`.
- A judge marked n/a could not apply (like groundedness for a reply with no sources): it neither passes nor fails.

## Other things

- `csfoundry doctor <folder>` shows the versions, each sign-in and which variables are set, without calling
  anything or showing any value.
- Windows prints `?` for some characters in a pipeline log; the reports keep them.
- azure-ai-evaluation's plain maths judges (bleu, gleu, meteor) download word data from the internet the first
  time they run.
