"""Tests for pictures on the owner dashboard: capped to the container and linked to the full-size file."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "owner-dash"))
import owner_dash  # noqa: E402


class Images(unittest.TestCase):
    def test_a_picture_links_to_its_own_file(self):
        self.assertIn('<a href="tab.png"><img src="tab.png" alt="Excel tab"', owner_dash.render("![Excel tab](tab.png)"))

    def test_a_picture_inside_a_link_keeps_that_link(self):
        out = owner_dash.render("[![Excel tab](tab.png)](https://example.com/pr)")
        self.assertEqual(out.count("<a "), 1)
        self.assertIn('href="https://example.com/pr"', out)

    def test_a_picture_after_a_closed_link_still_links_to_itself(self):
        out = owner_dash.render("[text](https://example.com) ![Excel tab](tab.png)")
        self.assertIn('<a href="tab.png"><img', out)

    def test_the_page_style_caps_a_picture_at_its_container(self):
        self.assertIn("img{max-width:100%;height:auto}", owner_dash.STYLE)


if __name__ == "__main__":
    unittest.main()
