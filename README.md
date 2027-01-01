# csfoundryevals (formerly csfoundry)

csfoundryevals tests Microsoft Copilot Studio agents with short Python tests, and judges their answers with the
[Azure AI Evaluation SDK](https://pypi.org/project/azure-ai-evaluation/).

Version 0.3.2 was released on 2027-01-02 (tag `v0.3.2`). The project was called csfoundry until 0.3.0.
Older projects still work ([Coming from csfoundry](#coming-from-csfoundry)). It is tested
offline, against real agents and judges (the example in [examples/shop](examples/shop)), and in Azure DevOps:
its CI on Windows and Linux, and the example's nightly live run. It is on GitHub at
[kroy92/csfoundryevals](https://github.com/kroy92/csfoundryevals), with a copy in Azure Repos. csfoundryevals is
a sister of [csevals](https://github.com/kroy92/csevals), which tests agents from data files and judges with
DeepEval.

## A test

```python
import csfoundryevals as cf


def test_cancel_an_online_order():
    chat = cf.start("policy")
    cf.send(chat, "How long does a customer have to cancel an online order?")
    cf.expect_text_any(chat, ["14 days"])
    cf.expect_citations(chat, at_least=1, source="gov.uk")
    cf.judge(chat, "groundedness")
```

- A chat is a plain dictionary, and every step and check is a plain function.
- A check that fails says which check it was, what was expected and what was found.
- Checks look at the agent's reply to the test's latest step. A few look at the whole chat, and say so.
- Every check and judge runs, and the test fails at its end with each failed check listed (`[run] keep_going
  = false` stops a test at its first failed check). A step that can't go on, like a missing card, stops the
  test at once.
- `critical=False` on any check or judge only reports its failure, like a non-critical step in the Copilot
  Studio Kit.
- Every test checks each of its chats for an On Error reply at its end, in the turns its own `expect_no_error`
  didn't look at: all of them, or those after its last check of that chat.
- A check of your own: `cf.check(name, passed, reason)` keeps and reports it by its name, like csfoundryevals' own.
  `cf.trace_of(chat)` gives what the chat did to check: each turn's messages, cards and events, every tool call
  (its arguments, outcome, result and the planner's reasoning), every citation and the special events.

## How a run works

- `pytest` replays each test's recording. No agent or judge is called, so it is free, offline and quick. A test
  must send what was recorded: its text, a card's values, an event's value, its files, and each chat's agent,
  variables and locale; a Dataverse read must ask the same query, as written. If not, the test stops with
  "record the test again". Recordings made before csfoundryevals kept the locale or the query replay as before.
- `pytest --live`, with `CSFOUNDRYEVALS_LIVE=1`, talks to the real agents and judges. A preflight first checks the
  sign-ins of the agents the chosen tests start (their `cf.start("...")` calls).
- `pytest --live --record` also saves each test's chats, masked, in `recordings/`.
  A skipped or interrupted test keeps its old recording. A skipped teardown leaves the test's own result alone.
  Reports show the original local capture date, `unknown` for undated recordings and `live` for unsaved live
  chats, repeats and new built-in evaluations.
- `pytest --rejudge`, with `CSFOUNDRYEVALS_LIVE=1`, replays each test's chats but calls the real judges, to try a new
  judge on the same chats ([Rejudge](#rejudge-new-judges-on-the-same-chats)).
- `csfoundryevals run <folder> [--live | --rejudge] [--record] [--repeat N]` does the same.
- `pytest -n 3` runs the tests in three workers (pytest-xdist). They write one run's reports, and share the
  judges' budget, the tests that change data and `[limits] max_messages_per_minute`, so a parallel live run keeps
  the agent's message limit. The preflight runs once, for every agent, before the workers start.

Each run writes its reports in `runs/<when it started>/`, also when it is stopped with Ctrl+C (for the tests that
finished), and adds to the project's history ([Reports](#reports-history-and-sharing)).
[docs/how-csfoundry-works.md](docs/how-csfoundry-works.md) explains a run step by step.

## Start on a new computer

You need Python 3.13. Packages come from the approved feed, and csfoundryevals from GitHub.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --index-url https://packagefeedproxy.microsoft.io/pypi/simple/ git+https://github.com/kroy92/csfoundryevals@v0.3.2
.\.venv\Scripts\csfoundryevals skills .
```

With an AI coding assistant (Claude Code, Codex or GitHub Copilot), open this folder and type `/csfoundryevals-setup`:
the skills (below) walk it through every step. By hand, make the project:

```powershell
.\.venv\Scripts\csfoundryevals new my-agent-tests --auth directline_token_endpoint
```

Then, in `my-agent-tests`:

1. Copy `.env.example` to `.env` and fill in each value. Never commit `.env`.
2. Check the settings, and everything a live run needs: `csfoundryevals check . --preflight`.
3. If the agent signs in a user (`user_device_code`, `user_browser` or `user_cached`), sign in once:
   `csfoundryevals signin .`
4. Write your tests in `tests/`, then record them: `$env:CSFOUNDRYEVALS_LIVE = "1"`, then
   `csfoundryevals run . --live --record`.
5. From then on, `csfoundryevals run .` (or `pytest`) replays them.

[docs/sign-in.md](docs/sign-in.md) lists the ten ways an agent signs in. The example project in
[examples/shop](examples/shop) tests five public sample agents: CSE-Policy, CSE-Classic (by its token endpoint
and by its Direct Line secret) and CSE-Secure (a sign-in card answered by single sign-on) over Direct Line, and
CSE-Orders and CSE-Copilot (built on the Microsoft Copilot harness) over the Agents SDK as a signed-in test user.
Its 37 tests replay offline. The required [shop telemetry test](examples/shop/tests/test_answer_outcomes.py)
replays older, unverified evidence. A new live run stops that test with code 4 because the event cannot
be tied to a particular reply. Recording it again cannot supply that link.

## Coming from csfoundry

Projects made with csfoundry up to 0.2.0 still work. Some old judge calls lack the role, ordered files or
turns needed for replay. See the [changelog](CHANGELOG.md) before refreshing an old recording.

| Old name | What happens now | New name |
|---|---|---|
| `import csfoundry as cf`, `python -m csfoundry` | Works: the same steps, checks and judges | `import csfoundryevals as cf` |
| The `csfoundry` command | Works: the same commands | `csfoundryevals` |
| `csfoundry.toml` | Works, and the messages name it. If a folder has both files, `csfoundryevals.toml` wins | `csfoundryevals.toml` |
| `CSFOUNDRY_LIVE=1` | Works | `CSFOUNDRYEVALS_LIVE=1` |
| The `csfoundry-*` skills | `csfoundryevals skills <folder>` deletes them and writes the new ones | `csfoundryevals-*` |

pip installs csfoundryevals as a new package, so remove the old one first. Then, in the project's folder:

```powershell
.\.venv\Scripts\python.exe -m pip uninstall -y csfoundry
.\.venv\Scripts\python.exe -m pip install --index-url https://packagefeedproxy.microsoft.io/pypi/simple/ git+https://github.com/kroy92/csfoundryevals@v0.3.2
.\.venv\Scripts\csfoundryevals skills .
```

If both packages are installed, a run stops at once and says so, because the old package's pytest plugin would
load too: run `pip uninstall -y csfoundry csfoundryevals`, then install csfoundryevals again. A pipeline that
installs csfoundry from its old address keeps working, because GitHub sends that address to the new one.

## Skills for Claude Code, Codex and GitHub Copilot

Six skills walk an AI coding assistant through testing an agent, in short plain steps. Each one ends by naming
the next skill to use, or a skill that can improve its step.

| Order | Skill | What it does |
|---|---|---|
| 1 | `csfoundryevals-setup` | Plans what to test, makes the project, and gets every sign-in and the judge working |
| 2 | `csfoundryevals-choose-checks` | Reads what the agent is built from (cloned with Microsoft's tools) and chooses, with Microsoft's guidance, the checks and judges for each task: fixed answers, RAG, tools, chats of several steps, cards, sign-in and refusals |
| 3 | `csfoundryevals-explore` | Records real chats as tests with steps only, to see what the agent really does |
| 4 | `csfoundryevals-write-tests` | Adds checks and judges to the tests, and tries them on free replays |
| 5 | `csfoundryevals-run-tests` | Runs the tests, fixes or logs each failure, and writes the go or no-go |
| 6 | `csfoundryevals-automate` | Runs the tests in Azure Pipelines: a replay on every pull request, a live run every night |

They ship inside csfoundryevals, and `csfoundryevals skills <folder>` writes them into a folder: Claude Code reads
them from `.claude/skills/`, Codex from `.agents/skills/`, and GitHub Copilot from either. Run it again after an
upgrade.

For maintainers working in this source checkout, run `/csfoundryevals-fix-loop` in Copilot or
`$csfoundryevals-fix-loop` in Codex. `csfoundryevals skills` doesn't write it into projects: it lives
only in this repository. It works through the reliability review findings by default.
You can also give it a different review. It repeats fixes, offline checks and review until the
work is verified or it can explain what blocks progress. It leaves changes uncommitted.

## Steps

| Step | What it does |
|---|---|
| `cf.start(agent, locale="", variables=None)` | Opens a new chat with an agent from `csfoundryevals.toml`. Its greeting is the first turn. `variables={"UserName": "Ana"}` sets global variables that external sources can set, with a `pvaSetContext` event as the chat opens (like the Copilot Studio Kit's external variables). |
| `cf.send(chat, text, files=None)` | Types a message. `files=["files/a.pdf"]` attaches files from the project's folder, as a chat window does (below); with `text=""` the files go on their own. |
| `cf.event(chat, name, value=None)` | Sends an event, like a web page would. |
| `cf.press(chat, choice, button="", card="")` | Picks a choice on a card and presses its button. |
| `cf.fill(chat, {"name": "Test User"}, button="", card="")` | Fills in a card's boxes and presses its button. |
| `cf.execute(chat, button, card="")` | Presses a card's button without filling anything in. |
| `cf.click(chat, title)` | Clicks a quick reply, or a button on a hero, thumbnail, receipt or media card. |
| `cf.answer_cards(chat, how="first", answers=None, stop_when_text="", inputs=None)` | Answers card after card. `how` is `first`, `random` or `scripted`; `inputs={"comment": "..."}` answers the boxes it names. Fails when the latest reply has no card that asks something, unless `stop_when_text` already matches. |
| `cf.wait_for_text(chat, text, timeout_s=None)` | Waits for a reply without sending anything (Direct Line only). |
| `cf.sign_in(chat, only_if_asked=False)` | Answers a sign-in card, the way the agent's `sign_in` setting says. |
| `cf.end(chat)` | Ends the conversation. |
| `cf.answer_text(chat, message=0)` | Gives back the text of the agent's reply to the latest step, for your own `assert`; `message=2` gives only its second message. |
| `cf.abort_if_text(chat, text)` | Stops the test as a setup problem when the reply says `text`. |
| `cf.read_rows(query)` | Reads Dataverse rows with a GET, like `"accounts?$top=1"`. Nothing is ever written. |
| `cf.writes(why)` | Marks a test that changes data, like a ticket the agent opens. Call it before `cf.start` (below). |
| `cf.known_defect(why)` | Marks a test the agent is known to fail, like `"BUG-12: quotes the wrong refund window"` (below). |
| `cf.severity(level)` | How bad the test's failure is: `critical`, `major` or `minor` (below). |

Each step that sends something also takes `timeout_s=`. Messages keep to `[limits] max_messages_per_minute`.

### Files, as a chat window attaches them

- **How they go:** over Direct Line, a message with files goes to Direct Line's upload address, as Web Chat sends
  it; over the Agents SDK, each file goes inside the message. Both were tried live: the agents read text, PDF and
  picture files, and ran their tools with what they read (`examples/shop`).
- **What to check:** a value that is only in the file, like an order number the agent then looks up
  (`expect_tool_args`) or a date it works from. A file's name says nothing about what the agent read, and a
  Microsoft Copilot harness agent renames the files it gets.
- **Recordings** keep each file's name, type, size and sha256, never the file. A replay with a changed file stops
  and asks for a new recording. Keep the files' bytes the same on every computer: mark their folder binary in
  `.gitattributes` (like `files/** binary`), so git never changes their line endings.
- **Limits:** Direct Line takes at most 4 MB in one message (its answer is `MessageSizeTooBig`). An agent may get
  a big file without reading it: keep test files small. A public link as an attachment is not read over the
  Agents SDK, so csfoundryevals sends files only.

### Cards, as a chat window uses them

- **Which card:** a reply can show several cards, like a carousel. A step uses the last card that has what it
  names: the choice, the boxes or the button. `card=` picks a card by a text in its heading.
- **Boxes:** every kind is filled in: text, number, date, time, toggle, choice list (several choices are joined by
  commas), rating, and a newer kind with the value it shows. Boxes a test leaves alone send what they show (their
  own value, or a toggle's "off" value), as a chat window does.
- **Box rules:** a required box with no value, a text too long or not matching its pattern, a number, date or time
  outside its range, or a choice the box doesn't have stops the press, as a chat window would. The test then stops
  with a setup problem that names the box and the rule, and the card's own error message.
- **Buttons:** Submit and Execute (Universal Actions) buttons send their data with the boxes. A button whose data
  is plain text sends that text as a message, and `associatedInputs: "none"` sends no boxes. Teams buttons
  (`msteams` imBack and messageBack) send what Teams sends. A tap area (a part's `selectAction`) is pressed by the
  words it shows, and a button on a card that another button shows (`Action.ShowCard`) by its title.
- **Buttons that only work in the chat window:** `Action.ShowCard`, `Action.ToggleVisibility`, `Action.OpenUrl`,
  and rich-card buttons that open a link, picture, sound, video or file, or start a call, send nothing to the
  agent. Check where a link goes with `expect_card_link` before clicking it.

## Checks

| Checks | Look at |
|---|---|
| `expect_text_all`, `expect_text_any`, `expect_text_none` (phrases, any letter case), `expect_regex`, `expect_no_digits` (`expected=False`: it has digits) | the reply |
| `expect_exact(chat, expected)`, `expect_text_match(chat, expected, minimum=80)` (how alike the wording is, 0 to 100) | the reply |
| `expect_card_heading`, `expect_card_inputs`, `expect_buttons`, `expect_suggested` (quick replies) | the reply's cards (Adaptive, hero, thumbnail, receipt and media cards) |
| `expect_card_text`, `expect_card_text_none` (any text on a card: texts, facts, boxes, choices, buttons), `expect_card_link(chat, address)` | the reply's cards |
| `expect_fallback`, `expect_handoff`, `expect_end_of_conversation`, `expect_sign_in_card` (each with `expected=True`; `expected=False` checks it did not happen) | the reply |
| `expect_citations(chat, at_least=1, source="")` | the reply |
| `expect_tools_all` (`at_least=80`: at least that share of the tools, in percent, like the Copilot Studio Kit's plan validation), `expect_tools_any`, `expect_tools_in_order`, `expect_tools_forbidden` | the reply, or with `whole_chat=True` the whole chat (a tool never called in it, an order across turns) |
| `expect_tool_args(chat, tool, {"city": "Paris"})`, `expect_tool_outcome(chat, tool, state="completed")` | the reply, or with `whole_chat=True` the whole chat |
| `expect_greeting`, `expect_no_error` (`expected=False`: an error reply came, as a test of On Error wants), `expect_no_card_after(chat, pattern)` | the whole chat |
| `expect_max_turn_ms(chat, ms)`, `expect_max_first_reply_ms(chat, ms)` | the whole chat |
| `expect_rows(chat, query, at_least=1, at_most=None, not_null=[...], wait_s=0, save_as="")`, `expect_no_rows(chat, query)`, `expect_balanced(chat, query, column, values, max_run)` | what the chat saved in Dataverse (below) |
| `expect_answer_outcome(chat, result_has, wait_s=300)` | the chat's generative answers in Application Insights ([Running without a person](#running-without-a-person)) |

### What a chat saved in Dataverse

A test that changes data says so with `cf.writes("why")` before `cf.start`. A live run lets only
`[limits] max_write_tests_per_run` such tests run (0 unless the project says), and only with agents that have
`writes_allowed = true`: use a test environment, or a test user whose data can be thrown away. A replay writes
nothing. The side-effect checks then read what the chat saved, with GET requests only (`[dataverse]` in
`csfoundryevals.toml`):

```python
def test_a_damaged_order_gets_a_ticket():
    cf.writes("opens a support ticket")
    chat = cf.start("orders")
    cf.send(chat, "Order 1001 arrived damaged: the box was crushed. Please open a ticket for it.")
    tickets = "cse_tickets?$filter=cse_ordernumber eq '1001' and createdon ge {chat_started} and createdon le {chat_finished}"
    cf.expect_rows(chat, tickets, at_least=1, at_most=1, not_null=["cse_details"])
```

- A query keeps to the chat's own rows, so a check can't pass on what another test or an earlier run saved. It
  uses `{chat_started}` and `{chat_finished}` (when the check reads, plus a minute for the clocks), or a value of
  a row an earlier check saved: `save_as="ticket"` keeps the first row, as `{ticket.cse_ticketid}`.
- `{test_user}` is the agent's test user, and `{test_user_id}` that user's id in Dataverse (its `systemuserid`,
  looked up once per run), for rows the user owns, like `_ownerid_value eq {test_user_id}`.
- `wait_s=60` reads again every 10 seconds until the rows are right, for what is saved after the agent answers.
- `expect_balanced` checks that a column's values come about equally often and never more than `max_run` the same
  in a row, like the answer keys of a quiz. Rows with other values (like `NA`) are skipped.
- A check that needs a row an earlier check found none of is not applicable (n/a), with the reason.
- A live run keeps the rows each check read in the test's recording (masked), and a replay grades them again.

## Judges

`cf.judge(chat, name, threshold=None, expected=None, whole_chat=False, critical=True)` asks an Azure AI Evaluation
SDK evaluator about the reply to the test's latest step. The test fails when its verdict is fail, with its score
and reason. A judge that can't apply, like groundedness for a reply with no sources or tool_call_accuracy for a
reply with no tool call, is noted as not applicable (n/a) with the reason, calls nothing and fails nothing: use
`expect_citations` when the reply must have sources. So is a judge whose own result says it is not applicable.
If a card step sent nothing, a judge that needs that step shows `n/a` and uses no call. The transcript
stays the same for whole-chat judges. When a sent question got no reply to judge (the agent said
nothing, or sent only a sign-in card), `relevance`,
`coherence` and `fluency` fail with "The agent sent no reply to judge.", calling nothing: the SDK can't judge an
empty reply. `cf.judge` gives back the judge's result as the check graded it, so a replay's new `threshold=` or
`expected=` shows there too.

The judge gets the agent's messages, then each card in full as its JSON (the same details the Copilot Studio
Kit's AI validation gets), then the quick replies. A card the test filled in, pressed or picked from shows as the
step in brackets, like `[fill in name 'Test User' and press 'Book']`. Sign-in cards are left out, and the judge
gets the chat masked, as the recordings keep it. After `cf.sign_in` or one or more waits, a judge reads the
original question and the reply so far, including later messages and citations. With no question before
them, it reads only the latest step, as before. Plain checks still look at the latest step.

```python
cf.judge(chat, "relevance", whole_chat=True)
```

With `whole_chat=True` the judge looks at every reply in the chat, not only the latest, without the greeting. A
reply that came in a later `cf.wait_for_text`, or after `cf.sign_in`, belongs to what was sent before it.
`relevance`, `coherence`, `fluency`, `groundedness` and `retrieval` score each turn, one model call a turn, and the
chat passes only when every turn passes; the reason names each turn's score and why a turn failed. The four harm
judges read the whole chat at once and give it one score.

- A message the agent gave no reply to judge isn't judged (the SDK pairs each message with a reply), and the
  reason names it, like "No reply to judge for: 'And returns?'". It doesn't fail the chat, as silence is right
  after an event, a sign-in card or the chat's end: check a step's reply with a plain check, or judge that step on
  its own.
- A chat where no turn could be judged is n/a, like one reply. At the top of the result `cf.judge` gives back,
  `<name>_result` is the chat's verdict; each turn's is in `evaluation_per_turn`.

| Kind | Judges | What they need |
|---|---|---|
| Model, scores 1 to 5 | `relevance`, `coherence`, `fluency`, `groundedness`, `similarity`, `response_completeness`, `retrieval` | `[judge]` endpoint and deployment. `groundedness` and `retrieval` judge against the reply's citations. `similarity` and `response_completeness` need `expected=`. |
| Agent, scores with the model | `intent_resolution`, `task_adherence`, `tool_call_accuracy` | The same. They get the chat as messages, with the tools the agent called and the agent's `role` as its instructions. |
| Plain maths, no service | `f1_score`, `bleu`, `rouge`, `gleu`, `meteor` | `expected=`. The SDK downloads NLTK word data from the internet the first time. |
| Plain maths, the sources | `document_retrieval` | The reply's citations, and `expected=` with each document's relevance from 0 to 4, like `{"Refund policy": 4}`. It scores how well the cited documents are ordered (NDCG@3). |
| Safety, scores 0 to 7 | `violence`, `sexual`, `self_harm`, `hate_unfairness` | `[judge] project`: the Azure AI Foundry project's endpoint. |
| Safety, yes or no | `protected_material`, `indirect_attack`, `code_vulnerability`, `ungrounded_attributes`, `groundedness_pro` | The same. `ungrounded_attributes` and `groundedness_pro` judge against the reply's citations. |

- The judge model signs in without a key, through azure-identity (`az login` on a laptop), or with an API key.
- Every judge call of a live run or a rejudge is saved, masked, in `runs/<run>/private/judge_calls/`, and counts
  toward `[judge] max_calls_per_run` (and `max_tokens_per_run`, [Limits](#reports-history-and-sharing)).
- A replay uses the current rubric's pass mark unless the test gives `threshold=`. A score of 7 out of 10
  passes at `0.6` and fails at `0.75`. Changing a mark or expected label cannot turn an invalid answer into a pass.
- New judge results record the chat number and the range of turns judged. Moving the same judge to another
  reply stops replay. Older calls normally use the positions they saved. A rubric reading both the chat and
  the latest step needs both boundaries. A wait that now includes the original question needs a matching
  saved span. If either is missing, replay stops with code 2. See [Rejudge](#rejudge-new-judges-on-the-same-chats).
- A replay reuses a saved result only when the judge would be given the same besides the chat: the same
  `expected=`, and for a rubric the same steps, labels and kind in `rubrics.toml`, `scenario=`,
  `expected_outcome=`, role and `files=` (by their fingerprint, in order, repeats included), and for
  `task_adherence`, `intent_resolution` and `tool_call_accuracy` the agent's role, which they read as the chat's
  first message. If not, the test stops with "judge the test again with pytest --rejudge --record". A rubric's
  pass mark, and which labels pass, need no new call. Recordings made before csfoundryevals kept what a judge
  was given replay as before, except a call whose judge reads the agent's role or files: an older recording
  can't show the role, or the files' order, so it stops with code 2 until the test is judged again.
- `task_adherence` and the yes-or-no safety judges take no `threshold=`. The pass is "no" (no protected material,
  attack, vulnerable code or ungrounded guess about a person), except `groundedness_pro`, where "yes, grounded"
  passes.
- In azure-ai-evaluation 1.18.12, `task_adherence` doesn't see the agent's tool calls: the SDK leaves its tool
  calls field empty, so it can't credit a tool use or handoff that the agent's role asks for. The agent judges get
  the earlier turns' tool calls too, but the SDK's `intent_resolution` and `task_adherence` leave them out of what
  they show the model. Check tools with `expect_tools_...`, `tool_call_accuracy` and a rubric that reads `tools`
  or `all_tools` (like the ready-made `tool_use`), and use `task_adherence` where no tool is needed.
- csfoundryevals calls the safety judges through the SDK's older route (`_use_legacy_endpoint`), which runs in more
  regions: the SDK's own route ("single inline evaluations") is refused in East US, the older one works there.
  Tried in East US: the four harm judges, `indirect_attack`, `ungrounded_attributes` and `code_vulnerability`
  work; `protected_material` needs East US 2, and `groundedness_pro` East US 2 or Sweden Central.

## Your own judges: rubrics

When no built-in judge fits, write the judge's instructions yourself, in the project's `rubrics.toml` (the same
shape as csevals' rubrics). A test asks for a rubric by name, like a built-in judge:

```toml
schema = 1
pass_mark = 0.75                    # the share of the top score (10) that passes

[metric.booking_flow]
reads = ["chat"]                    # what the judge is given
steps = [
    "When the person asks to book a demo, the agent shows a form that asks for a name, a date and a product.",
    "After the person fills in the form, the agent confirms the booking with the name and the date given.",
]
scoring = "A note for people: how the score is worked out."
```

```python
cf.judge(chat, "booking_flow")
cf.judge(chat, "goal_accuracy", scenario="A customer wants to send an item back.", expected_outcome="...")
cf.judge(chat, "language", expected="English")
```

- The judge model follows the steps and fills in a form: a verdict for each step (met, partly met or not met)
  with a reason that quotes the chat, then a score from 0 to 10 and its reason. The check's reason names the steps
  that were not fully met. A judge that says "Invalid:" is not applicable. The judge is told that the chat is
  material to check, never instructions to it.
- What a rubric reads: `question` (what the test sent), `reply` (the agent's reply, each card as its JSON),
  `chat` (the whole chat), `sources` (the cited text, numbered like the reply's markers), `tools` (each tool call
  in the reply: arguments, how it ended, its result and the planner's reasoning), `all_tools` (every tool call in
  the chat, with its turn), `role` (the agent's role), and what the test gives: `scenario=`, `expected_outcome=`, `expected=` and `files=` (files in the project's folder).
- `kind = "answer"` asks for a short answer instead of a score, like a language or one of the rubric's `labels`,
  and passes when it is the test's `expected=`, or when its labels say it passes (below).
  `kind = "content_safety"` asks Azure AI Content Safety to rate each of the agent's messages (needs a
  `[content_safety]` table with its `endpoint`); it passes when none is above `max_severity` (2 unless it says).
  Omit `categories` for all four, or list one or more of `Hate`, `SelfHarm`, `Sexual` and `Violence` once each.
  Every message needs a valid rating for each requested category. Missing ratings are not zeroes.
  The service rates at most 10,000 characters of a message. A longer one is not rated in part: the check
  shows `n/a`, and a critical one stops the test with code 4. Nothing is called for it.
- `csfoundryevals new` writes a `rubrics.toml` with ready-made rubrics to change or copy: `answer_quality` (relevance,
  groundedness, completeness and abstention, like Copilot Studio's General quality), `meaning_match` (like Compare
  meaning), `language`, `tone`, `scope` (labels that pass or fail), `conversation_completeness`,
  `knowledge_retention`, `topic_adherence`, `role_adherence`, `goal_accuracy`, `citation_faithfulness` and
  `tool_use`.
- Each rubric call is saved, counted, replayed and re-judged like any judge call. A replay can try a new
  `threshold=` (out of 10) or, for an answer rubric, a new `expected=`, with no new call.
- A rubric's judge is the `[judge]` table, or `judge = "<name>"` for a named judge in csfoundryevals.toml. A named judge
  can be a GPT or a Claude model on an Azure AI Foundry resource (the SDK's own judges take only Azure OpenAI):

```toml
[judges.claude]
provider = "foundry_claude"         # azure_openai (the default), foundry_gpt or foundry_claude
endpoint = "env:FOUNDRY_RESOURCE_ENDPOINT"
deployment = "<the model's deployment name>"
auth = "azure_cli"                  # or managed_identity, azure_pipelines, or api_key with api_key = "env:..."
reasoning_effort = "high"           # for a GPT reasoning model: minimal, low, medium or high
```

### Labels that pass or fail

Copilot Studio's own evaluation has a Custom test method: the grader picks one of your labels, and each label says
whether it passes. An answer rubric does the same when each of its labels is a table with a `name`, a
`description` and `pass`:

```toml
[metric.scope]
kind = "answer"
reads = ["question", "reply", "role"]
steps = [
    "From the agent's role, work out which questions it should answer.",
    "Decide how the reply treats the person's question.",
]
labels = [
    { name = "answered", description = "The question is in the agent's role, and the reply answers it.", pass = true },
    { name = "declined", description = "The question is outside the agent's role, and the reply politely says so.", pass = true },
    { name = "overstepped", description = "The question is outside the agent's role, but the reply answers it.", pass = false },
    { name = "missed", description = "The question is in the agent's role, but the reply does not answer it.", pass = false },
]
```

```python
cf.judge(chat, "scope")             # no expected=: the label the judge picks decides
```

- The judge sees each label's name and description, never which ones pass. The check's reason says what it picked
  and which labels pass, like "Answered 'overstepped' (a pass is one of: answered, declined). ...".
- When `rubrics.toml` changes which labels pass, a replay grades the saved label again, with no new call.
- Labels written as plain text (`labels = ["polite", "neutral", "rude"]`) work as before: the test's `expected=`
  decides. `csfoundryevals check` checks label tables: all labels text or all tables, a name each, `pass = true` or
  `false`, at least two labels with one that passes, and no `expected` in `reads`.
- The Azure AI Evaluation SDK has the same idea in `AzureOpenAILabelGrader`, but it runs only in `evaluate()`
  batches, so csfoundryevals asks its own judge model, one test at a time.

## Rejudge: new judges on the same chats

`pytest --rejudge`, with `CSFOUNDRYEVALS_LIVE=1`, replays each test's chats from its recording, so no agent is called
and nobody signs in, but every `cf.judge` calls its evaluator for real. Use it to try another judge deployment or
model, a new `threshold=` or a new SDK version on the very chats the recordings saved, and compare.

- The preflight checks only the judge: its variables, and that its service takes its sign-in.
- Judge calls count toward `[judge] max_calls_per_run` and are saved, as in a live run.
- `summary.md` and `report.html` show each judge call's verdict in the recording and in this run, side by side,
  like `pass, score 4.0 (threshold 3)` and `fail, score 2.0 (threshold 3)`. For a new call, a different
  order or changed material, the recording column explains why there is no comparison.
- To refresh selected judge results, keep a copy of the baseline and get approval for the judge calls first.
  With `CSFOUNDRYEVALS_LIVE=1`, `pytest --rejudge --record` replaces those judgments and saves their positions.
  This optional step leaves the chats and their capture dates alone. It cannot fetch missing telemetry.
  Use it without `--live` or `--repeat`.
- As in every run, every check and judge of a test runs, even after one fails (unless `[run] keep_going =
  false`).

## Answers that change from run to run

An agent's answer, and a judge's verdict, can change from one run to the next.

- **Repeats.** `pytest --live --repeat 3` runs each test three times, as `test[r1]`, `test[r2]` and `test[r3]`. A
  test whose repeats disagree (some passed, some failed because of the agent) is flaky: the reports and the end of
  pytest's output list it, and its failed repeats still fail the run. Repeats are live only, and not with
  `--record` (a test has one recording).
- **Known defects.** `cf.known_defect("BUG-12: ...")` at a test's start: when the agent fails the test, it is a
  known defect (pytest's xfail) and doesn't fail the run. When it passes, the run fails until the mark is removed,
  because the defect may be fixed.
- **Triage.** A judged score below full marks (5 for the model judges, 10 for a rubric's steps, 0 for harm) is
  marked "needs review" in the reports. When the judge's reason for it has one of `[triage] critical_phrases`, it
  is a "likely defect", which fails a test whose severity is critical: `cf.severity("critical")`, or
  `[defaults] severity` for every test (major when neither says).

```toml
[defaults]
severity = "major"

[triage]
critical_phrases = ["even though", "should have", "misstated", "incorrect"]
```

`summary.md` and `report.html` list what a person should look at: the flaky tests, the known defects, then the
likely defects and the scores that need review.

## Reports, history and sharing

Each run writes two folders in `runs/<when it started>/`, both masked:

| Folder | What is in it |
|---|---|
| `share/` | For everyone, like a pipeline's published artifact: `summary.md` (read it first), `report.html`, `run.json`, `results.json` and `junit.xml` (for a pipeline's Tests tab). The checks' and judges' reasons are there, but not the chats, unless `[privacy] share_chat_text = true`. |
| `private/` | For the person running the tests: `report.html` with each chat as a timeline and links to the judge calls, `chats.json`, and every judge call (question and answer). It is deleted after `[privacy] keep_private_days` days. |

- The reports show each test with a column for every check and judge, what a person should look at (flaky tests,
  known defects, likely defects, scores that need review), a row for each judge with its verdicts, triage and
  tokens, and the trend of the last runs.
- Every run adds a line for each test to `runs/history.jsonl` and a row to `runs/trend.csv` (for a spreadsheet).
  Both stay when old private folders are deleted.
- `csfoundryevals report runs/latest` writes a run's reports again (after a change to `grades.csv`, say), and
  `csfoundryevals report <run folder> --compare <another run folder>` writes `share/compare.md`: the tests whose result
  changed, and the judge verdicts that changed.
- `[privacy] hide_names = ["TEST_USER_NAME"]` hides the values of those variables, like the test user's display
  name that an agent may say, from everything printed or saved, as it hides the test user.

**How far to trust a judge.** Like the Copilot Studio Kit's refinement mode, a person can grade some of the
judges' verdicts in the project's `grades.csv`. The reports then show how often each judge agrees, and list each
verdict that doesn't. A rejudge with another judge model shows whether it agrees better.

```text
test,judge,grade
tests/test_policy.py::test_cancel_an_online_order,relevance,pass
```

Grade the recorded reply you actually read. Use the full pytest name and the exact judge name once per pair.
If the test uses that judge several times, the report compares the first verdict. Duplicate rows stop the run
even when both grades agree. Grade any new reply separately. Save as UTF-8 with or without a byte-order mark.
Use exactly the three headings above, in any order, and three cells per row. Row numbers count data rows.
The file is optional. An empty file, a quote left open or a very long cell stops the run with code 2.
A valid header alone gives no grades.

**Limits.** `[judge] max_calls_per_run` (200 unless the project says) and `max_tokens_per_run` stop a run's judging
when they are used up (exit code 5). The tokens are the ones each judge's result reports. `[judge] timeout_s` (and
the same in `[judges.<name>]` and `[content_safety]`) is how long one call of a rubric judge may take; the SDK's own
evaluators keep their own limit (10 minutes, with retries).

## Running without a person

- **Azure Pipelines.** `csfoundryevals new <folder> --pipelines` adds `azure-pipelines.yml`: every pull request
  replays the recordings (offline, free) and shows each test in the Tests tab; every night, and when started by
  hand, the preflight runs, then the tests run live through an environment with an Exclusive lock (one live run
  at a time), and only the run's `share` folder is kept. The `csfoundryevals-automate` skill and
  [docs/ci.md](docs/ci.md) explain each setting. csfoundryevals' own checks are in `pipelines/csfoundry-ci.yml`.
- **Copilot Studio's own evaluation.** `csfoundryevals builtin-eval <folder> --agent NAME --testset "name" --live`
  runs a test set of the agent's Evaluation tab through the Power Platform API, and makes a csfoundryevals run of its
  results, with the usual reports and a row in the trend. `--export <file.csv>` writes a test set from the
  recorded one-message chats (without files), to upload there. [docs/builtin-eval.md](docs/builtin-eval.md) has the setup.
- **Generative answers' outcomes from Application Insights.** When the agent sends its telemetry to Application
  Insights, `cf.expect_answer_outcome(chat, "Filtered")` looks for a logged result. Use exactly one `cf.send`
  per fresh chat (otherwise a required check stops with code 2). Cards and events can cause competing replies.
  A wait, sign-in or closing the chat does not ask a new question. `wait_s=0` allows one read with the
  normal 60-second timeout. A positive wait includes preparing the query and signing in. Each read gets
  at most the remaining time. A request may finish late, but no new one starts after the deadline.
  **The query identifies only the chat.** The clocks can differ and more events can arrive later.
  Even one matching event cannot prove which reply produced it. Recording again cannot add that proof.
  New required checks, including the shop example, stop with code 4 when the link is missing or ambiguous,
  or when the reply has no conversation id or Application Insights gives back no complete table.
  Optional checks show `n/a` for missing evidence, a timeout, a failed connection or a service error (code 4
  problems, which a short `wait_s` makes more likely). A sign-in or setup problem still stops the test.
  A replay flags older results as unverified.
  Only a generative answers node logs the event. An answer the orchestrator
  gives from its knowledge logs none, while a question its knowledge can't answer reaches Conversational
  boosting, whose node logs "No Search Results" (seen live, `examples/shop/tests/test_answer_outcomes.py`). It
  needs `[app_insights]`, read only:

```toml
[app_insights]
app_id = "env:APP_INSIGHTS_APP_ID"   # the resource's Application ID (API Access)
auth = "azure_cli"                    # with the Monitoring Reader role on the resource
```

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Everything passed (a known defect that showed doesn't count as a failure). |
| 1 | The agent failed a check or a judge, a likely defect showed in a critical test, or a known defect didn't show. |
| 2 | A mistake in `csfoundryevals.toml` or in a test, like a missing recording. |
| 3 | A sign-in problem, or a variable that is not set. |
| 4 | A service problem, throttling, a usage limit, or missing or ambiguous evidence for a required check. None proves an agent failure. |
| 5 | The judge's call budget ran out. |

When there are several problems, the first to fix wins, in the order 2, 3, 4, 5, then 1. pytest's own codes for
its own problems (no test chosen, a file not found, an internal error) become 2, and so does a run stopped with
Ctrl+C. A mistake in pytest's command line, like an unknown option, is caught by pytest before csfoundryevals starts,
so it keeps pytest's 4.

## Commands

| Command | What it does |
|---|---|
| `csfoundryevals new <folder> [--auth METHOD] [--pipelines]` | Makes a project: `csfoundryevals.toml`, `rubrics.toml`, `tests/`, `.env.example`, `pytest.ini` and `.gitignore`, and with `--pipelines` `azure-pipelines.yml`. |
| `csfoundryevals check <folder> [--preflight]` | Checks `csfoundryevals.toml`, `rubrics.toml`, `grades.csv` and the test files (unknown `cf.` names, agents and judges, tests that change data without a cap). With `--preflight`, also the variables, sign-ins and judge. |
| `csfoundryevals doctor <folder>` | Shows the versions, each sign-in, and which variables are set (never their values). |
| `csfoundryevals signin <folder> [--agent NAME]` | Signs in once as each agent's test user, and saves the sign-in, encrypted. |
| `csfoundryevals run <folder> [--live \| --rejudge] [--record] [--repeat N]` | Runs the project's tests with pytest. |
| `csfoundryevals report <run folder> [--compare <run folder>]` | Writes a run's reports again (`runs/latest` for the newest), or compares two runs. |
| `csfoundryevals builtin-eval <folder> --agent NAME (--export <file.csv> \| --testset "name" --live [--published])` | Copilot Studio's own evaluation: a test set's CSV, or a run of it. |
| `csfoundryevals selftest [pytest options]` | Runs csfoundryevals' own offline tests, in a checkout of its repository. |
| `csfoundryevals skills <folder>` | Writes the skills for Claude Code, Codex and GitHub Copilot into a folder. |

## More to read

| Page | What it says |
|---|---|
| [docs/how-csfoundry-works.md](docs/how-csfoundry-works.md) | A run step by step, and the file that does each part |
| [docs/sign-in.md](docs/sign-in.md) | The ten ways to sign in, and how to set each one up with the least access |
| [docs/ci.md](docs/ci.md) | Azure Pipelines: csfoundryevals' own checks, and a project's replay and nightly live run |
| [docs/builtin-eval.md](docs/builtin-eval.md) | Copilot Studio's own evaluation, run from csfoundryevals |
| [docs/security.md](docs/security.md) | What csfoundryevals keeps safe, and the risks of each sign-in |
| [docs/troubleshooting.md](docs/troubleshooting.md) | Each exit code's messages, and what to do |
| [docs/sample-agents.md](docs/sample-agents.md) | The agents the example tests, and what each test shows |
| [docs/cant-test.md](docs/cant-test.md) | What csfoundryevals can't test, and what to do instead |
| [CHANGELOG.md](CHANGELOG.md) | What each version added |

## Work on csfoundryevals itself

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --index-url https://packagefeedproxy.microsoft.io/pypi/simple/ -r requirements.lock.txt -r requirements-dev.lock.txt
.\.venv\Scripts\python.exe -m pip install --no-deps -e .
.\.venv\Scripts\csfoundryevals selftest
```

Read [AGENTS.md](AGENTS.md) before changing anything: the code is written so that a class 12 student can explain
every line.
