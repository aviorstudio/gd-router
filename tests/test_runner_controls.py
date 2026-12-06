#!/usr/bin/env python3
"""Run the owned engine failure corpus against the shared assertion runner."""
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]

class RouterRunnerControls(unittest.TestCase):
    def execute(self, name, sentinel, timeout=45):
        subprocess.run([
            "akros", "godot", "test", "--project", str(ROOT), "--script", str(ROOT / "tests/runner_fixtures" / name),
            "--sentinel", sentinel, "--timeout", str(timeout),
        ], cwd=ROOT, check=True, timeout=timeout + 10)

    def test_failure_corpus_then_restored_pass(self):
        controls = [
            ("runtime_error_zero_exit.gd", "PASS runner-control runtime-error", 45),
            ("overwritten_failure.gd", "PASS runner-control overwritten-failure", 45),
            ("unreachable.gd", "PASS runner-control unreachable", 45),
            ("parse_error.gd", "PASS runner-control parse-error", 45),
            ("hang.gd", "PASS runner-control hang", 1),
            ("does-not-exist.gd", "PASS runner-control missing", 45),
        ]
        for name, sentinel, timeout in controls:
            with self.subTest(control=name), self.assertRaises(subprocess.CalledProcessError):
                self.execute(name, sentinel, timeout)
        self.execute("pass.gd", "PASS runner-control reachable=1 assertions=1")

if __name__ == "__main__":
    unittest.main(verbosity=2)
