"""Validate the optional task against the real base and registry constructor."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

PIN = "3f37967d1cba8a34748274c5570d46b341642d1b"
ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("checkout", type=Path)
    args = ap.parse_args()
    checkout = args.checkout.resolve()
    actual = subprocess.check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip()
    if actual != PIN:
        ap.error(f"Expected pinned TuRTLe fork commit {PIN}; got {actual}")
    sys.path[:0] = [str(checkout / "turtle"), str(ROOT), str(ROOT / "integrations")]

    from tasks.base import Task
    from src.utils.task_updater import TaskUpdater
    from turtle_task import RTLPatchGate

    class OnlyPatchGate(TaskUpdater):
        # Reuse upstream registry construction lifecycle and get_task(),
        # without importing unrelated generation/benchmark modules.
        def _load_new_modules(self):
            pass

        def _create_extended_registry(self):
            self.extended_registry = {"rtl_patch_gate": RTLPatchGate}

    task = OnlyPatchGate().get_task("rtl_patch_gate", argparse.Namespace(rtl_patch_seed=17))
    assert isinstance(task, Task) and task.requires_execution
    doc, = task.get_dataset()
    prompt = task.get_prompt(doc)
    assert doc["module"] in prompt and "same rising edge" in prompt
    samples = [(ROOT / "rtl" / f"{variant}.sv").read_text(encoding="utf-8")
               for variant in ("baseline", "naive", "fixed")]
    fenced = "```systemverilog\n" + samples[-1] + "```"
    assert task.postprocess_generation(fenced, 0) == samples[-1].strip()
    scores = task.process_results([samples], [task.get_reference(doc)])
    assert scores == {"candidates": 3, "target_passes": 2, "accepted": 1,
                      "regression_rejects": 1, "original_bug_rejects": 1,
                      "compile_or_sim_errors": 0}, scores
    print(json.dumps({"turtle_commit": actual, "check": "task interface and upstream registry constructor",
                      "scores": scores}, indent=2))


if __name__ == "__main__":
    main()
