"""Tests for the line numbers beside a diff on the owner dashboard: old file, then new file."""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "owner-dash"))
import owner_dash  # noqa: E402

CODE = """diff --git a/rows.py b/rows.py
--- a/rows.py
+++ b/rows.py
@@ -10,5 +20,6 @@ def load():
 first = 1
-second = 2
+second = 3
+third = 4
 fourth = 5
 fifth = 6
-last = 7
+last = 8
\\ No newline at end of file
"""
PROSE = """diff --git a/guide.md b/guide.md
--- a/guide.md
+++ b/guide.md
@@ -3,3 +3,4 @@
 Intro.
-Read the sheet and stop at the first blank row.
+A wholly new opening.
+Read the sheet and stop at the second blank row.
 End.
"""


def numbers(shown):
    return re.findall(r'<span class=(\w+) data-o="(\d*)" data-n="(\d*)">', shown)


class LineNumbers(unittest.TestCase):
    def test_each_side_counts_only_its_own_lines(self):
        f = owner_dash.parse_diff(CODE)[0]
        self.assertEqual(numbers(owner_dash.diff_html(f["path"], f["hunks"])), [
            ("dc", "10", "20"), ("dd", "11", ""), ("da", "", "21"), ("da", "", "22"), ("dc", "12", "23"),
            ("dc", "13", "24"), ("dd", "14", ""), ("da", "", "25"), ("dc", "", "")])

    def test_an_edited_prose_line_shows_both_its_numbers(self):
        f = owner_dash.parse_diff(PROSE)[0]
        self.assertEqual(numbers(owner_dash.diff_html(f["path"], f["hunks"])),
                         [("dc", "3", "3"), ("da", "", "4"), ("dm", "4", "5"), ("dc", "5", "6")])

    def test_a_block_beside_the_text_keeps_the_file_s_numbers(self):
        f = owner_dash.parse_diff(CODE)[0]
        whole = set(numbers(owner_dash.diff_html(f["path"], f["hunks"])))
        parts = owner_dash.pieces(f["path"], f["hunks"][0])
        self.assertGreater(len(parts), 1)
        shown = [n for p in parts for n in numbers(owner_dash.diff_html(f["path"], [p]))]
        self.assertEqual([n for n in shown if n not in whole], [])
        self.assertIn(("da", "", "25"), shown)


if __name__ == "__main__":
    unittest.main()
