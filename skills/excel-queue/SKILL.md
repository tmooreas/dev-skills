---
name: excel-queue
description: Take a turn in the machine-wide Excel queue before starting or driving Excel through COM on the shared Windows desktop, so sessions never run their automation Excels at once; served in arrival order. Use for "excel queue", "who is using Excel", "is Excel free", "run something in Excel", or before any Excel-COM job.
---

# Excel queue

Before starting, bring the skills up to date by running:

    "$(git -C <this dir> rev-parse --show-toplevel)/bin/skills-sync"

It only fast-forwards, is safe beside other running sessions, and prints one line.
If it updated, re-read this file; if it did not, say so in your first line and
continue with the version you have.

Several sessions (different WSL users, and native Windows runs) drive Excel through
COM on one Windows desktop. Their automation Excels collided: one run waited 13 hours,
another hung in `Workbooks.Open` until Excel was ended by hand. So every Excel job takes
a turn in one queue first: one holder at a time, the rest wait in arrival order.

## When to use it

Any session that starts or drives Excel through COM on this desktop, whatever the
tool: PowerShell, pywin32, a native Windows Python, a script that recalculates or
exports a workbook. PowerPoint and openpyxl (no Excel process) do not need a turn.

## Wrap the job

    python3 /mnt/c/CodeProjects/dev-skills/skills/excel-queue/scripts/excel_queue.py run --purpose "<what this job is for>" -- <command and its arguments>

It waits for the turn, printing one line when it starts waiting (who holds Excel,
since when, for what, your place in line), runs the command, gives the turn back when
the command ends, even on failure, and exits with the command's exit code (128 + N
when signal N ended it, 127 when it could not start).
`--timeout SECONDS` gives up instead of waiting indefinitely: exit 75, and the command
is never started. `--timeout 0` is one immediate try.
A native Windows Python runs the same file as
`C:\CodeProjects\dev-skills\skills\excel-queue\scripts\excel_queue.py`. Python code can
hold a turn in-process: with `scripts/` on `sys.path`, `from excel_queue import excel_turn`,
then `with excel_turn("purpose"):` around starting, using and quitting Excel
(`QueueTimeout` when a `timeout` passes first).

There is no wait-then-run: waiting without holding a turn leaves the next command
unprotected. Wrap the command itself with `run`.

Needs Python 3.7 or later, stdlib only. The queue folder is `C:\ProgramData\excel-queue`
(`/mnt/c/ProgramData/excel-queue` from WSL); `EXCEL_QUEUE_DIR` overrides it, which is
how the tests use a temporary one.

## Who is using Excel

    python3 /mnt/c/CodeProjects/dev-skills/skills/excel-queue/scripts/excel_queue.py status

prints the holder (who, host, pid, since when, last heartbeat, how many minutes it has
held, its purpose), whether it was abandoned, and each session waiting, in order. When
the holder is stale it also says which automation Excels are running (recovery ends
them first), or that the Excel check failed, which blocks recovery.

## Rules

- One turn for a whole Excel job, from starting Excel to quitting it, not one per call.
  The command must not return before its Excel has quit (no detached `Start-Process`).
- A launcher that starts a detached Excel job and returns at once (esr's `esr-dev native
  run`, a `Start-Process`) must hold the turn until the job has finished: wrap the launch
  and the wait for its result together, e.g.
  `excel_queue.py run --purpose "esr native <what>" -- bash -c 'id=$(esr-dev native run ... | <run id>) && esr-dev native wait "$id"'`.
  The turn is held from WSL while the job runs on Windows. If the launching session
  dies, its turn goes stale, and once that is confirmed the queue ends the job's
  automation Excel and breaks the lock (owner 2026-11-17; esr itself does not take
  turns, owner 2026-11-12).
- Never start Excel outside a turn.
- Never edit or delete anything in the queue folder. The script keeps it: any waiter
  removes a ticket whose heartbeat is confirmed stopped, only the first in line breaks a
  stale lock, and a broken lock is kept as `stale-<utc>-<id>/` with a line in `queue.log`.
- To clear a lock by hand, use only `release --stale-only`: it breaks a lock only when
  its holder has been silent for 10 minutes, ending any automation Excel still running
  first. When one cannot be ended, it says why and breaks nothing: end that Excel in
  Task Manager, then release again.
- Run the script from the dev-skills checkout; edit it only here, in this repository,
  with its tests. There is no installed copy.
- An orchestrating session runs a multi-step Excel loop (build, check, capture, verify,
  render) inside one subagent, not inline. The subagent takes the turns and reads the
  logs, then returns results only: exit codes, pass counts, the figures asked for. The
  main thread keeps decisions. Inline, one esr template build compacted the main thread 4
  times in 72 minutes, with edit errors after each; as subagents, the same loops cost $1-4
  each (owner 2026-11-30).

## When something is stuck

- A holder that is alive but hung (Excel frozen, heartbeat still going) keeps the turn
  until it is ended by hand. `status` shows how long it has held.
- Recovery ends only automation Excels (started through COM), never the owner's own Excel
  windows. If it cannot check or end one, it breaks nothing and says why.
- An `abandoned` lock means its job was stopped while an automation Excel might still be
  running. It goes stale, and recovery then ends that Excel and frees the turn.

[internals.md](internals.md) has the guarantees, the queue folder's files, how recovery
works, the known limits and the tests. Read it before editing the script, or when the queue
does something this page does not explain.
