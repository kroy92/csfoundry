# What csfoundryevals can't test

- **Teams and Microsoft 365 Copilot only behaviour.** csfoundryevals talks to an agent over Direct Line or the Agents
  SDK. Teams-only card features (cards that refresh themselves, choices the agent loads while the card is open),
  Teams message extensions and Microsoft 365 Copilot's own answers don't come over those channels.
- **The Customer Conversation harness's own channels**, and voice (telephony, speech).
- **A Microsoft Copilot harness agent over Direct Line:** it has no Native app channel. Use the Agents SDK, as a
  signed-in test user (`examples/shop/tests/test_copilot.py`). As an app, with no user, Microsoft allows it only for
  a Microsoft Copilot harness agent set to No authentication and shared with the app, in a tenant where app-only
  (S2S) access is available; the sample agents' environment refuses it (405).
- **Every generative answer's outcome in Application Insights:** only a generative answers node logs a
  GenerativeAnswers event. With generative orchestration, an answer the orchestrator gives from its knowledge logs
  none, so `cf.expect_answer_outcome` sees only answers that reach such a node, like Conversational boosting.
- **The tools a Microsoft Copilot harness agent could have chosen:** it sends no planner events, only a `toolCall`
  entity for each tool it called. The tool checks work, but the agent judges (`tool_call_accuracy` and the others)
  see only the tools it called, without their descriptions, and a rubric's `tools` read has no planner reasoning.
- **A username and password sign-in:** it is blocked by multifactor authentication, and csfoundryevals never types a
  password. A test user signs in once with a device code or a browser.
- **Buttons that only work in a chat window:** `Action.ShowCard`, `Action.ToggleVisibility`, `Action.OpenUrl`,
  and rich-card buttons that open a link, a file or a call send nothing to the agent. csfoundryevals checks where a link
  goes (`expect_card_link`) instead.
- **What the agent decided without saying it,** over Direct Line: tool calls and the planner's reasoning come only
  through the Agents SDK. Over Direct Line, check the reply and what the chat saved.
- **Earlier tool calls in the SDK's agent judges:** in azure-ai-evaluation 1.18.12, `intent_resolution` and
  `task_adherence` don't show the model the tool calls of earlier turns, and `task_adherence` sees none at all.
  Check tools with `expect_tools_...`, `tool_call_accuracy` and a rubric that reads `tools` or `all_tools`.
- **Generative answers' outcomes without Application Insights:** whether an answer was moderated or found no search
  results is only in the agent's telemetry (`cf.expect_answer_outcome`, with `[app_insights]`).
- **Files bigger than Direct Line takes:** Direct Line refuses a message with more than 4 MB of files
  (`MessageSizeTooBig`). The Agents SDK took 3 MB, but an agent may get a big file without reading it: in
  csfoundryevals' tries, a standard agent read none of the text files of 300 KB or more. Keep test files small.
- **A link as an attachment:** over the Agents SDK neither a standard agent nor a Microsoft Copilot harness agent
  downloaded a public link sent as an attachment, so `files=` takes files from the project only.
- **A file's own name on a Microsoft Copilot harness agent:** the harness renames the files it gets (like
  `file-a-ebbc94e0.txt`). Check what the file says, not its name.
