# The sample agents

`examples/shop` tests four small, public Copilot Studio agents. They are csevals' sample agents: csevals'
[docs/sample-agents.md](https://github.com/kroy92/csevals/blob/main/docs/sample-agents.md) says what each one
contains and how to build it again. Every test was recorded live, so plain `pytest` in `examples/shop` replays
them offline.

| Agent | What it has | How csfoundry reaches it | Tests |
|---|---|---|---|
| CSE-Policy | Generative answers from one gov.uk page, with a citation for every statement; it declines other questions | Direct Line, token endpoint | `tests/test_policy.py`: citations, groundedness and relevance, a whole chat, harm judges, a refusal, rubrics, a question in French that gets its answer in English, and a deadline worked out from an attached file (also when the file came a turn earlier) |
| CSE-Classic | Classic orchestration: fixed replies, quick replies, an Adaptive Card form, a slow tool, a handoff, the end of a chat and On Error; and a Check my file topic (added for csfoundry) that names the files attached to a message, or asks for one with a File question | Direct Line, token endpoint | `tests/test_classic.py`: quick replies, exact text, the card (filled in, and answered by `answer_cards`), waiting for a slow reply, built-in topics, an own rubric, attached files (one, two, and one sent on its own to answer the topic's question) |
| CSE-Copilot | Built on the Microsoft Copilot harness: the same gov.uk guide, and CSE-Orders' order-status workflow as its tool; it answers in the language of the question | Agents SDK, as a signed-in test user (the harness has no Direct Line, and the environment refuses app-only sign-ins) | `tests/test_copilot.py`: a citation, a French answer, the workflow tool with its argument and outcome, and an order number it reads from an attached file. The harness sends no planner events: its tool calls come in `toolCall` entities on its progress messages, which csfoundry reads |
| CSE-Orders | Generative orchestration with tools (agent flows), a child agent and a connected agent (CSE-Policy); "Authenticate with Microsoft" | Agents SDK, as a signed-in test user | `tests/test_orders.py`: tool calls and their arguments, a handoff, a jailbreak stopped by the content filter, a ticket it saves in Dataverse (and none for a question about returns), an order number read from an attached file |

All four live in a developer environment, so they share its limit of about 10 generative answers a minute:
`[limits] max_messages_per_minute = 6` keeps a run under it. CSE-Copilot's messages also use the environment's
Copilot Credits.

## Not in the example yet

These need a person to sign in or a secret from Copilot Studio first, so they are documented in
[sign-in.md](sign-in.md) but not recorded here:

- CSE-Secure: a sign-in card answered with single sign-on (`cf.sign_in`), which needs the test user's saved
  sign-in for the agent's Token exchange URL.
- CSE-Copilot as an app, with no user (`app_certificate`): its environment refuses app-only access ("App-only
  S2S access is not enabled for this environment", 405).
- CSE-Classic over its Direct Line secret (`directline_secret`), which needs the secret from Settings > Security >
  Web channel security.
