---
name: csfoundryevals-fix-loop
description: Fix review findings in the csfoundryevals source repository. Use when a maintainer asks to plan, implement, test and independently review fixes in a loop until the agreed issues are resolved. For a review alone, report findings without starting this loop.
---

# Fix review findings until the checks and review agree

Run this workflow in the csfoundryevals source checkout. A project that just uses the package
doesn't contain the runner's source and tests. Never edit an installed package.

Use the findings the user names. With no arguments, resume unfinished work or use the reliability
list below. Calling this skill to fix issues requests automatic progress through the final review.
Do the work in this session. Don't stop after writing a plan or tell the user to run each phase.

## Before editing

1. Read `AGENTS.md`, the working changes and the relevant tests. Preserve the user's edits.
   Keep this loop offline. Never open, print or copy a `.env` file. Use `masking.py` for output.
   Use fakes for services, credentials, clocks and recording writes. No live runs, paid calls,
   real recording changes, new packages, commits, pushes, merges or releases.
2. Find the matching plan, changes, research, reviews and refinement under `.copilot-tracking`.
   For this review, start with `plans/2026-12-31/reliable-evaluations-plan.md` under that folder.
   In `reviews/logs/2026-12-31`, read the `reliable-evaluations` files ending in
   `-refinement.md`, `-review.md` and `-review-2.md`, then any later reviews for the same work.
   Keep older decisions and evidence intact.
   If tracking files are absent, use the supplied findings and current source to start a local plan.
3. With HVE Core, use the `rpi` coordinator in automatic mode with deep plan critique and both
   review and refinement. Reuse decisions and session state. Check previous fixes against today's
   code. If a phase skill is unavailable, perform its steps below directly and say which you ran
   yourself. Slash commands are assistant actions. Never run them in a terminal.
4. In the plan, give each issue a stable number, expected result, reproduction and test.
   Use the matching changes log to save the pass number, evidence, status and next action.
   After interruption, check the diff and resume the first unresolved item. Retest changed files.
   Only count results from the current version. Never treat a prior green run as proof of a fix.

## Default reliability list

Keep the numbered review comments separate from the earlier RV numbers. Check that the first
four RV fixes still hold. Include RV-005 as its own recording task and RV-006 as a telemetry task.
Extend the existing plan with the phases below. Reuse matching tasks on later runs.

### P09. Protect recordings and test results

- RV-005. Skip a test after it opens a chat. In both recording modes the old recording must
  remain unchanged. Also check ordinary failures, interrupted runs and expected failures.
- #3. Two plain pytest tests with the same file and function names in different packages must
  collect and run. Catch real recording clashes before conflicting reads or writes, including
  parameters, helpers and parallel workers. A text search for `cf.start` alone misses helpers.
- #5. A skipped teardown must preserve a pass, failure or known defect. Keep a genuine skip.
  Check the report, history and whether the writer ran.

### P10. Handle missing telemetry

- RV-006. Try an empty or invalid HTTP 200 body, missing tables, missing or null columns or rows,
  and uneven rows. Required evidence stops with code 4. Optional checks record `n/a` and continue.
- #4. Exercise a direct read timeout and a body read timeout wrapped in a connection error.
  Keep genuine connection and sign-in failures distinct.
- #6 and #12. Check the timeout actually passed to the request. Include slow credentials,
  oversleep, a late result and waits of 0, 1, 20 and 30 seconds. Zero permits one normal read.
  A positive wait includes preparation. Never start a request after expiry. Explain when no read ran.
- #7. Try both directions of clock skew and staggered events. Explain uncertain timing accurately.
  A timestamp, a conversation or one matching row cannot prove which reply produced an event.
  Keep the required shop test and the warning on old evidence.

### P11. Make judgments and reports accurate

- #1. Separate a card step that sent nothing from a sent question that got no reply. Preserve
  the agreed empty-step behavior and unchanged transcript judges. Check the final test outcome.
  Setting `critical=True` on `n/a` alone cannot fail a test. Don't silently change this policy.
  The owner decided (D3) that `answer_cards` with no card to answer fails, unless its
  `stop_when_text` already matches. That empty step keeps the agreed behavior.
- #10. Distinguish an absent verdict, a changed span and reordered calls. Preserve the protection
  against comparing different material, including mixed rubrics and affected old waits.
- #11. Run the safety test alone and in both orders with another test. Restore hidden values
  and aliases after the test. Leave production masking intact.
- #13. Identify new built-in evaluations in both reports. Preserve original capture dates and
  keep undated historical results unknown. Never invent a recording date.

### P12. Keep guidance in sync

- #2. Check setup, choosing checks, writing tests, troubleshooting, limitations and the shop example.
  Explain why recording again cannot prove attribution. Keep generic advice valid for other tests.
- #8. Cover current pass marks, built-in verdict combinations, path clashes, duplicate and empty
  grades files, and the capture column in the changelog. Invalid alone or with Pass gives 4.
  Fail with Invalid gives 1. Error with Fail gives 4.
- #9. Align the printed meaning of code 4, troubleshooting and run instructions. Distinguish a
  retryable failure from evidence that no retry can supply.
- Include these template updates explicitly in the new phase. Edit skills in
  `csfoundryevals/templates/skills` and run `.\.venv\Scripts\csfoundryevals skills .`.
  Check both generated copies. Don't hand-edit them or change this workflow to waive a check.
  This skill is not shipped. It lives only in `.claude/skills` and `.agents/skills`, so change
  both copies the same way. `tests/test_skills.py` checks that they match.

## Repeat until verified

1. **Plan and challenge.** Use `rpi-plan` with a deep critique before implementation.
   Check the proposed fixes against the requirements, callers and failure cases. Resolve conflicts
   using evidence. Mark a refuted claim with its counterexample. Keep unresolved claims open.
2. **Reproduce and fix.** Use `rpi-implement`. Start with the highest risk. For each code defect,
   show a failing regression first, make the smallest correction and repeat that test with a
   passing control. For guidance, compare the exact advice with observed behavior. Never remove,
   skip or weaken tests to get a pass. Keep unrelated improvements out of the loop.
3. **Check.** Run the affected tests together. After changes, run the repository checks below.
   Use `git ls-files -- examples/shop` to select the example files. Exclude `.env` and `runs`
   before copying. Copy the current working files, including uncommitted edits, to a fresh temporary
   folder with the same layout. Set `$shopCopy` to the copied folder containing `csfoundryevals.toml`.
   Record each command, count and exit code. Inspect the diff and new files for unintended changes.

   ```powershell
   .\.venv\Scripts\csfoundryevals selftest
   .\.venv\Scripts\ruff check csfoundryevals csfoundry tests examples
   .\.venv\Scripts\ruff format --check csfoundryevals csfoundry tests examples
   .\.venv\Scripts\csfoundryevals run $shopCopy
   git diff --check
   git diff --cached --check
   git status --short
   ```

4. **Review.** Run `rpi-review` at deep depth and `rpi-refine` on the implemented work.
   Keep review read-only apart from its records. After later edits recheck every affected
   requirement. Use HVE's repeat-review rules for formal logs. A skipped repeat review does
   not replace a fresh check of the changed behavior.
5. **Challenge the result independently.** Give a fresh read-only reviewer the requirements,
   current diff, new files and tests. Ask for missed failures and regressions without suggesting
   a verdict. Verify each claim yourself. If a second reviewer is unavailable, do a separate
   adversarial pass and clearly say it was a self-review.
6. **Decide and repeat.** Any failing check or confirmed in-scope finding reopens the relevant
   task. Add new regression cases to the plan, update the log and return to step 1. Use a new
   task for a new cause. Recheck any revised plan before editing. After another edit, repeat
   validation and final review on the updated files. Do not end the turn between passes.

Continue while a required issue remains and there is a useful next action. If the same failure
returns, try a different approach supported by the evidence. If nothing improved and no new
approach remains, record a blocker instead of repeating the same attempt. Do the same for a
missing permission, owner decision or unavailable evidence. Finish independent work first.
Save the blocker, attempts and next action. Report what is still open. Never count a blocked
or skipped check as green.

## When you finish

Report success only when every in-scope item is verified or refuted with evidence, all required
checks pass on the final files and the final review finds no unresolved defect in scope.
Report the pass count, changes, check results, reviewer used, remaining risks and tracking paths.
Separate offline confidence from live behavior. Don't start a live run. For a separate request
to evaluate an agent, use **csfoundryevals-run-tests**.
