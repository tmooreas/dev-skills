"""Tests for bin/owner-presence: the three states, with the Windows call replaced."""
import importlib.machinery
import importlib.util
import pathlib
import subprocess
import unittest

PATH = pathlib.Path(__file__).resolve().parents[2] / "bin" / "owner-presence"
loader = importlib.machinery.SourceFileLoader("owner_presence", str(PATH))
owner_presence = importlib.util.module_from_spec(importlib.util.spec_from_loader("owner_presence", loader))
loader.exec_module(owner_presence)


def raises(error):
    def call():
        raise error
    return call


class Presence(unittest.TestCase):
    def state(self, idle_seconds, threshold=300):
        owner_presence.idle_seconds = idle_seconds
        return owner_presence.presence(threshold)

    def test_below_the_threshold_is_active(self):
        self.assertEqual(self.state(lambda: 299), {"state": "active", "idle_seconds": 299})

    def test_at_the_threshold_is_idle(self):
        self.assertEqual(self.state(lambda: 300), {"state": "idle", "idle_seconds": 300})

    def test_the_threshold_is_the_callers(self):
        self.assertEqual(self.state(lambda: 60, threshold=60)["state"], "idle")

    def test_no_powershell_is_unknown(self):
        self.assertEqual(self.state(raises(FileNotFoundError()))["state"], "unknown")

    def test_a_failed_call_is_unknown(self):
        self.assertEqual(self.state(raises(subprocess.CalledProcessError(1, "powershell.exe")))["state"], "unknown")

    def test_a_timeout_is_unknown(self):
        self.assertEqual(self.state(raises(subprocess.TimeoutExpired("powershell.exe", 20)))["state"], "unknown")

    def test_output_that_is_not_a_number_is_unknown(self):
        self.assertEqual(self.state(raises(ValueError()))["state"], "unknown")


if __name__ == "__main__":
    unittest.main()
