---
name: akasha-retro
description: Find what stops the work of the team again and again, and turn it into a check of the team. Use when an administrator asks for a retro, or says that the same failure keeps coming back.
---

# Retro: grow the checks from the problems

A team starts with few checks: the commands that it already has. A rule grows when the same problem comes back. Talk
with the administrator in their language.

1. Run `akasha retro`. It shows the checks that failed most, the checks that passed on a computer and failed on
   GitHub, and the review rounds of the plans, for the whole team (from the merged pull requests). The actions that
   Akasha stopped come only from the computer that runs the retro. It also shows what the merged tasks used, as
   an estimate at the list prices of the API: each phase on average, the tasks that used most, the part of the
   main session, and what one repair of each kind costs (of the preview, the plan, the checks, the result, the
   landing). `akasha usage <task>` shows one task of this computer by phase, with each repair. A phase that costs
   much, or a repair that comes often, is a problem to find the cause of, like a check that fails often.
   Separate observed repeated approval questions from suppressed duplicate requests. Check why a task needed
   approval again. Keep local counts separate from merged task counts and avoid inferring consent from metrics.
2. Review each proposed lesson against current code. Check the example, owner and test with `akasha context`.
   The counts describe observations. A matching name or a declared wrapper alone cannot demonstrate reuse.
   Prefer one executable regression test or an existing rule. Keep a decision and its reason in the area's
   `decisions` only when another worker will need it. Never promote a proposal without team review.
3. Tell the administrator, in simple words, which problem repeats and what one check would stop it before the merge.
   Take the lightest form that stops it:
   - A wrong line that a pattern can find (a table that the code reads without its view, a client that the code
     calls without its wrapper): one rule of `[rules.<name>]` in `akasha.toml`, with the pattern and what to do in
     its place. It needs no code, the AI meets it right after the edit, and it looks only at new lines.
   - All else: a check, which is a command that fails on the problem, for example a test or a small script.
4. When the administrator agrees, add the rule or the check as an Akasha task (akasha-build): the preview is a short
   page that shows the problem and what the new rule or check reports. A check goes into `[checks]` of `akasha.toml`.
5. When a new check finds problems in the existing code, keep a list of the existing problems that the check accepts,
   and let the list only get shorter. Else the first day of the check stops each task. A rule of `[rules]` needs no
   such list.
6. `akasha retro` also names the rules that edits broke most. A rule that many edits break is a rule that the AI did
   not know before it wrote: add one line for it to the guide of the team (`[guides]`).
