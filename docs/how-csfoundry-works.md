# How csfoundryevals works

This page follows one run from start to end, and names the file that does each part.

## The pieces

| File | Its job |
|---|---|
| `project.py`, `check_project.py`, `checked_project.py` | Find the project, read `csfoundryevals.toml`, and find its mistakes (and those in `rubrics.toml` and `grades.csv`). `env:NAME` values come from environment variables. |
| `sign_in_methods.py` | Every way an agent signs in, and what each one needs. |
| `masking.py` | Hide secrets, tokens, IDs, e-mail addresses and test users in everything printed or saved. |
| `directline.py`, `agents_sdk.py` | The two channels to an agent: Direct Line 3.0, and the Agents SDK's `CopilotClient`. |
| `sign_in_user.py`, `sign_in_app.py` | Sign in as the agent's test user (MSAL), or as an app, the judge or Dataverse (azure-identity). |
| `preflight.py` | Before a live run: every variable is set, every sign-in gives a token, and the judge answers. Before a rejudge: only the judge. |
| `run.py` | The run's state: replay, live, record or rejudge, the project, and what each test did. |
| `chat.py`, `card_steps.py`, `sign_in_cards.py` | The steps a test calls: `cf.start`, `cf.send`, `cf.press`, `cf.sign_in` and the rest. |
| `attached_files.py` | The files a test attaches with `cf.send(..., files=[...])`: each one inside the message, and in turns and recordings only its name, type, size and sha256. |
| `card_presses.py` | What a chat window sends when a card's button is pressed or a rich card's button is clicked, with the boxes' values and rules. |
| `trace.py`, `trace_tools.py`, `cards.py` | Read a chat's turns: messages, cards, quick replies, citations, tool calls, events and timings. |
| `checks.py`, `checks_cards_tools.py`, `checks_tools.py`, `similarity.py` | The plain checks, `expect_...`, and `cf.check` for a check of your own. |
| `foundry_inputs.py`, `judges.py`, `verdicts.py` | `cf.judge` follows waits and sign-in back to the question (with no question before them, it reads the latest step). It grades the reply so far, including its cards and citations. Plain checks keep looking at the latest step. |
| `whole_chats.py` | A whole chat as the SDK's conversation (`whole_chat=True`): each thing sent and the agent's whole reply to it, a reply that came in a later wait or after a sign-in included; the messages with no reply to judge are named, not judged. |
| `rubrics.py`, `rubric_judges.py`, `judge_models.py`, `content_safety.py` | Your own judges: read rubrics.toml, give the judge model what a rubric reads, ask it (Azure OpenAI, or GPT or Claude on Foundry), and read its form. |
| `judge_records.py` | Save masked calls and match them on replay. New results include the chat number and first and last turns judged. Old results can only be checked against the fields they have. |
| `check_judges.py` | Check the named judges, `[content_safety]` and rubrics.toml, beside `check_project.py`. |
| `dataverse.py` | `cf.read_rows`: read what a chat saved in Dataverse, GET only. |
| `app_insights.py` | `cf.expect_answer_outcome` looks for events in a single-question chat. Time can filter rows but cannot prove which reply produced an event. |
| `builtin_eval.py` | `csfoundryevals builtin-eval`: a test set of Copilot Studio's own evaluation, run through the Power Platform API, as a csfoundryevals run. |
| `run_end.py` | The end of a run: its exit code, the flaky tests, the history and the reports; in a parallel run, the results the workers left. |
| `shared.py` | What the workers of a parallel run (`pytest -n`) share through a small file in the run folder: the judges' calls and tokens, the tests that changed data, and the pacing of messages. |
| `outcomes.py` | How each test ends: failed checks, known defects, the triage of judged scores, and flaky tests found by repeats. |
| `side_effects.py` | `cf.writes` and the limits on tests that change data, and the checks of what a chat saved: `expect_rows`, `expect_no_rows`, `expect_balanced`. |
| `recordings.py` | Save and load each test's recording. |
| `pytest_plugin.py` | Connects all of this to pytest: options, preflight, recordings, exit code and reports. |
| `report.py`, `report_summary.py`, `report_html.py`, `timeline.py` | The run's files in `share/` and `private/`: `summary.md`, `report.html` (the private one with each chat as a timeline), `run.json`, `results.json` and `chats.json`. In a rejudge, each judge's old and new verdict side by side. |
| `history.py`, `junit.py`, `calibration.py` | The project's history (`runs/history.jsonl` and `runs/trend.csv`), `junit.xml`, and how often each judge agrees with a person's `grades.csv`. |
| `cli.py`, `cli_run.py`, `cli_doctor.py` | The `csfoundryevals` command: `cli_run.py` runs the tests, writes or compares reports and runs the built-in evaluation, `cli_doctor.py` shows what a project would use. |
| `templates/` | What `csfoundryevals new` writes (`project/`, and `pipelines/azure-pipelines.yml` with `--pipelines`), and the skills. |
| `csfoundry/` (beside `csfoundryevals/`) | The old name: it hands every step, check and judge over to csfoundryevals, so a project made before the rename still runs `import csfoundry as cf`. `project.py` also finds an old `csfoundry.toml`, and `run.py` takes the old `CSFOUNDRY_LIVE=1`. |

## A run, step by step

1. **pytest starts.** pytest loads csfoundryevals' plugin, because csfoundryevals is installed (the `pytest11` entry
   point in `pyproject.toml`). The plugin acts only when pytest's root folder has a `csfoundryevals.toml` (or an
   older project's `csfoundry.toml`). A project made with `csfoundryevals new` has a `pytest.ini`, so its folder is
   pytest's root.
2. **The mode.** With no options, the run is a replay. `--live` needs `CSFOUNDRYEVALS_LIVE=1` as well, so nobody calls
   an agent by accident. `--rejudge` (replay the chats, but call the judges) needs it too, because judge calls
   cost money. `--record` needs `--live` or `--rejudge`.
3. **The settings.** `csfoundryevals.toml` is read and checked. A mistake stops the run with exit code 2. The
   project's `.env` file is read, but variables that are already set (in a pipeline) win.
4. **The preflight** (live runs and rejudges), once pytest has chosen the tests. The sign-ins of the agents they
   start (their `cf.start("...")` calls) are tried without opening a chat; a rejudge tries only the judge's. A
   problem stops the run with its exit code, before any test runs. A device-code sign-in is asked
   for only with `pytest -s` in a terminal; otherwise the test user's sign-in must be saved first, with
   `csfoundryevals signin`.
5. **Each test runs.** `cf.start` opens a chat:
   - live: through the agent's channel, signed in as its settings say, with the test's `variables=` sent first
     as a `pvaSetContext` event;
   - replay and rejudge: from the test's recording, `recordings/<test file>/<test>.json`.
   Each step keeps a turn: what was sent and what the agent answered. In a replay, what the test sends must be
   what was recorded (its text, a card's values, an event's value, its files, and each chat's agent, variables
   and locale), and a Dataverse read must ask the same query, as written; else the test has changed and must be
   recorded again. Recordings made before csfoundryevals kept the locale or the query replay as before. Masked IDs are
   compared as just `<id>`, since their numbers depend on the order a run hid them in. A message with files goes to Direct
   Line's upload address (Copilot Studio refuses files inside a message that comes through Direct Line) or, over
   the Agents SDK, inside the message. The turn keeps each file's fingerprint (sha256), so a changed file also
   needs a new recording.
6. **Checks and judges.** Each check grades the reply and keeps its result. A failed check lets the test go on,
   so every check and judge runs; at the test's end the plugin checks each chat for an On Error reply, in the
   turns the test's own `expect_no_error` didn't look at, and fails the test with each failed check listed. With
   `[run] keep_going = false` a failed check raises `AssertionError` at once. `critical=False` only reports a
   failure. A judge is called in a live run and in a rejudge; a replay reuses its saved result when the judge
   would be given the same besides the chat (the same `expected=`, and for a rubric the same steps, labels,
   scenario, role and files), else the test must be judged again. A judge that can't apply (no sources, no tool
   call) is noted as not applicable and calls nothing; `relevance`, `coherence` and `fluency` fail, calling
   nothing, when the step got no reply to judge. A judge gets the reply's messages, each card in full as its JSON
   and the quick replies, masked. With `whole_chat=True` it scores every turn, and the chat passes only when every
   turn that could be judged passes; it is n/a when none could.
   A card step that sends nothing leaves the transcript unchanged. A step judge gives `n/a` and
   uses no call. A sent question with no reply still fails a required relevance check.
   Rubrics reading both chat and step keep both starts. Replay and rejudge comparisons use the same boundaries.
   An old wait without evidence of the expanded question and reply cannot supply a verdict.
   When a wait adds a call or a local button removes one, later calls may have moved. The
   recording must show which turns they judged before a report can compare them.
   Application Insights records local positions and why evidence was unavailable. The current query has no
   verified link from event to reply. Even a single row is insufficient. A required check stops with `4`
   for missing evidence or `2` for the wrong number of questions. Optional checks show `n/a`.
   Legacy reads still use the last saved event and label its attribution unverified. Waiting or
   recording again cannot supply the link. A read timeout leaves evidence unavailable. Sign-in
   and connection errors still stop the test.
   A Content Safety call needs a severity for every requested category. A missing rating stops grading.
   A problem that is not the agent's fault raises `RuntimeError` with a kind, like `sign-in: ...`; a reply that
   says the agent was throttled is one (`service: ...`).
   At the test's end, `outcomes.py` decides how it ends: a failed check fails it, so does a likely defect
   (triage) in a critical test, and a known defect makes its failure expected and its pass a failure.
7. **After each test.** The plugin notes how the test ended. In a recording run it saves the test's recording,
   masked. Skips and interruptions keep the old recording. A rejudge with `--record` saves only
   the new judge results. A skipped teardown preserves a pass, failure or known defect. Marking
   an assertion as expected does not let a service interruption replace a recording.
   Each new live recording keeps the local date it was saved. The reports show that date per test, even
   after a rejudge. An undated recording shows `unknown`. Unsaved live chats show `live`, even on repeats
   and when a problem kept a recording run from saving them. New built-in evaluations also show `live`.
   Changing the file date makes no difference.
8. **At the end.** With `--repeat`, the tests whose repeats disagree are flaky. The exit code comes from how the
   tests ended (the first problem to fix wins); pytest's own codes for its own problems become 2. Each test's
   result is added to the project's history, and the plugin writes the reports in `runs/<when it started>/share/`
   (no chat text, unless the project shares it) and `private/` (with the chats), also after Ctrl+C. It deletes the
   private folders of runs older than `[privacy] keep_private_days`. A rejudge's reports also show each judge
   call's verdict in the recording and in this run, side by side. A new call, reordered calls
   or a change in what was judged get an explanation in place of the old verdict.

## A parallel run

`pytest -n 3` (pytest-xdist) starts a controller and three workers, each a process of its own:

- The controller runs the preflight once, for every agent (it doesn't collect the tests, so it can't know which
  agents they start), then starts the workers and names the run folder they all write to.
- Each worker runs its share of the tests. The judges' budget, the tests that change data and the pacing of
  messages are shared through `shared.json` in the run folder, which one worker at a time may change.
- Each test's exit code and reason go with its report to the controller. At the end each worker leaves its
  tests' results and chats in `workers/<worker>.json`, and the controller gathers them into one set of reports
  and one row of the trend.

## Why it works this way

- **Replays by default.** Calls to agents and judges cost money and time, and agents in trial environments are
  throttled. A replay checks the tests themselves, offline, in a second.
- **Files are kept as fingerprints.** A recording holds each attached file's name, type, size and sha256, never
  the file: the file stays in the project, and the fingerprint is enough to tell that it changed.
- **One recording per test.** A test's chats, judge results and Dataverse reads are saved together, so the replay
  of a test needs nothing else.
- **Plain checks first, judges where a rule can't decide.** Plain checks are free, exact and easy to explain.
- **Rejudge on the same chats.** A judge's verdict can change with its model, deployment, threshold or SDK
  version. Asking the new judge about the very chats the old one saw shows what changed, at the cost of the judge
  calls only.
- **Masked everywhere.** Recordings, reports, judge calls and printed reasons go through `masking.py`.
- **Shared and private apart.** A pipeline publishes `share/`, which has the checks and the reasons but not the
  chats; the chats and the judge calls stay in `private/`, on the computer that ran the tests, for a while.
