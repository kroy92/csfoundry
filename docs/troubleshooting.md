# Troubleshooting

Every run ends with an exit code (README.md) and says what went wrong, in pytest's output and in
`runs/<run>/share/summary.md`. Find the code, then the message. Codes 2 to 5 are problems with the test or a
service, never the agent's failure; 1 is the agent's failure.

## 2: a mistake in the settings or a test

| Message | What to do |
|---|---|
| `The settings have problems:` and lines like `csfoundryevals.toml [agents.policy]: unknown setting 'tokn_endpoint' (did you mean 'token_endpoint'?)` | Fix that setting, then run `csfoundryevals check <folder>`. It also reads the test files: unknown `cf.` names, agents and judges. |
| `A live run calls the real agents and judges, so it needs CSFOUNDRYEVALS_LIVE=1 as well as --live` | Set `$env:CSFOUNDRYEVALS_LIVE = "1"` in this terminal, or the pipeline's variable. |
| `setup: this test has no recording yet; record it with pytest --live --record` | With approval, record the test once live. For a required telemetry check, read the code 4 guidance first. |
| Two selected tests use the same recording | Select the test once and omit `--dist=each` when recording. If different tests clash, rename one test, file or parameter. Run the full suite so a filter cannot hide the clash. |
| A judge cannot verify which reply it judged after a local button | A click that sends nothing now uses no judge call. Later saved verdicts may have moved. Back up the recording and, with approval for judge calls, rejudge just that test with `--rejudge --record`. |
| `expect_answer_outcome` needs one question | Use a fresh chat and send exactly one question. See code 4 for the separate limit on what telemetry can prove. |
| `setup: turn N sends ..., but the recording sent ...; record the test again ...` | The test changed (its text, a card's values or an event's value): record it again. A value that changes from run to run, like today's date, never matches a recording: give the test a fixed value. When both sides name the same file with another `sha256`, the file itself changed (its line endings too): put it back, or record again, and mark the files binary in `.gitattributes` (`files/** binary`). |
| `setup: chat N was recorded in locale 'X', not 'Y'; record the test again ...` | The test opens the chat in another locale than its recording: give `cf.start` the recording's locale, or record again. |
| `setup: Dataverse read N asks ..., but the recording asked ...; record the test again ...` | The test's query changed: record it again. Queries are compared as written, before `{chat_started}` and the other values go in. |
| `setup: judge call N (name) was recorded with another expected answer` (or rubric in rubrics.toml, scenario, expected outcome, agent's role, files) `; judge the test again with pytest --rejudge --record` | The recorded verdict is about something else: with `CSFOUNDRYEVALS_LIVE=1`, run `pytest <the test> --rejudge --record`, which calls only the judges. A new threshold, a rubric's pass mark, or which labels pass need no new call. |
| `setup: judge call N (name) was recorded before csfoundryevals kept the agent's role` (or `its files in order`) `; judge the test again with pytest --rejudge --record` | `task_adherence`, `intent_resolution`, `tool_call_accuracy` and rubrics that read `role` are given the agent's role; rubrics that read `files` are given the files in order. An older recording didn't keep them, so it can't show that its verdict is about the same. Back up the recording and, with approval for judge calls, run `pytest <the test> --rejudge --record` with `CSFOUNDRYEVALS_LIVE=1`. |
| `setup: the file files/a.pdf is not in the project's folder` | Put the file there, or fix its path in `files=`: paths start at the project's folder. |
| `setup: this test changes data (...), but the run has reached [limits] max_write_tests_per_run = N` | Run fewer such tests, or raise the limit if the test data allows it. |
| `setup: this test changes data (cf.writes), but agent X has no writes_allowed = true` | Set `writes_allowed = true` on that agent, only if it is a test agent whose data can be thrown away. |
| `setup: the card can't be sent: ...` | A box rule of the card (required, pattern, range): the test fills it in wrongly, as a chat window would refuse. |
| `--repeat runs each test again against the real agents, so it needs --live, and not --record` | Use `--repeat` only with `--live`. |
| `setup: pip still has the old csfoundry package beside csfoundryevals. ...` | Its pytest plugin would load too. Run `pip uninstall -y csfoundry csfoundryevals`, then install csfoundryevals again ([Coming from csfoundry](../README.md#coming-from-csfoundry)). |

## 3: a sign-in or the preflight

| Message | What to do |
|---|---|
| `The preflight found problems:` and `... is not set` | Add the variable to the project's `.env` (copy `.env.example`) or the pipeline's variables. `csfoundryevals doctor` lists them all. |
| `sign-in: there is no saved sign-in for the agent's test user, or it has expired; run csfoundryevals signin` | Run `csfoundryevals signin <folder>`. In a pipeline (`user_cached`), run it on the agent machine as its service account. |
| `sign-in: that was another account than the test user` | Sign in again with the account in the agent's `user` setting. |
| `sign-in: the agent refused the sign-in (401)` or `(403)` | Share the agent with the test user or the app, check the app's API permission and admin consent, and publish the agent. |
| `sign-in: AADSTS...` | Microsoft Entra ID's own message: its code says what to fix (AADSTS7000215 is a wrong secret). |
| `sign-in: the judge's service refused the sign-in (...)` with "Token tenant does not match resource tenant" | The Azure CLI signed in to another tenant: `az login --tenant <the judge's tenant>`, or set the judge's `tenant_id`. |
| `sign-in: the SSO token exchange did not work: ...` (412) | The agent could not swap the test user's token. Set its service provider to "Microsoft Entra ID V2 with client secrets", check that the Token exchange URL is the scope in `sso_scope`, and publish again ([sign-in.md](sign-in.md)). |
| `sign-in: manual sign-in needs a person at the keyboard (run pytest with -s)` | Run it yourself in a terminal with `pytest -s`, or answer the card with `sso` or `token_post`. |

## 4. A service problem or missing or ambiguous evidence for a required check

Read the reason before retrying. A service can recover and a late event can arrive. Neither
proves which reply produced an event. The required shop check uses one question per chat, but
the query can still identify only the chat. Recording again or rejudging cannot add the missing
link. Keep that requirement open. An older recording can replay with a warning.

| Message | What to do |
|---|---|
| `throttled: too many requests (429)`, or `service: the agent was throttled (...), so the test stopped` | The environment's message limit was reached (trial and developer environments allow about 10 generative answers a minute). Lower `[limits] max_messages_per_minute` (it holds across `-n` workers), or wait and run again. |
| `timeout: the agent did not finish its reply in time` | Raise the agent's `turn_timeout_s`, or the step's `timeout_s=` for a slow tool. |
| Application Insights timed out or gave an unreadable or incomplete answer | Check the service and access. A temporary fault may clear. An optional check shows `n/a` for missing evidence, a timeout, a failed connection or a service error. A sign-in or setup problem still stops it. |
| The wait ended before the first query or a retry | Preparation, sign-in or waiting used the time left. A longer wait may allow a read. Zero allows one normal read. |
| `service: judge safe: Message N has ... characters, but Azure AI Content Safety rates at most 10000, so it was not rated.` | A `content_safety` rubric rates a message whole or not at all. Check why the reply is so long. An optional check (`critical=False`) shows `n/a` instead. |
| A built-in method gave no usable verdict | Open the evaluation in Copilot Studio. Check each required method, even if another method passed. |
| `not found: no agent answers at this address (404)` | Check the environment id and schema name, the connection URL, or the token endpoint; publish the agent. |
| the same 404 (or 405) with an app sign-in, while a signed-in user reaches the agent | App-only access isn't open: the agent must be set to No authentication and shared with the app, and the environment must allow app-only (S2S) access ("App-only S2S access is not enabled for this environment"). |
| `service: the service failed (5xx)` | A problem on the service's side: run again later. |
| `connection: could not reach ...` | Check the network, a proxy, or the address in the settings. |
| `refused: the service refused the request (400): ... MessageSizeTooBig ...` | Direct Line takes at most 4 MB of files in one message: attach smaller or fewer files. |
| `judge: relevance failed: ...` | The judge failed: check its deployment, its quota and `csfoundryevals check --preflight`. |
| `judge: relevance's turn verdicts don't match the chat's turns (verdicts: N, turns: M); judge the test again ...` | The recording judged a whole chat that csfoundryevals now splits into turns differently (like a reply that came after a wait or a sign-in): run `pytest <the test> --rejudge --record`. |
| a built-in evaluation method with `error SystemError` | Copilot Studio's own evaluation failed on that case; it often does on the published agent, so run the draft (leave out `--published`). |
| `The built-in evaluation ended Failed with 0 test case results.` (or Cancelled, Abandoned, Deleted) | Copilot Studio's run did not complete or gave no results, so it proves nothing: open the run in the agent's Evaluation tab, then run again. |

## 5: the judges' budget

| Message | What to do |
|---|---|
| `budget: the judge's N calls for this run are used up ([judge] max_calls_per_run)` | Raise `max_calls_per_run`, or run fewer tests or judges. |
| `budget: the judges have used N tokens in this run ([judge] max_tokens_per_run = M)` | Raise `max_tokens_per_run`, or run fewer tests or judges. |

## 1: a test did not pass

Read the test's lines in pytest's output: every failed check, with what was expected and what was found. Then
`share/summary.md`, and `private/report.html` for each test's checks, judges and chat timeline. Every question a
judge was asked, and its whole answer, is in `private/judge_calls/`, linked from the private report.

- A score below full marks is marked "needs review", a likely defect fails only a critical test. A turn of a
  whole chat that could not be judged is not triaged.
- `answer_cards: the agent's latest reply has no card that asks something`: the card the test answers never came.
  Check the agent. If the step can end without a card, give `stop_when_text=` the reply that ends it.
- A test whose repeats disagree is flaky (`--repeat`).
- A known defect that passes fails the run: the bug may be fixed, so remove `cf.known_defect`.
- A judge marked n/a could not apply (like groundedness for a reply with no sources): it neither passes nor fails.
- `judge relevance: The agent sent no reply to judge.` (or coherence, fluency): the step got no reply, or only a
  sign-in card. Check the agent, or answer the card with `cf.sign_in` before judging.
- A whole chat's reason "No reply to judge for: '...'" names messages the agent gave no reply; they aren't judged.
  Check such a step's reply with a plain check when the agent must answer it.
- `expect_tool_args: ... No one call had them all.`: each argument was in some call, but no one call had them
  all; the reason lists each call's arguments.
- `expect_no_error: Expected no error reply in chat 2 ...` or `... after turn N, the last turn the test checked
  itself`: an On Error reply came in a chat, or in turns, that the test's own `expect_no_error` didn't look at.

## Other things

- `csfoundryevals doctor <folder>` shows the versions, each sign-in and which variables are set, without calling
  anything or showing any value.
- Windows prints `?` for some characters in a pipeline log; the reports keep them.
- azure-ai-evaluation's plain maths judges (bleu, gleu, meteor) download word data from the internet the first
  time they run.
