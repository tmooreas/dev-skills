"""Tests for tools/cited_paths.py: a cited path that is missing is reported, and nothing else is."""
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import cited_paths  # noqa: E402


class CitedPaths(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        (self.root / "bin").mkdir()
        (self.root / "bin" / "there").write_text("")
        (self.root / "skills" / "a").mkdir(parents=True)
        (self.root / "skills" / "a" / "other.md").write_text("")

    def check(self, text):
        (self.root / "skills" / "a" / "SKILL.md").write_text(text, encoding="utf-8")
        return cited_paths.missing(self.root, ["skills/a/SKILL.md"])

    def test_paths_that_exist_pass(self):
        self.assertEqual(self.check("Run `bin/there`; see [other](other.md#part) and `skills/a/other.md`."), [])

    def test_a_missing_code_path_is_reported(self):
        self.assertEqual(self.check("Run `bin/gone`."), ["skills/a/SKILL.md: bin/gone does not exist"])

    def test_a_missing_link_is_reported_from_the_citing_file(self):
        self.assertEqual(self.check("See [x](gone.md)."), ["skills/a/SKILL.md: gone.md does not exist"])

    def test_web_links_commands_and_placeholders_are_not_paths(self):
        text = "[site](https://example.com) `bin/gone --flag` `skills/<name>/SKILL.md` `gone.py`"
        self.assertEqual(self.check(text), [])


if __name__ == "__main__":
    unittest.main()
