"""Tests for the low-space warning (only the disk sizes are stood in for) and the old-scratch list (real folders)."""
import os
import pathlib
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "owner-dash"))
import disk  # noqa: E402


class Warning(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.c, self.state, self.away = pathlib.Path(tmp.name), {}, False
        for patch in (mock.patch.object(disk, "WINDOWS", self.c),
                      mock.patch.object(disk.shutil, "disk_usage", lambda path: SimpleNamespace(
                          free=self.gb * disk.GB, used=40 * disk.GB))):
            patch.start()
            self.addCleanup(patch.stop)

    def told(self, *sizes):
        found = []
        for self.gb in sizes:
            found.append(disk.warning(self.state, lambda: self.away))
        return found

    def wsl_file(self, name, gb):
        path = self.c / "Users/me/AppData/Local/wsl" / name / "ext4.vhdx"
        path.parent.mkdir(parents=True)
        with path.open("wb") as out:
            out.truncate(gb * disk.GB)

    def test_each_level_is_told_once_on_the_way_down(self):
        self.assertEqual(self.told(51, 49, 48, 19, 18, 4),
                         [None, "C: has 49 GB free.", None, "C: has 19 GB free.", None, "C: has 4 GB free."])

    def test_a_warning_waits_for_the_owner_to_come_back(self):
        self.away = True
        self.assertEqual(self.told(49, 48), [None, None])
        self.away = False
        self.state["next"] = 0  # a minute later
        self.assertEqual(self.told(48), ["C: has 48 GB free."])

    def test_hovering_at_a_level_stays_quiet_and_a_real_recovery_rearms_it(self):
        self.assertEqual(self.told(49, 51, 49), ["C: has 49 GB free.", None, None])
        self.assertEqual(self.told(61, 49), [None, "C: has 49 GB free."])
        self.assertEqual(self.told(19, 31, 19), ["C: has 19 GB free.", None, "C: has 19 GB free."])

    def test_what_wsl_would_give_back_is_named_only_when_its_file_is_certain(self):
        self.wsl_file("one", 120)
        self.assertEqual(self.told(10), ["C: has 10 GB free. Compacting WSL would give back about 80 GB."])
        self.wsl_file("two", 120)
        self.state = {}
        self.assertEqual(self.told(10), ["C: has 10 GB free."])

    def test_nothing_off_wsl(self):
        with mock.patch.object(disk, "WINDOWS", self.c / "absent"):
            self.assertEqual(self.told(1), [None])


class Leftovers(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home, self.out = pathlib.Path(tmp.name), pathlib.Path(tmp.name) / "scratch.json"
        for name, value in (("HOMES", self.home), ("LISTED_GB", 0.001)):
            patch = mock.patch.object(disk, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def item(self, name, mb, days, inside_days=None):
        folder = self.home / "me" / "scratch" / name
        (folder / "deep").mkdir(parents=True)
        (folder / "deep" / "f").write_bytes(b"x" * mb * 2**20)
        for path in (folder / "deep" / "f", folder / "deep", folder):
            at = time.time() - 86400 * (inside_days if inside_days is not None and path.name == "f" else days)
            os.utime(path, (at, at))
        return str(folder)

    def test_old_items_biggest_first_and_one_recent_file_deep_inside_keeps_a_folder_off_the_list(self):
        small, big = self.item("small one", 2, 20), self.item("big", 5, 30)
        self.item("in use", 5, 30, inside_days=1)
        self.item("tiny", 0, 30)
        disk.measure(self.out)
        rows, _, count = disk.leftovers(self.out)
        self.assertEqual(([r["path"] for r in rows], count), ([big, small], 1))

    def test_old_items_in_a_busy_temp_folder_are_listed_on_their_own(self):
        old = self.item("tmp/old", 5, 30)
        self.item("tmp/new", 5, 1)
        disk.measure(self.out)
        self.assertEqual([r["path"] for r in disk.leftovers(self.out)[0]], [old])

    def test_an_item_removed_since_the_measurement_is_not_listed(self):
        gone = pathlib.Path(self.item("gone", 5, 30))
        disk.measure(self.out)
        gone.rename(self.home / "elsewhere")
        self.assertEqual(disk.leftovers(self.out)[0], [])


if __name__ == "__main__":
    unittest.main()
