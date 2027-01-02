"""Tests for the low-space warning: when it speaks, and what it says. Only the disk sizes are stood in for."""
import pathlib
import sys
import tempfile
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


if __name__ == "__main__":
    unittest.main()
