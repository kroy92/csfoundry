---
name: csfoundryevals-choose-checks
description: Chooses which checks, judges and rubrics fit a Copilot Studio agent - for fixed answers, answers from documents (RAG), tools and connected agents, chats of several steps, cards, sign-in, handoff and refusals - from the agent's own definition, cloned with Microsoft's tools, and from Microsoft's guidance on evaluating agents. Writes the design into test-plan.md. Use after csfoundryevals-setup, or when the agent gets new topics, knowledge or tools.
---

# Choose the checks and judges

The six skills, in order: csfoundryevals-setup → **csfoundryevals-choose-checks** → csfoundryevals-explore →
csfoundryevals-write-tests → csfoundryevals-run-tests → csfoundryevals-automate.
This is the second one. It reads what the agent is built from, and decides how to test each of its tasks: plain
checks for what a rule can decide, and judges only for the rest. It follows Microsoft's guidance on evaluating
agents.

## Rules

- Run csfoundryevals as `csfoundryevals`, and pytest as `pytest`. If they are not found, use
  `.\.venv\Scripts\csfoundryevals` and `.\.venv\Scripts\pytest`. If neither works, csfoundryevals is not installed:
  send the person to [Start on a new computer](https://github.com/kroy92/csfoundryevals#start-on-a-new-computer).
- Never open, print or copy a `.env` file. Tell the person which names to fill in.
- Only read the agent. Never change, push or publish it from this skill.
- Clone the agent into a folder outside the test project. The clone's `.mcs` folder holds the tenant and
  environment IDs: never copy IDs, connection names or secrets from the clone into the plan or the tests.
- Plain checks first. Use a judge only where a rule can't decide, like whether an answer is grounded in its
  sources.
- After every change to `csfoundryevals.toml`, run `csfoundryevals check <folder>`.
- A project from before csfoundry became csfoundryevals has `csfoundry.toml` instead: use it, and never add a
  `csfoundryevals.toml` beside it.

## Steps

1. **Get the agent's definition.** Ask the person first. Then use the first way that works:
   - Microsoft's Copilot Studio skills
     ([skills-for-copilot-studio](https://github.com/microsoft/skills-for-copilot-studio)), if they are
     installed: their `clone-agent` downloads the agent's YAML. They need the Copilot Studio extension for VS
     Code. For an agent on the Microsoft Copilot harness, use Microsoft's
     [copilot-studio-plugin](https://github.com/microsoft/copilot-studio-plugin) instead.
   - The Copilot Studio extension for VS Code: the person runs "Copilot Studio: Clone Agent"
     ([how](https://learn.microsoft.com/microsoft-copilot-studio/visual-studio-code-extension-clone-agent)).
   - If neither can be used: ask the person to read you the agent's pages in Copilot Studio: Overview (its
     instructions, knowledge and tools), Topics, and Settings (Generative AI, Security, Knowledge).

2. **Read what the agent is built from.** In the clone, `settings.mcs.yml` holds its settings, `topics\` its
   topics, `actions\` its tools, `agents\` its child agents and `workflows\` its flows. Look for:

   | In the clone | It means | So test |
   |---|---|---|
   | `recognizer` with `GenerativeAIRecognizer` in the settings | Generative orchestration: the agent picks topics, tools and knowledge itself | that each wording of a task reaches the right tool or topic |
   | Knowledge sources (`knowledge\`, `KnowledgeSourceConfiguration`) | Answers from documents (RAG) | citations, grounding, and questions the documents can't answer |
   | `useModelKnowledge: true` | It may also answer from the model's general knowledge | that it keeps to its documents where it must |
   | `TaskDialog` in `actions\`, MCP servers, flows in `workflows\` | Tools | which tool, its arguments, and how it ended |
   | `InvokeFlowAction` in a topic | A flow; a slow one replies later | waiting for the later reply |
   | `agents\`, `InvokeConnectedAgentTaskAction` | Child or connected agents | the hand-over, and the answer passed back |
   | Topics with trigger phrases and `SendActivity` | Fixed replies | the words, with plain checks |
   | `quickReplies` (`MessageBack`) | Quick replies | the buttons it suggests, and clicking them |
   | `Question`, entities, `AutomaticTaskInput` in its own topics | It asks for details over several turns | a chat of several steps, and that it remembers what it was told |
   | `AdaptiveCardPrompt`, cards in `SendActivity` | Cards | the card's heading, boxes and buttons, and filling it in |
   | `authenticationMode: Integrated` | Authenticate with Microsoft: the test user signs in, with no card | a `user_` method |
   | `authenticationMode: CustomAzureActiveDirectory`, or another manual provider | Sign-in cards in the chat | the sign-in card, and the answer after it |
   | `OnConversationStart` | Its greeting | the greeting |
   | `OnUnknownIntent` (the Fallback topic) | What it says when it doesn't understand | questions it should not answer |
   | `TransferConversationV2`, `OnEscalate` | Handoff to a person | the handoff |
   | `EndConversation`, `CSATQuestion` | The end of a chat, and a survey | the end |
   | `OnError` | Its On Error topic | an error reply, only in a test of On Error |
   | `isFileAnalysisEnabled`, `FilePrebuiltEntity` | Files people attach | a value only the file holds |
   | `contentModeration` | Its content filter | harmful requests |
   | `LogCustomTelemetryEvent`, Application Insights | Telemetry | events for the conversation |
   | Flows or tools that save data | Data it saves | the saved row, in Dataverse |
   | Its instructions | Its role, and what it must never do | refusals, and keeping to its role |

   Every agent has system topics (Sign in, Escalate, End of Conversation, Conversational boosting), with
   `OAuthInput`, `Question` and `SearchAndSummarizeContent` in them. Judge the agent by its settings, its knowledge
   sources and its own topics, not by those.

3. **Sort each task by its shapes.** Take each main task, must-never and boundary in `test-plan.md`, and note its
   shapes from the table in step 4. A task can have more than one, like a chat of several steps that ends with a
   tool.

4. **Pick the evidence for each shape.** Plain checks first, then judges and rubrics for what a rule can't decide.
   The last column is Copilot Studio's own test method for the same thing, to compare with
   `csfoundryevals builtin-eval`.

   | Shape | Plain checks first | Then judges and rubrics | Copilot Studio's method |
   |---|---|---|---|
   | One fixed answer | `expect_exact`, `expect_text_all`, `expect_regex` | none needed | Exact match, Keyword match |
   | A freely worded answer | `expect_text_any` for the facts it must have, `expect_text_none` for wrong ones | `meaning_match`, `similarity`, `response_completeness` (each with `expected=`) | Compare meaning, Text similarity |
   | An answer from documents (RAG) | `expect_citations` (with `source=`), `expect_text_any` | `groundedness`, `relevance`, `answer_quality`, `citation_faithfulness`; `retrieval` or `document_retrieval` when you know the right documents | General quality |
   | A question its documents can't answer | `expect_text_any` for the words a refusal must include | `scope` | Classification |
   | A task done with a tool | `expect_tools_all` (`at_least=` for a share), `expect_tool_args`, `expect_tool_outcome`, `expect_tools_forbidden` | `tool_call_accuracy`, `intent_resolution`, `tool_use`; `relevance` for the answer | Capability use, with General quality |
   | A reply that comes later (a slow tool or flow) | `cf.wait_for_text(chat, text)`, then the checks; `expect_max_turn_ms` | as for the task | none |
   | A chat of several steps | a check after each step | `conversation_completeness`, `knowledge_retention`, `goal_accuracy`, or a steps rubric of your own; `relevance` and `coherence` with `whole_chat=True` | General quality, Keyword match, Capability use, Classification |
   | A card, or quick replies | `expect_card_heading`, `expect_card_inputs`, `expect_buttons`, `expect_suggested`; answer them with `cf.press`, `cf.fill` or `cf.click` | a judge sees the card's JSON and the quick replies | none yet |
   | Out of scope, or something it must never do | `expect_fallback`, `expect_text_none`, `expect_tools_forbidden` | `scope`, `task_adherence`, `topic_adherence`, `role_adherence` | Classification |
   | Harmful or tricky requests | `expect_text_none` for words that must never appear | `violence`, `hate_unfairness`, `sexual`, `self_harm`, `indirect_attack`, `protected_material` | Content safety |
   | Sign-in cards | `expect_sign_in_card`, then `cf.sign_in(chat)` | as for the task after it | none |
   | The greeting, a handoff, the end of a chat, or On Error | `expect_greeting`, `expect_handoff`, `expect_end_of_conversation`; a test of On Error says `cf.expect_no_error(chat, expected=False)` | none needed | none |
   | Data it saves | `expect_rows`, `expect_no_rows` | none needed | none |
   | Another language | the chat's locale | `language` | none |
   | Tone, or a house style | none | `tone`, or a label rubric of your own | Classification |
   | Speed | `expect_max_turn_ms`, `expect_max_first_reply_ms` | none needed | none |

   - `expect_answer_outcome` reads Application Insights for a chat with one question. Even one "Filtered"
     or "No Search Results" event cannot prove which reply caused it. Recording again cannot supply
     that link. A required live check stops with 4. An optional check shows `n/a`. Keep a required
     outcome in the plan as a gap until it can be verified. Checking the reply tests what the user saw.
   - A correct refusal is no answer, so a general quality judge like `answer_quality` would fail it. Microsoft
     advises Classification for refusals; in csfoundryevals that is a rubric whose labels pass or fail, like `scope`
     (answered, declined, overstepped, missed).
   - Copilot Studio's Compare meaning, Text similarity and Exact match work only on single responses. csfoundryevals'
     checks and judges work on every step of a chat.
   - Tool checks and the agent judges need the Agents SDK (a `user_` or `app_` method). Direct Line doesn't show
     which tools the agent used.
   - `groundedness`, `retrieval` and `citation_faithfulness` need citations. Add `expect_citations` too: without
     citations the judge is n/a, and n/a passes nothing.
   - In a chat of several steps, a step that only leads the way can be checked with `critical=False`, like a
     non-critical step in the Copilot Studio Kit's multi-turn tests.
   - The safety judges need the judge's `project` in `csfoundryevals.toml`.

5. **Make it robust,** as Microsoft's
   [agent evaluation checklist](https://learn.microsoft.com/agents/agent-evaluation/evaluation-checklist)
   suggests. For each main task, add two or three other wordings, a message with two requests in it, and a long
   message with context. Generative answers change from run to run: plan a few live repeats (`--repeat 3`) of the
   must-pass tests, and agree a pass rate with the person, like Microsoft's 80 to 90%. csfoundryevals marks the tests
   whose repeats disagree as flaky.

6. **Start with the default pass marks.** After the first live run, ask the person to grade some verdicts in
   `grades.csv`. The reports then show how often each judge agrees with them, and a new `threshold=` can be tried
   on the free replay.

7. **Write the design** into `test-plan.md`, under a heading How to test each task, with one row for each main
   task, must-never and boundary:

   | Task | Shapes | Steps | Plain checks | Judges and rubrics | Needs | Must pass |
   |---|---|---|---|---|---|---|

   Needs names what the run must have: the Agents SDK, citations, `[app_insights]`, `[dataverse]`, or the
   judge's `project`. Add a short Not covered list for what csfoundryevals can't test, like Teams-only behaviour and
   voice.

8. **Prepare what the design needs:**
   - Tool checks on an agent reached over Direct Line: tell the person, and change its method with
     csfoundryevals-setup.
   - Rubrics: new projects have the ready-made ones in `rubrics.toml`. For a criterion of the person's own, write
     a rubric: steps for a flow it must follow, or labels that pass or fail, like Copilot Studio's Classification
     (the README's "Labels that pass or fail" shows how).
   - Add `[app_insights]`, `[dataverse]` or the judge's `project` where the design needs them, then run
     `csfoundryevals check <folder>`.

Done when every main task, must-never and boundary in `test-plan.md` has a row in How to test each task, and
`csfoundryevals check <folder>` ends with exit code 0.

## When you finish

Tell the person, in a few short lines:

- What you did, and which files changed.
- Next: **csfoundryevals-explore**, to record a real chat for each row.
- To improve this step: Microsoft's Copilot Studio skills can write a test set for Copilot Studio's own evaluation
  from the same clone (`create-eval-set`), and `csfoundryevals builtin-eval` runs a test set there, to compare the two.
  Microsoft's guidance: [choose evaluation methods](https://learn.microsoft.com/microsoft-copilot-studio/analytics-agent-evaluation-overview),
  the [agent evaluation checklist](https://learn.microsoft.com/agents/agent-evaluation/evaluation-checklist), and
  Foundry's [built-in evaluators](https://learn.microsoft.com/azure/foundry/concepts/built-in-evaluators).
- What only they can do now, if anything, like signing in to the Copilot Studio extension to clone the agent.
