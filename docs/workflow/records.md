# Task records, progress and usage

[All guides](../README.md) · [How it works](../how-it-works.md)

[Where Akasha keeps its data](#where-akasha-keeps-its-data) · [The notes between the steps](#the-notes-between-the-steps) · [The progress of a task](#the-progress-of-a-task) · [The usage of a task](#the-usage-of-a-task)

## Where Akasha keeps its data

| Data | Where | In git |
|:--|:--|:--|
| Team rules | `akasha.toml` | Yes |
| Records of a task in work | `.docs/tasks/<task>/` | In the branch of the task only |
| Records of each merged task | `.docs/archive/YYYY/MM/YYYY-MM-DD-<task>/` | Yes, with the change |
| The board | Open pull requests with the label `akasha` | GitHub |
| Task state | `.docs/state/` on each computer, and the block in the pull request | No |
| Problems for the retro | `.docs/state/trace.jsonl`, and the stats in the merged pull requests | No |
| The usage of each task | `.docs/state/usage.jsonl`, and its sums in the stats of the pull request | No |
## The notes between the steps

Small changes stay with one worker until the change requires the full workflow. A full task starts a fresh
worker for each stage, including after an upgrade. Plan-only workflows skip the preview stage. Reuse the same
worker for repairs within a stage. The agent engine starts workers following the instructions in the skill
or repository. Akasha checks the handoffs and gates. The session that talks to the person keeps the approvals.

For a large build, work in the order of the reviewed plan. Give each independent block its own worker.
`akasha split` isolates disjoint scopes. The main session runs `akasha join` before the combined checks,
Build handoff and review. `akasha context --task <task>` focuses on the next unfinished step of the build.
An explicit `--scope` selects the files of an assigned block. Verify the step against the plan and its tests.

`akasha handoff` keeps the current commit and check status with the task. Both `akasha resume` and
`akasha status <task> --resume` refresh the context. The latest checked part contributes at most 600 of
the 2,000 characters in the context view. It points back to the record when more detail is needed.

Each stage adds a short part under `## Preview`, `## Plan` or `## Build`. Older seven-field notes still work.

| Required field | What to hand off |
|:--|:--|
| Facts | Evidence with file and line (`path:line`) or a source URL |
| Decisions | The choice and its reason |
| Next | Next action or test, including anything still unverified |

- `akasha notes <task>` examines the part of the step that ends: each field is there (`none` for a field with
  nothing), each fact names a file with a line, and each `path:line` of the part is in the work copy. A reference to
  a file that is not there, or to a line after its end, fails. Akasha keeps the digest of the part that passed.
- At the end of the step of the plan, `akasha notes <task>` also examines `plan.md`: it has steps, each step names
  its files, and each rule of the preview is in a step. That is what the check `scope` asks of the plan alone, with
  the same answer, so the worker repairs it in the context that wrote the plan. The status asks for no review of a
  plan that fails it: a repair after the review changes the digest of the plan, and asks for the review again.
- Akasha does not go on to the next step without the part: `akasha preview` shows no preview without the part
  Preview, no code changes without the part Plan (the gate of the build), and the status asks for the part Build
  before the review of the result. Akasha examines a part once, at the end of its step: the build moves the lines
  that the part Plan names, and that stops nothing.
- The next step starts from `akasha status <task> --brief` and the notes. It opens the lines that the notes name
  and the files that it changes, and does not explore the code again. Inside one step the same agent goes on: for
  a repair after a review, or with an answer of the person.
- The reviewer never reads the notes. They hold what the worker believes, and a mistake of the worker must not reach
  the review through them: the reviewer reads the code itself.
- A quick task has no steps and keeps no notes. A task that an Akasha before 2.0.1 started keeps none either, and
  nothing stops it. The notes are no evidence: the server does not read them.

## The progress of a task

`akasha status <task> --brief` shows the stage, the part done, the time left and where the task works.
The main session reports meaningful changes and gives the four lines on request. The pull request shows
the same information at the top, and the board has one line for each task.

An approval question needs no progress bar or percentage. The Claude Code Stop hook lets the turn end.
While a question is pending, worker reports, background events and progress updates carry no request to
approve it again. Once the person agrees, the session continues through checks and landing.

| Line | What it tells | How Akasha knows it |
|:--|:--|:--|
| The stage | Its number and name: `stage 5/8 build`. "The person's turn" when the task waits for an answer of the person, "repair N" while a repair runs | The state of the task, and the phase of the record of the usage for a repair |
| The part done | A percent and a bar, with a mark for each stage | Each stage has a fixed part. The build grows with each step of the plan that is done (it touches the files of the step, and its tests are there), and the last 5 when the checks pass. A repair moves nothing; a preview that changed after its approval moves the task back |
| The time left | About how many minutes the stages still to do take | The defaults of Akasha, or the medians of the merged tasks of the same kind on this computer once it has five of them. The wait for the person counts no minutes |
| Where it works | The areas of the files of the plan, and the step of the plan that the build does now | The steps of `plan.md` and the areas of the team (`akasha map`). Changed files of code that no step names are counted apart |

The parts of each kind of task:

| Kind | Stages and their parts |
|:--|:--|
| With a screen | preview 15 · approval 5 · plan 10 · review 10 · build 40 · result 10 · merge 5 · deploy 5 |
| Without a screen | plan 25 · review 15 · approval 5 · build 40 · result 5 · merge 5 · deploy 5 |
| Quick | build 50 · review 20 · approval 10 · merge 10 · deploy 10 |
| Agent | plan 15 · review 10 · build 40 · result 15 · approval 10 · merge 5 · deploy 5 |

The pull request and the board of another person cannot read this work copy: each write of the pull request puts
a snapshot of the progress into the stats of the task, and they show that one.

## The usage of a task

Akasha records how many tokens each phase of a task used, and who used them: the main session, the worker, the
reviewer, or another agent. It stops nothing: the record tells where a task is expensive, so that the team changes a
step after it measured it.

- Each call counts in one phase only, so the phases add up to the task. A phase that ends in `-fix` is a repair,
  and each time that it starts has its own number and its own price:

  | Phase | From | Until |
  |:--|:--|:--|
  | `preview` | The start | The person sees the preview for the first time |
  | `preview-fix` | The person sees a new version of the preview (a task without a screen: of the plan) | The next version, or the approval |
  | `plan` | The approval of the preview (a task without a screen: its start) | The verdict of the review of the plan |
  | `review` | The rounds of the reviewer of the plan | Its verdict |
  | `plan-fix` | A CHANGES of the review of the plan | The next verdict of that review |
  | `build` | The plan passed review (for a task without a screen, the person approved its scope) | The first failed check, or the review of the result |
  | `check-fix` | A failed check in the build | The checks pass |
  | `result` | The rounds of the reviewer of the result | Its verdict |
  | `result-fix` | A CHANGES of the review of the result | The next verdict of that review. A failed check in it stays in it |
  | `land` | Akasha recorded the start of the landing | The merge, a new local full check, or a return to the build |
  | `land-fix` | The landing went back, or the changed work was checked again during the landing | The next landing |

- Claude Code writes each call of a model with its tokens into a transcript file: one for a session, and one for
  each subagent. Akasha adds what tells the tasks and the phases apart, in `.docs/state/usage.jsonl` on each
  computer. A command writes an event after it moved a task: the start, a preview that the person sees (with its
  digest: the same version again starts no repair), the approval, a verdict of a review, the checks of the build
  (each run of all checks; one check alone writes none), the start of the landing, a landing that went back, the
  merge, a cancel, a handoff, and a session that takes the task. The hook at the stop of a subagent writes the
  tokens of that agent so far, and the step of its round.
- An agent that is asked again keeps its transcript, so each stop ends one round, and the calls after its last stop
  are one more round. The step of a round of a worker comes from what it ran in that round, because one worker can
  get the preview, the plan, and the build. A stop that the agent engine gives twice counts once, also its review.
- The events of the task tell the phase at each moment, each call by its own time. A reviewer always counts in
  its review (`review` or `result`), also while a repair runs. A worker counts in the phase of the task when that
  phase is a part of the step that the worker ran (a build round in a `result-fix` is that repair); else it counts
  in its own step, for example a repair of the preview after the approval. The main session and another agent
  count in the phase of the task.
- A quick task stays in the build after its change passes review and until its preview is shown. Passing a
  review does not start the landing.
- In a shared Claude session a direct Akasha shell command naming one active task counts for that task. Other
  main calls use the last recorded task event or agent round. The total shows how many main calls used that
  estimate and how many unread sources were excluded. An unread agent with no recorded owner is matched to the
  task active at its stop. The table reports agents that stopped outside a task separately.
- One answer can be in several files: a session that continues another one copies its answers, and an agent that
  starts with the talk of its session holds them too. It counts once, for the main session first.
- `akasha usage <task>` shows the table: each phase, who, and model with its rounds, its calls, its tokens, and
  an estimate in dollars at the list prices of the API, then the price of each time of each repair. The record
  itself holds tokens and the name of the model, never money. The prices are in one table of Akasha with their day,
  a cache read costs another part of the input for each model, and a model that the table does not have is shown
  with its tokens and without a price. A plan with a fixed price does not pay these dollars: they tell the size of
  each part.
- The landing writes the sums into the stats of the task when it starts, and again when it sees the merge; a
  handoff writes them too, with the phase of the task and the number of each repair so far, so that the next
  computer counts in the same phase and goes on with the next numbers. The pull request carries the sums, one part
  for each session, so that a second computer adds its own and removes nothing. The write after the merge changes
  only the usage in the block of the pull request: its title and its text stay as a person left them. `akasha retro` reads the sums from the merged pull requests. A merge that only a later session start sees leaves the sums of the
  start of the landing, and the retro tells how many tasks are so. A handoff whose pull request does not take the
  update stops, and the task stays on the computer: the next computer cannot read the record of this one.
- Claude Code removes old transcripts (after 30 days by default). Each count keeps what each source gave: the main
  session, and each agent. A source whose transcript is gone keeps what an earlier count read, and the table says
  so. Without an earlier count, the sums of the stop lines of an agent stand in, as an estimate that the table
  names: they cannot tell a copy of an answer, nor the time of each call. What Akasha cannot read at all is "not
  read" in the table, never 0.
- Codex counts too. It keeps a file for each thread of a session (`$CODEX_HOME/sessions/…/rollout-….jsonl`, by
  default in `~/.codex`) with the tokens of each answer and the model of its turn. Akasha reads the file of the
  session, and the file of each subagent whose session is that one. Each turn of a subagent is one round. A
  subagent whose own answer holds the mark of a review of Akasha is the reviewer; else it is another agent, and the
  phase of the task tells where it counts. A model that the table of prices does not have, as a model of OpenAI, is
  shown with its tokens and without a price.
