import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SeedSweepTest(unittest.TestCase):
    def command(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "seed_sweep.py"), *args],
                              cwd=ROOT, capture_output=True, text=True)

    def test_distinguishes_completed_coverage_from_early_mismatches(self):
        proc = self.command("--seed-start", "17", "--seed-count", "2", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        report = json.loads(proc.stdout)
        self.assertTrue(report["expected_outcomes_observed"])
        for name, result in report["variants"].items():
            self.assertEqual([item["seed"] for item in result["seeds"]], [17, 18])
            self.assertEqual(result["errors"], 0)
            self.assertEqual(result["cycles_in_full_passing_schedules"], 512 if name == "fixed" else 0)
            if name == "fixed":
                self.assertEqual(result["cycles_checked_ok"], 512)
                self.assertEqual(result["passed"], 2)
            else:
                self.assertEqual(result["failed"], 2)
                self.assertTrue(all(0 <= item["cycles_checked_ok"] < 256 for item in result["seeds"]))

    def test_rejects_seed_overflow(self):
        proc = self.command("--seed-start", "2147483647", "--seed-count", "2")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("all seeds must be", proc.stderr)


if __name__ == "__main__":
    unittest.main()
