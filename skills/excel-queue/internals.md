# Excel queue internals

How `scripts/excel_queue.py` works. Using the queue needs only [SKILL.md](SKILL.md).

## Guarantees

- One holder at a time: the lock is a directory `os.mkdir` creates for exactly one caller.
- `run` gives the turn back only after its whole job is gone. The command runs in its own
  process group (a new session on POSIX, `CREATE_NEW_PROCESS_GROUP` on Windows). On
  SIGTERM, SIGINT or SIGHUP the wrapper forwards termination to the group (SIGTERM, or
  CTRL_BREAK_EVENT on Windows), waits up to 30 s, then kills it (SIGKILL, or terminate on
  Windows, which ends only the direct child), reaps it, and only then releases, exiting
  128 + the signal. The heartbeat runs throughout.
- A WSL job can start a Windows process that outlives its group. So after a
  signal-driven shutdown `run` checks for a running automation Excel; if one is alive,
  or the check fails, it leaves the lock in place with `"abandoned": "<reason>"` in
  `holder.json`, stops its heartbeat and exits. The lock goes stale, and recovery ends
  that Excel before it breaks the lock.
- A stale lock is broken only after every running automation Excel (an `EXCEL.EXE`
  whose command line has `/automation`, i.e. COM-started; the owner's own Excel windows
  are never touched) is ended: once the holder is confirmed stale, the breaker ends each
  with `taskkill /PID <pid> /F`, logs the pids and the stale holder they were left under,
  and checks again. When the check cannot run, a `taskkill` fails or an Excel survives,
  recovery fails closed: nothing is broken, and the refusal is printed and logged once
  per holder per session. An Excel is never ended for a live holder: the holder's record
  is compared again just before the `taskkill`.
- Two breakers cannot displace a fresh holder: every break and every stale-ticket
  removal runs inside the recovery mutex and re-checks the confirmed record there, and a
  lock break compares the record again after the Excel check, just before the rename.
  No breaker's clock is trusted: a mutex is judged dead only by observation.
- A timed-out wait never starts the command, even when the turn frees up just after the
  deadline.

## How it works

The queue folder holds:

    lock/holder.json          the holder: who, host, pid, purpose, arrived, started, heartbeat,
                              ticket, and abandoned when set. The lock is the directory.
    tickets/<utc>-<id>.json   one per session in line, and the holder's until it releases,
                              each with its own heartbeat.
    recovery/breaker.json     present only during a recovery step: who is breaking, since when.
    stale-<utc>-<id>/         a broken stale lock, its holder.json kept for inspection.
    recovery-dead-<utc>-<id>/ a recovery step whose breaker died mid-step.
    queue.log                 one line per broken lock, ended automation Excels, removed
                              ticket, refused break, abandoned lock and broken recovery step.

Each session first writes a ticket and may take the lock only when its ticket is the
oldest live one. A daemon thread refreshes the session's heartbeats every 30 s, waiting
or holding, so a long job never reads stale. A heartbeat silent for 10 minutes is stale,
but a waiter acts on it only after seeing the same record unchanged on 90 polls in a row
(about 90 s): a live writer on a clock that runs behind keeps changing its heartbeat and
is never removed. A lock without a readable `holder.json` (being written or released) is
judged by when the directory last changed. `held` minutes run from the holder's own start
to its own last heartbeat, one clock, so no skew.

Recovery (breaking a lock, removing a stale ticket) is serialized by the recovery mutex:
`os.mkdir(recovery/)` with the breaker's record in it. Inside it the breaker re-reads the
record it confirmed, compares, checks for running automation Excels (breaking a lock
only); if any, it compares again, ends them and checks that none remain; then it
compares again, acts, and removes the mutex. A breaker that finds the mutex taken
looks again on its next poll. A mutex is broken (and logged) only after the observer has
seen the same breaker record unchanged on 90 of its own polls in a row, the rule that
confirms a stale heartbeat; the record's own time is shown, never trusted, so a breaker
whose clock runs behind keeps its step. Taking the lock stays a plain `mkdir`, so the lock
path disappears only through its holder's release or a rename inside the mutex.

The Excel check is one PowerShell query, `Get-CimInstance Win32_Process -Filter
"Name='EXCEL.EXE'" | Select ProcessId,CommandLine | ConvertTo-Json`, run as
`powershell.exe -NoProfile -NonInteractive` and read as JSON. An Excel is ended with
`taskkill /PID <pid> /F` (`taskkill.exe` from WSL); each call has a 20 s timeout. They run
on Windows and WSL only; anywhere else the check fails, so recovery there refuses. A
waiter refused rechecks every 30 s.

The deadline is monotonic. The first try is always made; after any wait, the deadline is
checked before the lock is taken and again before the command starts.

Writes are whole-file swaps (a temporary file in the queue folder, then `os.replace`), so
a reader never sees half a record; Windows refuses to replace or delete a file another
process has open, so those steps retry briefly. A `mkdir` failure other than "exists"
raises with the queue folder's path, so a misconfigured mount fails loudly instead of
waiting forever. Waiting prints one line, then is quiet. A nested `excel_turn` in the same
thread joins the turn it is in; other threads count as other sessions.

## Known limits

- A hung but live holder (Excel hangs while the holder's heartbeat thread keeps going)
  holds the turn until it is ended by hand. `status` shows how long it has held.
- Arrival order is each writer's own clock: a session whose clock is X behind goes
  ahead of anyone who arrived up to X earlier. All WSL distros share one VM clock;
  native Windows runs use the Windows clock.
- SIGKILL of the wrapper cannot be handled: its job may keep running. The heartbeat then
  stops, and once the lock is confirmed stale recovery ends its automation Excel.
- Ending is by pid: an automation Excel that exits on its own between the check and the
  `taskkill` makes that `taskkill` fail, and recovery refuses until its next try.
- The release of a holder already confirmed stale (silent over 10 minutes) is not inside
  the mutex. A lock released and taken again during a breaker's step is left alone
  unless that happens between the breaker's last compare and its rename.
- On Windows, the kill after the grace period ends only the direct child; the Excel
  check, and recovery ending what it finds, cover anything left.
- A breaker paused mid-step for 90 of an observer's polls loses its mutex; it then
  breaks nothing unless the pause falls between its last compare and its rename.

## Verify

    python3 skills/excel-queue/tests/test_excel_queue.py

Stdlib unittest: sessions are threads on a temporary queue folder (`EXCEL_QUEUE_DIR`),
polling every few milliseconds. A crashed or skewed session is played by the file it
leaves. `run` is exercised as another session runs it, with child Pythons as the job
(including a grandchild that ignores SIGINT, for the shutdown tests); the Excel check and
`taskkill` are mocked. No Excel, PowerShell, `taskkill` or other Windows process is started.
