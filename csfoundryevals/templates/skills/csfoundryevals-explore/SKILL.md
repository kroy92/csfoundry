---
name: csfoundryevals-explore
description: Records real chats with a Copilot Studio agent through csfoundryevals, as short Python tests with steps but no checks yet, to see what the agent really sends before checking it - its words, cards, buttons, sources, tools and timing. Use after csfoundryevals-choose-checks, or when the agent has changed.
---

# Explore the agent

The six skills, in order: csfoundryevals-setup → csfoundryevals-choose-checks → **csfoundryevals-explore** →
csfoundryevals-write-tests → csfoundryevals-run-tests → csfoundryevals-automate.
This is the third one. Real chats show what the agent really does, so the checks test the right things. Each
chat is recorded once; after that, every run replays it for free.

## Rules

- Run csfoundryevals as `csfoundryevals`, and pytest as `pytest`. If they are not found, use
  `.\.venv\Scripts\csfoundryevals` and `.\.venv\Scripts\pytest`. If neither works, csfoundryevals is not installed:
  send the person to [Start on a new computer](https://github.com/kroy92/csfoundryevals#start-on-a-new-computer).
- Never open, print or copy a `.env` file. Tell the person which names to fill in.
- Ask the person before any live run (`--live`). It talks to the real agent and judge, uses the agent's
  message limit, and costs money. It also needs `CSFOUNDRYEVALS_LIVE=1`.
- In `csfoundryevals.toml`, write IDs, addresses and secrets as `env:NAME`, never as values.
- Some steps only a person can do: publish or share the agent, make app registrations, give consent, sign in.
  List them for the person, then wait.
- After every change to `csfoundryevals.toml`, run `csfoundryevals check <folder>`.
- A project from before csfoundry became csfoundryevals has `csfoundry.toml` instead: use it, and never add a
  `csfoundryevals.toml` beside it.

## Steps

1. **Write one short test for each row** of How to test each task in `test-plan.md` (from
   csfoundryevals-choose-checks; without it, one for each main task and one for a question the agent should refuse).
   Put them in `tests\test_explore.py`, with steps only, no checks yet:

   ```python
   import csfoundryevals as cf


   def test_return_an_item():
       chat = cf.start("agent")
       cf.send(chat, "How do I return an item?")
   ```

   The name in `cf.start` is the agent's name in `csfoundryevals.toml`. For a chat of several steps, add them:
   `cf.click`, `cf.press`, `cf.fill`, `cf.wait_for_text` (csfoundryevals-write-tests lists them all). For an agent
   that reads files, put a small file in `files\` (a neutral name, and a value only that file holds) and
   attach it: `cf.send(chat, "What is in the attached file?", files=["files/file-a.txt"])`.

2. **Ask first.** Tell the person you will chat with the real agent, and how many chats. Wait for a yes.

3. **Record them,** from the project folder:

   ```powershell
   $env:CSFOUNDRYEVALS_LIVE = "1"
   pytest tests/test_explore.py --live --record
   ```

   Each test's chat is saved, masked, in `recordings\test_explore\<test>.json`. Messages are paced to
   `[limits] max_messages_per_minute`.

4. **Read what came back.** Open `private\report.html` in the newest folder in `runs\`: each test shows its chat
   as a timeline. In `test-plan.md`, under a heading What the agent does, note for each chat:
   - its words, and the sources it cited;
   - cards: their heading, their input boxes and their buttons;
   - quick replies (the buttons it suggests);
   - the tools it used, and what it sent them (shown only through the Agents SDK);
   - a handoff to a person, an error, or the end of the chat;
   - how long the reply took.

5. **Update the plan** if the agent does something the plan did not expect, or misses a task.

Done when every main task in the plan has a recorded test.

## When you finish

Tell the person, in a few short lines:

- What you did, and which files changed.
- Next: **csfoundryevals-write-tests**, to add checks to these tests. Replays are free, so the checks can be tried
  again and again without calling the agent.
- To improve this step: run this skill again for other wordings and edge cases. If the Copilot Studio skills
  are installed, `chat-directline` or `chat-sdk` can ask a quick one-off question without saving anything.
- What only they can do now, if anything.
