"""Tests for pictures on the owner dashboard: capped to the container and linked to the full-size file."""
import pathlib
import re
import sys
import tempfile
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

    def test_every_attached_picture_is_shown_once_near_its_first_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "p" / "walkthroughs" / "pr1.md"
            path.with_suffix(".files").mkdir(parents=True)
            for name in ("a.png", "b.png", "drawn.png", "item.png", "loose.png", "deal.xlsx"):
                (path.with_suffix(".files") / name).touch()
            path.write_text("See [b](b.png), [a](a.png) and [deal](deal.xlsx).\n\nNext. [b](b.png)\n\n"
                            "- one [item](item.png)\n- two\n\n![drawn](drawn.png)\n")
            out = owner_dash.walkthrough_html(path)
        self.assertEqual(re.findall(r'<img src="/p/walkthroughs/pr1.files/(\w+)', out), ["loose", "b", "a", "item", "drawn"])
        self.assertLess(out.index('<img src="/p/walkthroughs/pr1.files/a.png'), out.index("Next."))
        self.assertLess(out.index('<img src="/p/walkthroughs/pr1.files/item.png'), out.index("two"))


if __name__ == "__main__":
    unittest.main()
