# Working on csfoundryevals

`csfoundryevals` tests any Microsoft Copilot Studio agent with short Python tests, and judges answers with the Azure
AI Evaluation SDK. It is a sister of csevals (data-file tests, DeepEval judges) and reuses csevals' lessons: how
to reach every agent and sign-in, masking, record and replay, plain checks before judges, readable reasons.

The people who read and change this project are class 12 (CBSE) students. Every file must look like a class 12
student wrote it by hand, and that student must be able to explain every line.

## Ground rules

- Never open, print or copy a `.env` file. Code reads only the variable names it needs.
- Never print or save tokens, secrets, IDs or e-mail addresses: everything goes through `masking.py`.
- No live calls (agents, judges, Dataverse) except in a live run, and only with `--live` and `CSFOUNDRYEVALS_LIVE=1`.
  A rejudge (`--rejudge` and `CSFOUNDRYEVALS_LIVE=1`) calls the judges only.
- New packages only with the owner's OK, from the approved feed (`https://packagefeedproxy.microsoft.io/pypi/simple/`),
  pinned in `requirements.lock.txt` or `requirements-dev.lock.txt`.
- Commit or push only when the owner asks.
- The skills live in `csfoundryevals/templates/skills`. After changing one, run
  `.\.venv\Scripts\csfoundryevals skills .` to update this repository's copies in `.claude/skills` and
  `.agents/skills` (`tests/test_skills.py` checks them, and checks that every step, check, judge and command a
  skill names is real). Write them in short, plain sentences, like the rest of the project.
  The maintainers' `csfoundryevals-fix-loop` skill is not shipped: it lives only in `.claude/skills` and
  `.agents/skills`. Change both copies the same way (`tests/test_skills.py` checks that they match).
- Tests never hold a token-shaped text, even a made-up one: build it from plain text when the test runs
  (`made_up_part` in `tests/test_masking.py`). Secret scanners on GitHub and Azure DevOps flag such text.

## Write it like a person, not like an AI

- Short, one-line docstrings that say what the function is for.
- Comments only where a person would add one: to explain *why*, or a step that isn't obvious.
- Write the plain version first. No code "just in case": no extra checks, wrappers, layers or options.
- Name things after what they are (`read_project`, `send_text`), not `process`, `handle`, `manager` or `utils`.
- No emojis, decorative banners or polished marketing words in code, comments or output.
- If a student couldn't explain a line, rewrite it more simply.

## Keep the code simple (class 12 level)

- Plain functions, `for` loops, `if` statements, lists, dictionaries and files. Join strings with `+`.
  Write counters as `count = count + 1`.
- A few small, clearly named functions instead of one long one. One file for each job, named after it, and
  about 300 lines per file at most.
- A chat, a turn, a check's result and a judge's result are plain dictionaries.
- Avoid type hints, list comprehensions, lambdas, generators written by hand, decorators, and clever one-liners.
- No classes of our own. Tests are plain functions too: no fixtures or decorators to learn.
- `async` code only in the Agents SDK channel (`agents_sdk.py`), because the Agents SDK needs it, with a short
  comment explaining it.

## Checks and judges must be explainable

- Every pass or fail has a reason a student can read: which check, what was expected, what was found.
- Plain-code checks come first. A judge (an Azure AI Evaluation SDK evaluator) is used only where a rule can't
  decide.
- Every judge call (what it was given and what it answered) is saved, masked, and linked from the report.

## After every change

```powershell
.\.venv\Scripts\csfoundryevals selftest
.\.venv\Scripts\ruff check csfoundryevals csfoundry tests examples
.\.venv\Scripts\ruff format --check csfoundryevals csfoundry tests examples
```
