"""Optional local task for the pinned Silimate TuRTLe fork. See integration notes."""
from __future__ import annotations
import argparse
from collections import Counter
import os
from pathlib import Path
import re
import shutil
import tempfile

from tasks.base import Task
import patch_gate as gate


class RTLPatchGate(Task):
    DATASET_PATH = None
    DATASET_NAME = None

    def __init__(self, **kwargs):
        # Keep one fully local fixture. No Hugging Face dataset or model access.
        self.stop_words = []
        self.requires_execution = True
        options = kwargs.get("kwargs", {})
        self.seed = int(options.get("rtl_patch_seed", 17))
        self._doc = {
            "id": "elastic-buffer-rollover-001",
            "module": gate.FIXTURES["baseline"].read_text(encoding="utf-8"),
            "bug": "When a full slot sends A and accepts B on the same rising edge, B is lost.",
        }

    def get_dataset(self):
        return [self._doc]

    def get_prompt(self, doc):
        return (
            "Repair this SystemVerilog elastic buffer without changing its module ports. "
            "The slot must accept B while sending A on the same rising edge, preserve the "
            "currently buffered beat under backpressure, and flush on active-low reset. "
            "Return the complete module including its module declaration and endmodule. "
            "No extra prose.\n"
            f"Observed bug: {doc['bug']}\n\n{doc['module']}"
        )

    def get_reference(self, doc):
        return gate.FIXTURES["fixed"].read_text(encoding="utf-8")

    def postprocess_generation(self, generation, idx):
        fences = re.findall(r"```(?:systemverilog|verilog|sv)?[ \t]*\n(.*?)```",
                            generation, flags=re.IGNORECASE | re.DOTALL)
        candidates = [text.strip() for text in fences if re.search(r"\bmodule\s+elastic_buffer\b", text)]
        return candidates[-1] if candidates else generation.strip()

    def process_results(self, generations, references):
        if os.environ.get("RTL_PATCH_GATE_ALLOW_SIM") != "1":
            raise RuntimeError("Use a sandbox for untrusted RTL. Set RTL_PATCH_GATE_ALLOW_SIM=1 to opt in.")
        if len(generations) != len(references):
            raise ValueError("Expected one candidate group per TuRTLe problem reference")
        iverilog, vvp = shutil.which("iverilog"), shutil.which("vvp")
        if not (iverilog and vvp):
            raise RuntimeError("This task requires Icarus Verilog (iverilog and vvp on PATH)")
        options = argparse.Namespace(seed=self.seed, timeout=10.0, ivl_base=None)
        verdicts = Counter()
        target_pass = 0
        with tempfile.TemporaryDirectory(prefix="turtle-rtl-patch-") as temp:
            file = Path(temp) / "candidate.sv"
            for candidates in generations:
                for text in candidates:
                    file.write_text(text, encoding="utf-8")
                    run = gate.simulate("candidate", file, options, iverilog, vvp)
                    verdicts[run["outcome"]] += 1
                    target_pass += any(c["name"] == "rollover" and c["result"] == "PASS"
                                       for c in run["checks"])
        total = sum(verdicts.values())
        return {
            "candidates": total,
            "target_passes": target_pass,
            "accepted": verdicts["ACCEPT: target and regressions pass"],
            "regression_rejects": verdicts["REJECT: regression"],
            "original_bug_rejects": verdicts["REJECT: original bug still present"],
            "compile_or_sim_errors": verdicts["ERROR"],
        }
