"""Tests for the Brief page, over transcripts in the shapes Claude Code and omp write, and through the served page."""
import json
import pathlib
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock
from urllib.error import HTTPError
from urllib.request import urlopen

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "owner-dash"))
import briefs  # noqa: E402
import owner_dash  # noqa: E402

NOW = time.strftime("%Y-%m-%dT%H:%M:", time.gmtime())


def claude(second, role, text, **more):
    return {"type": role, "timestamp": f"{NOW}{second:02}.000Z", "uuid": f"c{second}", "entrypoint": "cli", **more,
            "message": {"role": role, "content": [{"type": "text", "text": text}],
                        **({"stop_reason": more.pop("stop", "end_turn")} if role == "assistant" else {})}}


def owner(second, text):
    return claude(second, "user", text, origin={"kind": "human"})


def omp(second, role, text, **more):
    return {"type": "message", "id": f"o{second}", "timestamp": f"{NOW}{second:02}.000Z",
            "message": {"role": role, "content": [{"type": "text", "text": text}], **more}}


class List(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = pathlib.Path(tmp.name)
        self.briefs = briefs.Briefs(self.home)

    def write(self, name, *rows, omp_=False):
        path = self.home / (".omp/agent/sessions" if omp_ else ".claude/projects") / "place" / f"{name}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as out:
            out.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
        return path

    def listed(self):
        return [(q["n"], q["asked"], [a for _, a in q["answers"]]) for q in self.briefs.questions()]

    def test_each_question_has_the_answers_that_ended_a_turn(self):
        self.write("s", {"type": "ai-title", "aiTitle": "Merge gate"}, owner(1, "is it done?"),
                   claude(2, "assistant", "Looking.", stop="tool_use"), claude(3, "assistant", "Yes, merged."),
                   claude(4, "user", "<task-notification>tests ended", origin={"kind": "task-notification"}),
                   claude(5, "assistant", "Tests pass too."), owner(6, "ok"), claude(7, "assistant", "Live."))
        self.assertEqual(self.listed(), [(2, ["ok"], ["Live."]), (1, ["is it done?"], ["Yes, merged.", "Tests pass too."])])
        self.assertEqual(self.briefs.questions()[0]["title"], "Merge gate")

    def test_a_message_typed_mid_turn_belongs_to_that_turn_once(self):
        queued = {"type": "queue-operation", "operation": "enqueue", "timestamp": f"{NOW}02.000Z", "content": "and rename it"}
        self.write("s", owner(1, "build it"), queued, owner(3, "and rename it"), claude(4, "assistant", "Both done."))
        self.assertEqual(self.listed(), [(1, ["build it", "and rename it"], ["Both done."])])

    def test_the_tools_own_words_are_not_the_owners(self):
        wrapped = "The user sent a new message while you were working:\nalso #9\n\nThis is how Claude Code surfaces messages."
        self.write("s", owner(1, "do #7"), owner(2, "Tool loaded."), owner(3, wrapped), claude(4, "assistant", "#7 is done."))
        self.assertEqual(self.listed(), [(1, ["do #7", "also #9"], ["#7 is done."])])
        self.assertEqual([briefs.short(t, 99) for t in ("#7 is done.", "## **Done**", "- `a` b")], ["#7 is done.", "Done", "a b"])

    def test_words_from_other_agents_and_skills_are_not_the_owners(self):
        queued = {"type": "queue-operation", "operation": "enqueue", "timestamp": f"{NOW}02.000Z"}
        self.write("s", owner(1, "Tool loaded.\n\n\nTool loaded.\n\ncheck it"), claude(2, "assistant", "Checking."),
                   {**queued, "content": "Another Claude session sent a message:\n<agent-message>done</agent-message>"},
                   owner(3, "Base directory for this skill: /x"),
                   owner(4, '<system-reminder id="1">Another Claude session sent a message</system-reminder>'),
                   claude(5, "assistant", "It passed."), owner(6, "<pasted_content>log</pasted_content>"),
                   claude(7, "assistant", "Read it."))
        self.assertEqual(self.listed(), [(2, ["<pasted_content>log</pasted_content>"], ["Read it."]),
                                         (1, ["check it"], ["Checking.", "It passed."])])

    def test_only_what_was_added_is_read_and_a_half_written_line_waits(self):
        path = self.write("s", owner(1, "first"), claude(2, "assistant", "One."))
        self.assertEqual(len(self.listed()), 1)
        line = json.dumps(claude(4, "assistant", "Two."), separators=(",", ":"))
        self.write("s", owner(3, "second"))
        with path.open("a") as out:
            out.write(line[:40])
        self.assertEqual(len(self.listed()), 1)
        with path.open("a") as out:
            out.write(line[40:] + "\n")
        self.assertEqual(self.listed()[0], (2, ["second"], ["Two."]))

    def test_omp_sessions_and_the_copy_a_continued_one_carries(self):
        rows = [omp(1, "user", "which PR?", attribution="user"), omp(2, "assistant", "#7.", stopReason="stop"),
                omp(3, "user", "approved elsewhere", attribution="agent")]
        self.write("old", *rows, omp_=True)
        self.write("new", *rows, omp_=True)
        self.assertEqual(self.listed(), [(1, ["which PR?"], ["#7."])])

    def test_sessions_a_program_started_are_left_out(self):
        self.write("s", {**owner(1, "judge this"), "entrypoint": "sdk-cli"},
                   {**claude(2, "assistant", "pass"), "entrypoint": "sdk-cli"})
        self.assertEqual(self.listed(), [])

    def test_a_session_belongs_to_the_folder_it_started_in_else_the_one_it_worked_in_most(self):
        def project(folder, *cwds, names=("skills", "returns")):
            s = briefs.Session(pathlib.Path(folder) / "s.jsonl")
            for cwd in cwds:
                s.take({"type": "user", "cwd": cwd})
            return s.project(names)
        self.assertEqual(project("-code-returns", "/x/skills"), "returns")
        self.assertEqual(project("-home", "/home", "/home", "/x/returns", "/x/skills-work", "/x/skills-work"), "skills")
        self.assertIsNone(project("-home", "/home"))
        self.assertEqual(project("-lanes", "/lanes", names=("agent",)), "agent")

    def test_the_page_shows_each_answer_in_full_and_escaped(self):
        self.write("s", owner(1, "why <b>?"), claude(2, "assistant", "**Because** of `x`.\n\nLonger part."))
        with mock.patch.object(owner_dash, "ROOT", self.home), mock.patch.object(owner_dash, "BRIEFS", self.briefs):
            server = ThreadingHTTPServer(("127.0.0.1", 0), owner_dash.Handler)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            get = lambda path: urlopen(f"http://127.0.0.1:{server.server_port}{path}").read().decode()
            for name in ("place", "other"):
                (self.home / name).mkdir()
                (self.home / name / "approvals.jsonl").touch()
                (self.home / name / "repo.txt").write_text("a/b")
            self.assertNotIn("Because", get("/other/brief"))
            shown = get("/place/brief")
            self.assertIn("<details class=ses open>", shown)
            self.assertIn('<a href="/place/walkthroughs/">Walkthroughs</a>', shown)
            self.assertIn('<a href="/place/brief">Brief</a>', shown)
            self.assertIn("<strong class=asked>why &lt;b&gt;?</strong>", shown)
            self.assertIn("<details class=qa open>", shown)
            self.assertIn("<span class=first>Because of x.</span>", shown)
            self.assertIn("<p>Longer part.</p>", shown)
            with self.assertRaises(HTTPError) as gone:
                get("/place/brief/s/1")
            gone.exception.close()


if __name__ == "__main__":
    unittest.main()
