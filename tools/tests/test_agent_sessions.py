"""Tests for bin/agent-sessions: which sessions count as open, and which earlier boot's sessions are reopened."""
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import sys
import tempfile
import unittest

PATH = pathlib.Path(__file__).resolve().parents[2] / "bin" / "agent-sessions"
loader = importlib.machinery.SourceFileLoader("agent_sessions", str(PATH))
agent_sessions = importlib.util.module_from_spec(importlib.util.spec_from_loader("agent_sessions", loader))
sys.modules["agent_sessions"] = agent_sessions  # dataclasses look the module up by name
loader.exec_module(agent_sessions)

Claude, Omp = agent_sessions.Claude, agent_sessions.Omp


class Machine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = pathlib.Path(self.tmp.name)
        self.home, self.proc, self.state = root / "home", root / "proc", root / "state"
        (self.home / ".claude" / "sessions").mkdir(parents=True)
        self.sessions = self.home / ".omp" / "agent" / "sessions"
        self.proc.mkdir()
        self.state.mkdir()

    def process(self, pid, argv, started="100", tty="34816", cwd="/work", held=()):
        entry = self.proc / str(pid)
        (entry / "fd").mkdir(parents=True)
        fields = ["S", "1", "1", "1", tty] + ["0"] * 14 + [started]
        (entry / "stat").write_text(f"{pid} (some (name)) {' '.join(fields)}\n")
        (entry / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")
        os.symlink(cwd, entry / "cwd")
        for n, target in enumerate(held):
            os.symlink(str(target), entry / "fd" / str(n))

    def claude_record(self, pid, session_id, started="100", kind="interactive", cwd="/work"):
        (self.home / ".claude" / "sessions" / f"{pid}.json").write_text(json.dumps(
            {"pid": pid, "sessionId": session_id, "cwd": cwd, "procStart": started, "kind": kind}))

    def open_now(self):
        return agent_sessions.open_sessions(self.home, self.proc)


class OpenSessions(Machine):
    def test_a_live_interactive_claude_session_is_open(self):
        self.process(7, ["claude", "--resume"])
        self.claude_record(7, "abc", cwd="/repo")
        self.assertEqual(self.open_now(), [Claude("abc", "/repo")])

    def test_a_record_left_by_a_dead_or_reused_pid_is_not(self):
        self.claude_record(7, "dead")
        self.process(8, ["vim"], started="999")
        self.claude_record(8, "reused", started="100")
        self.assertEqual(self.open_now(), [])

    def test_a_headless_claude_run_is_not(self):
        self.process(7, ["claude", "-p", "do it"])
        self.claude_record(7, "abc", kind="print")
        self.assertEqual(self.open_now(), [])

    def test_an_omp_process_on_a_terminal_is_open_with_the_file_it_holds(self):
        file = self.sessions / "-repo" / "2026_one.jsonl"
        self.process(9, ["omp", "--resume"], cwd="/repo", held=[file, self.sessions / "-repo" / "2026_one" / "Sub.jsonl",
                                                                 self.home / ".omp" / "agent" / "agent.db"])
        self.assertEqual(self.open_now(), [Omp(str(file), "/repo")])

    def test_a_headless_omp_run_or_one_off_a_terminal_is_not(self):
        file = self.sessions / "-repo" / "2026_one.jsonl"
        self.process(9, ["omp", "--resume", str(file), "-p", "go"], held=[file])
        self.process(10, ["omp"], tty="0", held=[file])
        self.assertEqual(self.open_now(), [])

    def test_an_omp_process_holding_two_session_files_is_not_guessed(self):
        self.process(9, ["omp"], held=[self.sessions / "-a" / "one.jsonl", self.sessions / "-a" / "two.jsonl"])
        self.assertEqual(self.open_now(), [])


class Boots(Machine):
    def boot(self, boot, at, sessions):
        agent_sessions.write(self.state / f"boot-{boot}.json", at, sessions)

    def test_a_file_reads_back_as_it_was_written(self):
        sessions = [Claude("abc", "/repo"), Omp("/s/-repo/one.jsonl", "/repo")]
        self.boot("b1", "2026-01-01T00:00:00+00:00", sessions)
        self.assertEqual(agent_sessions.read(self.state / "boot-b1.json"), ("2026-01-01T00:00:00+00:00", sessions))

    def test_an_unknown_runtime_is_refused(self):
        with self.assertRaises(ValueError):
            agent_sessions.parse({"runtime": "other", "cwd": "/repo"})

    def test_earlier_boots_leave_out_this_one_and_end_with_the_newest(self):
        self.boot("old", "2026-01-01T00:00:00+00:00", [])
        self.boot("last", "2026-01-03T00:00:00+00:00", [])
        self.boot("now", "2026-01-04T00:00:00+00:00", [])
        self.assertEqual([p.name for p in agent_sessions.earlier(self.state, "now")],
                         ["boot-old.json", "boot-last.json"])

    def test_each_window_runs_open_with_the_session_key(self):
        sessions = [Claude("abc", "/repo"), Omp("/s/-repo/2026_one.jsonl", "/repo")]
        self.assertEqual(agent_sessions.windows(sessions, "Ubuntu", "/bin/as"), [
            "powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
            "Start-Process wsl.exe -ArgumentList '-d','Ubuntu','-e','/bin/as','open','abc'; "
            "Start-Process wsl.exe -ArgumentList '-d','Ubuntu','-e','/bin/as','open','2026_one'"])

    def test_a_key_that_is_not_one_plain_word_is_refused(self):
        with self.assertRaises(SystemExit):
            agent_sessions.windows([Claude("a'b", "/repo")], "Ubuntu", "/bin/as")

    def test_each_runtime_resumes_its_own_way(self):
        self.assertEqual(agent_sessions.command(Claude("abc", "/repo")), ["claude", "--resume", "abc"])
        self.assertEqual(agent_sessions.command(Omp("/s/one.jsonl", "/repo")), ["omp", "--restore", "/s/one.jsonl"])


if __name__ == "__main__":
    unittest.main()
