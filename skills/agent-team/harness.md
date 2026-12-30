# Harness notes

These docs name actions. This file says how the harness you run in does each
one; read Permissions and your harness's section at Step 0. Tool names change
between versions: when one here is missing, use the tool you have that does the
same thing, and when you have none, do what "Without" says.

| Action | Means | Without |
|---|---|---|
| **Dispatch** | start a background agent that sees its prompt and nothing of your conversation | stop: `run` needs it |
| **Stop** an agent | end one whose final report has arrived but that still counts as running | leave it |
| **Background command** | run a command across passes and learn its exit status | run it in the foreground |
| **Wait** | hold until the first agent or gate of yours ends, at most `<check_minutes>` minutes, then run the next full pass | wait in the foreground |
| **The check** | after a quiet pass, run the next full pass in `<check_minutes>` minutes | end with a report that says so (below) |

**Without a check**, the run is not watching once it ends, and saying nothing
would leave the owner believing it is. End the interim report with `This run
has stopped. Nothing checks GitHub until you run: <the command>`, the original
argument verbatim.

A dispatch refused because every agent slot is taken is not a failure: leave
the item as it is, and a later pass dispatches it. Before you claim an issue,
make sure a slot is free for its developer; a claim nobody works on only blocks
other sessions.

**An agent that needs one of its own** (a planner's plan review) is no
orchestrator: it runs no pass and sets no timer or check. It dispatches as its
harness's section says and waits inside its turn until that agent ends: in
Claude Code, the Agent tool with `run_in_background: false`; in Codex and dsh,
`wait_agent`. Where it cannot dispatch, because no slot is free or its harness
lets only the orchestrator do it, it ends with `Dispatch for me:` and what that
agent is to be handed: the doc, the input and the draft's path. The
orchestrator dispatches exactly that, adding none of the first agent's
reasoning, and sends the result back to the first agent as a follow-up message
(`SendMessage`, Codex's `followup_task`, dsh's `send_message`), which resumes
it. Refused for want of a slot, either is tried again in the next pass.

Every harness spells this skill's command its own way. Where these docs print
`/agent-team <mode>` for the owner to run, print the owner's harness's
spelling. In a line a script or another session reads, such as ``Found by:
`/agent-team run <argument>` ``, keep it as written.

## Permissions

`run` and `auto` push, commit in the repository's `.git`, and create worktrees
outside it, and a harness's sandbox can refuse each. Before the first pass, run
these, with `<worktree_root>` filled in:

```bash
gh api user --jq .login
d=$(git rev-parse --path-format=absolute --git-common-dir) && t=$(mktemp "$d/agent-team.XXXXXX") && rm "$t"
mkdir -p "<worktree_root>" && t=$(mktemp -d "<worktree_root>/.agent-team.XXXXXX") && rmdir "$t"
```

Run them the way you run this skill's scripts; a wrapper takes each whole line,
as in `bash -c '<line>'`. A wrapper such as `docker exec` leaves your harness's
sandbox, so its answer says nothing about your own edit tools. When you edit
outside the wrapper, run the third line in your own shell too, on the path that
shell sees, before the wrapped one, so the directory is yours and not the
container's.

When one runs and fails, stop before claiming anything. Tell the owner which
failed, its error, and the setting your section names, or `gh auth login` when
the login is what is missing. A line your harness declines to run is not a
failure: name it in the first report and go on, since the real commands may be
allowed. A harness that declines every command is one: stop there. Never change
the harness's configuration yourself, and never suggest turning its sandbox
off: these grants are all `agent-team` adds to what a developer in that harness
needs.

## Claude Code

- **Command**: `/agent-team <mode>`. A prompt typed by the owner or fired by
  the check has already loaded `SKILL.md`. Never call the Skill tool for
  agent-team: the skill is user-invoked, so the tool refuses, and its refusal
  ("ask the user to run it") would stop a run the owner already started.
- **Dispatch**: the Agent tool, in the background, never a fork.
- **Every pass ends** by stopping the timer that was running when it began, if
  it still runs (`TaskStop`), before Wait starts a new one, and a quiet pass
  does too: a timer left behind can hold a headless check, and
  after a final report its exit would wake a run that has ended.
- **Stop**: `TaskStop`. A background task an agent armed and never stopped
  keeps it live, and a live agent can hold a headless check, as seen on the
  SDK.
- **Background command**: Bash with `run_in_background`. Its `timeout` limits
  the background run too, 30 minutes unless you set it.
- **Wait**: end the turn with a timer running, a `sleep` of `<check_minutes>`
  minutes as a background command with a `timeout` five minutes above it.
  An agent's end, a gate's exit or the
  timer's exit starts the next pass. The timer is there because a headless
  session's check may not fire while its agents run (below). Whichever of
  check and timer woke the pass, the fresh timer restarts the wait and can
  hold a headless check.
- **The check**: a recurring `CronCreate` every `<check_minutes>` minutes, the
  first at minute 7 modulo `<check_minutes>` -- `7,37 * * * *` at the default
  30, `7,22,37,52 * * * *` at 15, `2,7,12,...,57 * * * *` at 5 -- whose prompt is
  `/agent-team run <argument>`, the original argument verbatim. Claude Code
  expands the fired prompt into `SKILL.md`. If a fire arrives as bare text
  instead, read `<skill-dir>/SKILL.md` and run the pass.

  At the start of every pass, replace it: `CronList` and note the IDs whose
  prompt matches, `CronCreate` the new one, then `CronDelete` the noted IDs.
  Create before delete, so a check always exists. Replacing it every pass
  keeps a recurring job from reaching its 7-day expiry, whose final fire
  would otherwise see itself pending and recreate nothing. A final report
  deletes it: `CronList`, then `CronDelete` each ID whose prompt matches.

  A check lives only in the session that scheduled it; closing the session
  ends the wait. When it fires depends on the session kind. A headless
  session can count a live background task, agent or Bash, the timer
  included, as busy and not fire its check while one runs: seen on the SDK,
  while `claude -p` with `stream-json` has fired a check past a live Bash
  task. An interactive session fires it between turns, so a busy turn delays
  it.
- **Permissions**: with its sandbox on, `sandbox.filesystem.allowWrite` for
  `<worktree_root>` and `sandbox.network.allowedDomains` for GitHub, in
  `settings.json`. An unattended session also needs `permissions.allow` rules
  for the commands it runs.

## Codex

A `run` is one long turn: it sleeps between passes instead of ending. Closing
the session, or interrupting the turn, ends the wait.

- **Command**: `$agent-team:agent-team <mode>`.
- **Dispatch**: `spawn_agent` with `fork_turns` set to `none`. The default,
  `all`, hands the agent your whole conversation, and a reviewer that has read
  the developer's reasoning is no longer a second opinion. `task_name` takes
  lowercase letters, digits and underscores: `review_pr_12`.
- **Slots**: your instructions say how many agents can be active at once, you
  included; the default of 4 leaves 3 for the run. Say so in the first report
  when `2 x <max_tasks>` is above that. The owner raises it in
  `~/.codex/config.toml`: `max_threads` under `[agents]`.
- **Stop**: `interrupt_agent`.
- **Background command**: `exec_command` returns a `session_id` while the
  command runs. `write_stdin` with no characters polls it, waiting up to 5
  minutes, and returns the exit code once it ends. Nothing announces that end,
  and only your conversation knows the `session_id`, so for a gate write it to
  the gate's scratch directory, and have the command write its exit status
  there too. Other sessions keep theirs beside it, so also write there a random
  token you choose in the first pass, and repeat the token in every report:
  after a compaction, take back only an `agent-team-gate-*` directory that
  holds your token.
- **Wait**: `clock.sleep` for `<check_minutes>` minutes. It ends early when an
  agent finishes or the owner writes, but not when a background command ends.
  So while a gate is under way, poll the gate instead, one poll after another,
  and take each agent that finished between two polls.
- **The check**: give the interim report as a message, without ending the turn,
  then `clock.sleep` for `<check_minutes>` minutes and run the next pass. The
  final report ends the turn.
- **Permissions**: under `workspace-write`, `.git` is read-only and the network
  is off. In `~/.codex/config.toml`:

  ```toml
  [sandbox_workspace_write]
  network_access = true
  writable_roots = ["<git common dir>", "<worktree_root>"]
  ```

  `git rev-parse --path-format=absolute --git-common-dir` prints the first:
  naming the repository alone does not open its `.git`. `<worktree_root>` has
  to exist when the session starts. `.agents` is read-only as well, so when you
  draft a first overlay there, ask the owner to approve that one write, or to
  add `<repository>/.agents` to the list.

## dsh

- **Command**: `/agent-team <mode>`.
- **Dispatch**: `subagent`, never `subagent_fork`, which hands the agent your
  conversation. `list_agents` reports the slots: `running` of `limit`, 8 unless
  the owner changed it (Plugins, Subagent). By default only the orchestrator
  can dispatch: an agent you started ends with `Dispatch for me:` instead.
- **Stop**: none by default, and none needed: an agent that finished gives its
  slot back.
- **Background command**: `bash` with `run_in_background`. `job_output` reads
  it, and its end sends you a notice.
- **Scratch**: the sandbox gives each command an empty `/tmp` of its own, so a
  file or worktree made there is gone at the next command. Keep scratch in the
  project's git-ignored scratch directory or under `<worktree_root>`, and tell
  each agent you dispatch.
- **Wait**: `wait_agent` with `timeout_ms` of `<check_minutes>` minutes, at most
  3600000. An agent's end, a command's end or a message from the owner ends it.
- **The check**, with `schedule_create` (the web app): one task. A quiet pass
  then ends the turn and does not call `wait_agent`: a scheduled message is
  held back while a turn runs, a waiting one included.
  - `target`: `this_session`
  - `title`: `agent-team run <repo> <argument>`, cut to 120 characters
  - `rrule`: these two lines as they are, only `<check_minutes>` filled in. The
    start lies in the past on purpose: a start time worked out by hand has
    come out an hour late, and nothing fires before it.

    ```
    DTSTART:20260101T000700Z
    RRULE:FREQ=MINUTELY;INTERVAL=<check_minutes>
    ```
  - `prompt`: ``Read <skill-dir>/SKILL.md and run a pass of `/agent-team run
    <argument>`.``, with the real path and the original argument verbatim. dsh
    delivers a scheduled prompt as plain text, so a bare `/agent-team` would
    not load the skill.

  The result's `scheduledAt` must lie within `<check_minutes>` minutes from
  now; when it does not, delete the task and create it again.

  Create it once, not every pass: it does not expire. At the start of a pass,
  find it with `schedule_list` by its prompt, and check with `schedule_view`
  that its target is this session, because the list holds other sessions' tasks too and two
  repositories' runs can share a prompt. Touch no other task. A final report
  deletes it with `schedule_edit`. It outlives the session, unlike a check in
  Claude Code. Say in the first report that closing the session, or stopping
  dsh, only pauses the run: the task fires again once dsh is back, beside any
  new run on the same issues. Deleting the task is what ends it.
- **The check**, without `schedule_create` (headless, one task per process):
  there is none, so a quiet pass with open issues ends as "Without a check"
  says. Wait in the turn while agents or gates run, since the process exits
  when the turn ends.
- **Permissions**: the `workspace-write` mode, with `<worktree_root>` added, and
  the git common dir too when the session runs in a linked worktree. In the web
  app, add them as folders of the workspace (Edit workspace); headless takes
  `--permission-mode workspace-write --add-dir <directory>`, once for each.
  Each must exist beforehand and be a real path, not a symlink: with a missing
  one, dsh refuses every shell command, these checks included.
