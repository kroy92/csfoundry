---
name: csfoundryevals-write-tests
description: Writes csfoundryevals tests for a Copilot Studio agent - short Python test functions with chat steps, plain checks for what a rule can decide, and Azure AI Evaluation SDK judges for the rest - and tries them on free replays. Use after csfoundryevals-explore, or to add or change tests.
---

# Write csfoundryevals tests

The six skills, in order: csfoundryevals-setup → csfoundryevals-choose-checks → csfoundryevals-explore →
**csfoundryevals-write-tests** → csfoundryevals-run-tests → csfoundryevals-automate.
This is the fourth one. A test is a plain Python function: it starts a chat, takes some steps, and checks the
agent's reply. A check that fails says what was expected and what was found.

## Rules

- Run csfoundryevals as `csfoundryevals`, and pytest as `pytest`. If they are not found, use
  `.\.venv\Scripts\csfoundryevals` and `.\.venv\Scripts\pytest`. If neither works, csfoundryevals is not installed:
  send the person to [Start on a new computer](https://github.com/kroy92/csfoundryevals#start-on-a-new-computer).
- Never open, print or copy a `.env` file. Tell the person which names to fill in.
- Ask the person before any live run (`--live`). It talks to the real agent and judge, uses the agent's
  message limit, and costs money. Ask before a rejudge (`--rejudge`) too: it calls only the judge, which also
  costs money. Both need `CSFOUNDRYEVALS_LIVE=1`.
- In `csfoundryevals.toml`, write IDs, addresses and secrets as `env:NAME`, never as values.
- Some steps only a person can do: publish or share the agent, make app registrations, give consent, sign in.
  List them for the person, then wait.
- After every change to `csfoundryevals.toml`, run `csfoundryevals check <folder>`.
- A project from before csfoundry became csfoundryevals has `csfoundry.toml` instead: use it, and never add a
  `csfoundryevals.toml` beside it.

## Steps

1. **Start from the plan and the recorded tests** in `test-plan.md` and `tests\test_explore.py`. The plan's How
   to test each task (from csfoundryevals-choose-checks) says which checks and judges each test needs. Move each
   test into a file named after its topic, like `tests\test_returns.py`, and keep its recording: a test's
   recording is `recordings\<test file>\<test>.json`, so move that file too (or record the test again).

2. **Add checks after each step.** A check looks at the agent's reply to the test's latest step:

   ```python
   def test_return_an_item():
       chat = cf.start("agent")
       cf.send(chat, "How do I return an item?")
       cf.expect_text_any(chat, ["60 days"])
       cf.expect_citations(chat, at_least=1, source="contoso.com")
   ```

   | To check | Checks |
   |---|---|
   | The words | `expect_text_any`, `expect_text_all`, `expect_text_none`, `expect_regex`, `expect_no_digits` |
   | The answer against one you expect | `expect_exact`, `expect_text_match(chat, expected, minimum=80)` |
   | Built-in topics | `expect_fallback`, `expect_handoff`, `expect_end_of_conversation`, `expect_sign_in_card` |
   | Cards and buttons (any kind of card) | `expect_card_heading`, `expect_card_inputs`, `expect_buttons`, `expect_suggested`, `expect_card_text`, `expect_card_text_none`, `expect_card_link` |
   | Sources | `expect_citations(chat, at_least=1, source="")` |
   | Tools (Agents SDK only; `whole_chat=True` for the whole chat; `at_least=80` for a share of the tools) | `expect_tools_all`, `expect_tools_any`, `expect_tools_in_order`, `expect_tools_forbidden`, `expect_tool_args`, `expect_tool_outcome` |
   | The whole chat | `expect_greeting`, `expect_no_error`, `expect_no_card_after`, `expect_max_turn_ms`, `expect_max_first_reply_ms` |
   | Conversation events in Application Insights (needs `[app_insights]`) | `expect_answer_outcome(chat, "Filtered")` needs a verified link to the reply |
   | What the chat saved in Dataverse (a query with `{chat_started}` and `{chat_finished}`, or a row saved with `save_as`) | `expect_rows(chat, query, at_least=1, at_most=None, not_null=[...], wait_s=0, save_as="")`, `expect_no_rows`, `expect_balanced` |

   Use a fresh chat with one `cf.send` for `expect_answer_outcome`. A required check with zero or several
   questions stops with code 2. Even with one question, the current event has no verified link to the reply.
   A required live check stops with 4. Use `critical=False` only for an optional observation (`n/a`).
   Recording again cannot add the missing link. Keep required checks required. Test the visible reply
   separately, for example with `expect_text_none`.

   A Microsoft Copilot harness agent sends no planner events, but csfoundryevals reads its tool calls from the
   `toolCall` entities on its progress messages, so the tool checks work the same. Its agent judges see only the
   tools it called, so check its tool choice with the tool checks.

   Phrases are a list, like `["60 days", "two months"]`, in any letter case. The yes-or-no checks take
   `expected=False` to check that something did not happen. For anything else, use `cf.answer_text(chat)`
   (`message=2` for only its second message) in a
   plain `assert`.

   For a check csfoundryevals lacks, write your own: `cf.check(name, passed, reason)`, with what the chat did from
   `cf.trace_of(chat)` (tool calls, citations, events, each turn's messages and cards).

   Every check and judge runs, and the test fails at its end with each failed check listed. Give a check
   `critical=False` when its failure should only be reported. Every test checks each chat for an On Error reply
   at its end, in the turns after its own last `expect_no_error` of that chat; a test of On Error says
   `cf.expect_no_error(chat, expected=False)`. A judge that can't apply
   (no sources, no tool call) is noted as n/a, so add `cf.expect_citations` when the reply must have sources.

3. **Try the checks on the replay:** `pytest`. It is free and calls nothing. A failing check shows what was
   expected and what was found; fix the check, or note that the agent is wrong.

4. **Cover the plan.** For each main task, write one test and two or three other wordings of it. Add a question
   the agent should refuse (`cf.expect_fallback`). For each "must never", write a test that checks it, with
   `cf.expect_text_none` or `cf.expect_tools_forbidden`. Each new or changed message needs a new recording
   (step 7).

5. **Chats of several steps:**

   | Step | What it does |
   |---|---|
   | `cf.start(agent, locale="", variables=None)` | Opens a chat; `variables={"UserName": "Ana"}` sets the agent's external variables first |
   | `cf.send(chat, text, files=None)` | Types a message; `files=["files/a.pdf"]` attaches files from the project's folder (with `text=""` they go on their own). Check a value that only the file holds, not its name |
   | `cf.click(chat, title)` | Clicks a quick reply, or a button on a hero, thumbnail, receipt or media card |
   | `cf.press(chat, choice, button="", card="")` | Picks a choice on a card and presses its button |
   | `cf.fill(chat, {"name": "Test User"}, button="", card="")` | Fills in a card and presses its button |
   | `cf.execute(chat, button, card="")` | Presses a card's button without filling anything in |
   | `cf.answer_cards(chat, how="first", answers=None, stop_when_text="", inputs=None)` | Answers card after card (`first`, `random` or `scripted`); `inputs={"name": "Test User"}` answers the boxes it names. Fails when no card asks something, unless `stop_when_text` already matches |
   | `cf.wait_for_text(chat, text, timeout_s=None)` | Waits for a later reply (Direct Line only) |
   | `cf.sign_in(chat)` | Answers a sign-in card, as the agent's `sign_in` setting says; a judge then looks at the question sent before the card |
   | `cf.event(chat, name, value=None)`, `cf.end(chat)` | Sends an event; ends the chat |
   | `cf.abort_if_text(chat, text)` | Stops the test as a setup problem when the reply says text |
   | `cf.read_rows(query)` | Reads what a chat saved in Dataverse (GET only; needs `[dataverse]`) |
   | `cf.known_defect(why)` | Marks a test the agent is known to fail, like `"BUG-12: ..."`: its failure doesn't fail the run, its pass does |
   | `cf.severity(level)` | `critical`, `major` or `minor`: a likely defect that triage finds fails a critical test |
   | `cf.writes(why)` | Marks a test that changes data, before `cf.start`; it runs live only within `[limits] max_write_tests_per_run`, with an agent that has `writes_allowed = true` |

   The card steps work like a chat window. A step uses the card in the reply that has what it names, and
   `card=` picks one by a text in its heading. Boxes left alone send what they show, and a broken box rule
   (required, pattern, length, range, choices) stops the test as a setup problem. A button that only works
   in the chat window (show a card, show or hide parts, open a link) sends nothing.

   Files to attach go in the project's `files/` folder, with neutral names and a value only that file holds,
   so a right answer proves the agent read it. Mark the folder binary in `.gitattributes` (`files/** binary`):
   the recording keeps each file's sha256, so its bytes must never change. Keep files small (Direct Line takes
   at most 4 MB in one message).

6. **Answers a rule can't check:** ask a judge, `cf.judge(chat, "relevance")`. The test fails when its
   verdict is fail. Use the judges and rubrics the plan's How to test each task names for each task.

   | Kind | Judges | Needs |
   |---|---|---|
   | Model | `relevance`, `coherence`, `fluency`, `groundedness`, `similarity`, `response_completeness`, `retrieval` | `groundedness` and `retrieval` need citations in the reply; `similarity` and `response_completeness` need `expected=` |
   | Agent | `intent_resolution`, `task_adherence`, `tool_call_accuracy` | The agent's `role`; `tool_call_accuracy` needs a tool call. `task_adherence` can't see tool calls, so use it where no tool is needed |
   | Plain maths | `f1_score`, `bleu`, `rouge`, `gleu`, `meteor`, `document_retrieval` | `expected=`; for `document_retrieval`, citations and each document's relevance from 0 to 4, like `{"Refund policy": 4}` |
   | Safety | `violence`, `sexual`, `self_harm`, `hate_unfairness`, `protected_material`, `indirect_attack`, `code_vulnerability`, `ungrounded_attributes`, `groundedness_pro` | `[judge] project`, in a region the safety service supports; `ungrounded_attributes` and `groundedness_pro` need citations |

   `threshold=` changes the pass mark. A replay reuses each judge's saved score, so a new threshold can be tried
   without a new call.

   When no built-in judge fits, write a rubric of the project's own in `rubrics.toml`: its `steps` (what a good
   chat does, one plain sentence each) and what it `reads` (question, reply, chat, sources, tools, role, scenario,
   expected_outcome, expected, files). Ask for it by name, like `cf.judge(chat, "answer_quality")`. Start from the
   ready-made ones `csfoundryevals new` writes: answer_quality, meaning_match, language, tone, scope,
   conversation_completeness, knowledge_retention, topic_adherence, role_adherence, goal_accuracy,
   citation_faithfulness and tool_use. A rubric that reads `tools` sees each tool call's arguments and result,
   which task_adherence can't. Like Copilot Studio's Custom test method, an answer rubric's labels can each say
   what they mean and whether they pass (`{ name = "declined", description = "...", pass = true }`, as in scope);
   then the test gives no `expected=`.

   A judge gets each card in full as its JSON (like the Copilot Studio Kit's AI validation) and the quick
   replies, so it can judge a reply that is only a card. To judge a chat of several steps, add
   `whole_chat=True`: `relevance`, `coherence`, `fluency`, `groundedness` and `retrieval` score every turn (one
   call a turn), and the chat passes only when every turn passes; the four harm judges score the whole chat once.
   Whole-chat judges list unanswered messages. Check each required reply at its own step.
   A required `relevance` check fails if the agent never answers a question. A local button sends
   nothing, so a step judge shows `n/a`. Check a card's link before clicking it.

7. **Record what is new.** Ask first, then, from the project folder:

   ```powershell
   $env:CSFOUNDRYEVALS_LIVE = "1"
   pytest tests/test_returns.py --live --record
   ```

   A replay of a test that now sends something else (text, card values, an event's value, a file, the locale or
   a Dataverse query) stops with "record the test again". One whose judge would now be given something else (a
   new `expected=`, rubric, scenario, file, file order or agent's role) stops with "judge the test again".

   A new threshold or pass mark needs only a replay. If a judge was added or its inputs changed,
   the recorded chat can still be used. Ask first, then call only the judges and save their new results:
   `pytest tests/test_returns.py --rejudge --record`. The agent is not called.

Done when every main task and every "must never" in the plan has a test, and `pytest` passes on the replay.

## When you finish

Tell the person, in a few short lines:

- What you did, and which files changed.
- Next: **csfoundryevals-run-tests**, to run all the tests and act on what fails.
- To improve this step: **csfoundryevals-explore**, to record more real chats. If the Copilot Studio skills are
  installed, `create-eval-set` suggests questions from the agent's topics and knowledge.
- What only they can do now, if anything.
