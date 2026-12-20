import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class GateTest(unittest.TestCase):
    def gate(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "patch_gate.py"), "--json", *args],
                              cwd=ROOT, capture_output=True, text=True, check=False)

    def test_demo_matches_expected_and_trace_proves_regression(self):
        result = self.gate()
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        report = json.loads(result.stdout)
        self.assertTrue(report["expected_outcomes_observed"])
        base, naive, fixed = [dict((case["name"], case) for case in run["checks"])
                              for run in report["runs"]]
        self.assertEqual(base["rollover"]["trace"][-1]["out_valid"], "0")
        self.assertEqual(naive["rollover"]["trace"][-1]["out_data"], "c5")
        before, after = naive["hold"]["trace"]
        self.assertEqual((before["in_ready"], before["out_ready"], before["out_data"]),
                         ("0", "0", "3a"))
        self.assertEqual((after["in_ready"], after["out_ready"], after["out_data"]),
                         ("0", "0", "c5"))
        self.assertEqual(fixed["hold"]["trace"][-1]["out_data"], "3a")
        self.assertTrue(all(case["result"] == "PASS" for case in fixed.values()))

    def test_candidate_exit_codes(self):
        self.assertEqual(self.gate("--candidate", "rtl/fixed.sv").returncode, 0)
        self.assertEqual(self.gate("--variant", "naive").returncode, 1)
        self.assertEqual(self.gate("--candidate", "does-not-exist.sv").returncode, 2)


if __name__ == "__main__":
    unittest.main()
