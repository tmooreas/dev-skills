"""Tests for the walkthrough's name checks: a list of names is not an explanation, and a new name nothing in the PR
uses needs a "Why declared:" line."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "owner-dash"))
import owner_dash  # noqa: E402


def code_file(path, lines, spans):
    return {"path": path, "hunks": [{"header": f"@@ -0,0 +1,{len(lines)} @@", "lines": ["+" + l for l in lines]}],
            "spans": spans}


NAMES = {"load_rows", "save_rows", "Row", "LIMIT"}


class Explained(unittest.TestCase):
    def test_paths_and_literals_in_code_spans_are_not_counted_as_names(self):
        md = '- `LIMIT` (`pkg/rows.py`:19): `"confirm"` is removed from the allowed keys.'
        self.assertIn("LIMIT", owner_dash.explained(md, NAMES))

    def test_a_sentence_about_the_name_explains_it(self):
        self.assertIn("load_rows", owner_dash.explained("`load_rows` reads the sheet and returns one row per deal.", NAMES))

    def test_a_run_of_names_does_not(self):
        self.assertNotIn("load_rows", owner_dash.explained("Also touched: `load_rows`, `save_rows`, `Row`, `LIMIT`.", NAMES))

    def test_a_bulleted_run_of_names_does_not(self):
        self.assertNotIn("load_rows", owner_dash.explained("Changed:\n\n- `load_rows`\n- `save_rows`\n", NAMES))

    def test_a_heading_item_is_read_with_what_is_nested_under_it(self):
        md = "- `load_rows` (`pkg/rows.py:12`), new:\n  - reads the sheet and refuses a row with a blank id\n"
        self.assertIn("load_rows", owner_dash.explained(md, NAMES))

    def test_names_nested_under_a_heading_item_are_still_a_run_of_names(self):
        self.assertNotIn("load_rows", owner_dash.explained("- Changed:\n  - `load_rows`\n  - `save_rows`\n", NAMES))

    def test_several_names_explained_together_are_explained(self):
        md = "- `load_rows`, `save_rows`, `Row`, `LIMIT` (`:33-47`): the four pieces the sheet reader is built from."
        self.assertIn("Row", owner_dash.explained(md, NAMES))

    def test_one_explaining_mention_is_enough(self):
        md = "Touched: `load_rows`, `save_rows`.\n\n`load_rows` now refuses a row with a blank id.\n"
        self.assertIn("load_rows", owner_dash.explained(md, NAMES))

    def test_a_table_row_with_text_explains_it(self):
        self.assertIn("load_rows", owner_dash.explained("| `load_rows` | reads the sheet into typed rows |", NAMES))

    def test_a_name_only_in_fenced_code_is_not_explained(self):
        self.assertNotIn("load_rows", owner_dash.explained("```\nload_rows(path)\n```\n", NAMES))

    def test_a_name_absent_is_not_explained(self):
        self.assertNotIn("load_rows", owner_dash.explained("`save_rows` writes the sheet back to disk.", NAMES))

    def test_one_mechanical_bullet_explains_every_name_it_lists(self):
        md = "- **Mechanical:** renamed `a` to `b` in `load_rows`, `save_rows`, `Row`, `LIMIT`."
        self.assertEqual(owner_dash.explained(md, NAMES), NAMES)
        self.assertEqual(owner_dash.explained("- **Mechanical:** `load_rows`, `save_rows`", NAMES), set())


class TooLong(unittest.TestCase):
    def files(self, lines, path="pkg/rows.py"):
        return [code_file(path, ["x = 1"] * lines, {})]

    def test_the_limit_follows_the_changed_code_lines(self):
        for lines, limit in ((50, 400), (51, 1200), (200, 1200), (201, 1500)):
            self.assertIsNone(owner_dash.too_long("word " * limit, self.files(lines)))
            self.assertEqual(owner_dash.too_long("word " * (limit + 1), self.files(lines)), (limit + 1, limit))

    def test_test_lines_do_not_raise_the_limit(self):
        self.assertEqual(owner_dash.too_long("word " * 401, self.files(300, "tests/test_rows.py")), (401, 400))

    def test_mistakes_and_code_blocks_are_not_counted(self):
        md = "**What went wrong**\n\n" + "- bad \n" * 500 + "\n**4. Code**\n\n```\n" + "x " * 500 + "\n```\n" + "word " * 390
        self.assertIsNone(owner_dash.too_long(md, self.files(10)))


class WhyDeclared(unittest.TestCase):
    NEW = code_file("pkg/spec.py", ["class TabSpec:", "    rows: int"], {"TabSpec": [[1, 2]]})

    def test_a_new_name_nothing_uses_needs_the_line(self):
        self.assertEqual(owner_dash.unjustified("`TabSpec` holds the rows.", [self.NEW]), [("pkg/spec.py", "TabSpec")])

    def test_the_line_naming_it_satisfies_the_check(self):
        md = "- `TabSpec`. Why declared: the builder in #701 reads it; this PR only fixes its shape."
        self.assertEqual(owner_dash.unjustified(md, [self.NEW]), [])

    def test_a_line_for_another_name_does_not(self):
        self.assertEqual(owner_dash.unjustified("Why declared: `Other` is read later.", [self.NEW]),
                         [("pkg/spec.py", "TabSpec")])

    def test_a_caller_added_in_the_same_pr_satisfies_it(self):
        caller = code_file("pkg/build.py", ["def build():", "    return TabSpec(3)"], {"build": [[1, 2]]})
        self.assertEqual([n for _, n in owner_dash.unjustified("", [self.NEW, caller])], ["build"])

    def test_a_test_added_in_the_same_pr_satisfies_it(self):
        test = code_file("tests/test_spec.py", ["def test_spec():", "    assert TabSpec(3).rows == 3"],
                         {"test_spec": [[1, 2]]})
        self.assertEqual(owner_dash.unjustified("", [self.NEW, test]), [])

    def test_its_own_body_is_not_a_caller(self):
        recursive = code_file("pkg/walk.py", ["def walk(n):", "    return walk(n - 1)"], {"walk": [[1, 2]]})
        self.assertEqual(owner_dash.unjustified("", [recursive]), [("pkg/walk.py", "walk")])

    def test_a_name_that_existed_before_is_not_asked_about(self):
        edited = {"path": "pkg/old.py", "spans": {"old": [[1, 3]]},
                  "hunks": [{"header": "@@ -1,3 +1,3 @@", "lines": [" def old():", "-    return 1", "+    return 2", " # end"]}]}
        self.assertEqual(owner_dash.unjustified("", [edited]), [])

    def test_a_dunder_method_is_not_asked_about(self):
        dunder = code_file("pkg/err.py", ["class Err(Exception):", "    def __str__(self):", "        return 'x'"],
                           {"Err": [[1, 3]], "__str__": [[2, 3]]})
        self.assertEqual(owner_dash.unjustified("Why declared: `Err` is raised by the loader in the next PR.", [dunder]), [])


if __name__ == "__main__":
    unittest.main()
