"""Tests for bin/inventory, run as a command in a made-up git repository."""
import json
import pathlib
import subprocess
import tempfile
import unittest

INVENTORY = pathlib.Path(__file__).resolve().parents[2] / "bin" / "inventory"

FILES = {
    "pkg/periods.py": '"""Periods."""\nMONTHS = 12\nA, B = 1, 2\n\n\ndef fiscal_year(d, start=1):\n'
                      '    """The fiscal year a date falls in."""\n    def inner():\n        pass\n    return d\n\n\n'
                      'class Calendar(dict):\n    def last(self):\n        """The latest full year, else the latest."""\n',
    "pkg/report.py": "MONTHS = 12\nlower = 1\n\n\ndef total(rows):\n    return sum(rows)\n",
    "tools/run": "#!/usr/bin/env python3\ndef fiscal_year(d):\n    return d\n",
    "tools/notes": "def not_python(): pass\n",
    "ignored/skip.py": "def hidden(): pass\n",
    ".gitignore": "ignored/\n",
}


class Inventory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        for name, text in FILES.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(text, encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run(["git", "add", "pkg/periods.py", ".gitignore"], cwd=self.root, check=True)

    def run_it(self, *args, cwd=None):
        return subprocess.run([str(INVENTORY), *args], cwd=cwd or self.root, capture_output=True, text=True)

    def test_the_whole_repository_lists_every_kind_with_its_place(self):
        done = self.run_it()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.splitlines(), [
            "pkg/periods.py",
            "  MONTHS = 12  pkg/periods.py:2",
            "  A = 1  pkg/periods.py:3",
            "  B = 2  pkg/periods.py:3",
            "  def fiscal_year(d, start=1) - The fiscal year a date falls in.  pkg/periods.py:6",
            "    def fiscal_year.inner()  pkg/periods.py:8",
            "  class Calendar(dict)  pkg/periods.py:13",
            "    def Calendar.last(self) - The latest full year, else the latest.  pkg/periods.py:14",
            "pkg/report.py",
            "  MONTHS = 12  pkg/report.py:1",
            "  def total(rows)  pkg/report.py:5",
            "tools/run",
            "  def fiscal_year(d)  tools/run:2",
        ])

    def test_grep_finds_a_word_in_a_name_or_in_a_docstring_line(self):
        names = [e["name"] for e in json.loads(self.run_it("--grep", "LATEST", "--json").stdout)]
        self.assertEqual(names, ["Calendar.last"])
        names = [e["name"] for e in json.loads(self.run_it("--grep", "fiscal", "--json").stdout)]
        self.assertEqual(names, ["fiscal_year", "fiscal_year.inner", "fiscal_year"])

    def test_repeats_are_top_level_names_in_more_than_one_file(self):
        self.assertEqual(json.loads(self.run_it("--repeats", "--json").stdout), {
            "MONTHS": ["pkg/periods.py:2", "pkg/report.py:1"],
            "fiscal_year": ["pkg/periods.py:6", "tools/run:2"]})

    def test_paths_narrow_the_list_from_any_folder(self):
        done = self.run_it("report.py", cwd=self.root / "pkg")
        self.assertEqual(done.stdout.splitlines()[0], "pkg/report.py")
        self.assertNotIn("periods", done.stdout)

    def test_a_file_that_does_not_parse_is_named_and_fails_the_run(self):
        (self.root / "pkg" / "broken.py").write_text("def (:\n", encoding="utf-8")
        done = self.run_it()
        self.assertEqual(done.returncode, 1)
        self.assertIn("pkg/broken.py left out", done.stderr)
        self.assertIn("pkg/report.py", done.stdout)


if __name__ == "__main__":
    unittest.main()
