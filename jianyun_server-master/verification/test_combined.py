"""Combined-test scheduling checks. No live endpoints or database are needed here."""
import subprocess
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from office_load import execute_load


class CombinedTest(unittest.TestCase):
    def test_standalone_and_smoke_never_invoke_an_extra_load(self):
        with patch("office_load.subprocess.run") as run, patch("office_load.subprocess.Popen") as proc:
            task = Mock()
            execute_load(Path("."), {}, True, task)
            execute_load(Path("."), {}, False)
            task.assert_not_called()
            proc.assert_not_called()
            self.assertEqual(run.call_count, 2)
            for call in run.call_args_list:
                self.assertTrue(call.kwargs["check"])

    def test_overlap_only_during_the_steady_stage(self):
        with patch("office_load.subprocess.Popen") as spawn, patch("office_load.time.monotonic") as clock:
            p = spawn.return_value
            p.poll.side_effect = [None, None, 0]
            p.wait.side_effect = [subprocess.TimeoutExpired("k6", 35), 0]
            clock.side_effect = [10, 45, 213]
            task = Mock()
            execute_load(Path("."), {}, False, task)
            task.assert_called_once_with()
            self.assertEqual(p.wait.call_args_list[0].kwargs["timeout"], 35)
            p.kill.assert_not_called()

    def test_early_exit_or_overrun_is_not_a_valid_measurement(self):
        with patch("office_load.subprocess.Popen") as spawn, patch("office_load.time.monotonic") as clock:
            p = spawn.return_value
            p.poll.return_value = 0
            p.wait.return_value = 0
            task = Mock()
            clock.return_value = 0
            with self.assertRaisesRegex(RuntimeError, "ramp"):
                execute_load(Path("."), {}, False, task)
            task.assert_not_called()
            p.poll.return_value = None
            p.wait.side_effect = [subprocess.TimeoutExpired("k6", 35), -1]
            clock.side_effect = [0, 35, 271]
            with self.assertRaisesRegex(RuntimeError, "steady"):
                execute_load(Path("."), {}, False, task)
            p.kill.assert_called_once_with()

    def test_exception_stops_only_the_started_load(self):
        with patch("office_load.subprocess.Popen") as spawn, patch("office_load.time.monotonic") as clock:
            p = spawn.return_value
            p.wait.side_effect = [subprocess.TimeoutExpired("k6", 35), -1]
            p.poll.return_value = None
            clock.side_effect = [0, 35]
            def fail():
                raise ValueError("test failed")
            with self.assertRaisesRegex(ValueError, "test failed"):
                execute_load(Path("."), {}, False, fail)
            p.kill.assert_called_once_with()
            self.assertEqual(p.wait.call_count, 2)


if __name__ == "__main__":
    unittest.main()
