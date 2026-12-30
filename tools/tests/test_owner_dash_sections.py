"""Tests for the numbered sections of a posted page: each folds under its own title and nothing is lost."""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "owner-dash"))
import owner_dash  # noqa: E402


def shape(md):
    """The page as nested folds: '(' opens a section, its title, then its text, ')' closes it."""
    out = owner_dash.render(md)
    out = out.replace("<details class=sec open><summary>", "(").replace("</summary>", ":").replace("</details>", ")")
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", out)).strip()


class Sections(unittest.TestCase):
    def test_a_bold_number_folds_what_follows_under_its_title(self):
        self.assertEqual(shape("Intro.\n\n**1. Why:** Because `x`.\n\nMore.\n\n**2a. Proof**\n\nRan.\n"),
                         "Intro. (1. Why:: Because x. More. )(2a. Proof:Ran. )")

    def test_a_heading_section_holds_its_smaller_parts_and_ends_at_its_own_level(self):
        self.assertEqual(shape("## 1. A\n\n### Part\n\na\n\n**1. In**\n\nb\n\n## Other\n\nc\n"),
                         "(1. A :Part a (1. In:b ))Other c")

    def test_a_bold_number_alone_keeps_its_line_as_the_title(self):
        self.assertEqual(shape("**4.** How it works\n\na\n"), "(4. How it works:a )")

    def test_other_text_is_not_folded(self):
        for md in ("**12 tests** pass.", "## 2026 results", "1. one\n2. two", "- **1. nested**", "**Note:** x"):
            self.assertNotIn("<details", owner_dash.render(md))


if __name__ == "__main__":
    unittest.main()
