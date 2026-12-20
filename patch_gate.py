#!/usr/bin/env python3
"""Local, simulator-backed gate for candidate elastic-buffer RTL."""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIXTURES = {n: ROOT / "rtl" / f"{n}.sv" for n in ("baseline", "naive", "fixed")}
TB = ROOT / "tests" / "buffer_tb.sv"
TESTS = (
    ("rollover", "target"),
    ("hold", "regression"),
    ("ordered_drain", "regression"),
    ("reset_flush", "regression"),
    ("scoreboard", "regression"),
)


def invoke(cmd, workdir, timeout):
    try:
        proc = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, f"command timed out after {timeout:g}s"
    except OSError as exc:
        return None, str(exc)
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def simulate(variant, source, args, iverilog, vvp):
    result = {"variant": variant, "outcome": "ERROR", "checks": []}
    if not source.is_file():
        return result | {"diagnostic": f"RTL source not found: {source}"}
    with tempfile.TemporaryDirectory(prefix="rtl-patch-gate-") as directory:
        build = Path(directory) / "buffer.vvp"
        cmd = [iverilog] + (["-B", args.ivl_base] if args.ivl_base else [])
        rc, log = invoke(cmd + ["-g2012", "-s", "buffer_tb", "-o", str(build),
                                str(TB), str(source)], directory, args.timeout)
        if rc != 0:
            return result | {"diagnostic": f"compile failed: {log}"}
        for name, kind in TESTS:
            rc, log = invoke([vvp, str(build), f"+CASE={name}", f"+SEED={args.seed}"],
                             directory, args.timeout)
            if rc == 0 and f"PATCH_GATE_PASS {name}" in log.splitlines():
                outcome, detail = "PASS", ""
            elif rc == 1 and re.search(r"^FATAL: .*buffer_tb\.sv:\d+:", log, re.M):
                outcome = "FAIL"
                failure = next(line for line in log.splitlines() if line.startswith("FATAL: "))
                detail = failure.split(": ", 2)[-1]
            else:
                outcome, detail = "ERROR", log or f"simulator exit {rc} without verdict"
            trace = []
            for line in log.splitlines():
                fields = line.split()
                if len(fields) == 9 and fields[0] == "PATCH_GATE_TRACE":
                    _, ns, checkpoint, iv, din, ir, ov, dout, ready = fields
                    trace.append({"time_ns": int(ns), "checkpoint": checkpoint,
                                  "in_valid": iv, "in_data": din, "in_ready": ir,
                                  "out_valid": ov, "out_data": dout, "out_ready": ready})
            result["checks"].append({"name": name, "kind": kind, "result": outcome,
                                     "diagnostic": detail, "trace": trace})
    outcomes = {check["name"]: check["result"] for check in result["checks"]}
    result["outcome"] = (
        "ERROR" if "ERROR" in outcomes.values()
        else "REJECT: original bug still present" if outcomes["rollover"] != "PASS"
        else "REJECT: regression" if "FAIL" in outcomes.values()
        else "ACCEPT: target and regressions pass"
    )
    return result


def show(data):
    print("RTL Patch Gate | Icarus Verilog | deterministic seed:", data["seed"])
    if "error" in data:
        print(data["error"])
    for run in data["runs"]:
        print(f'\n{run["variant"]}: {run["outcome"]}')
        if run.get("diagnostic"):
            print(" ", run["diagnostic"])
        for check in run["checks"]:
            detail = f'  {check["diagnostic"]}' if check["diagnostic"] else ""
            print(f'  {check["result"]:<5} {check["name"]}{detail}')
    if "expected_outcomes_observed" in data:
        print("\nDemo sanity check:", "PASS" if data["expected_outcomes_observed"] else "FAIL")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    scope = ap.add_mutually_exclusive_group()
    scope.add_argument("--variant", choices=tuple(FIXTURES))
    scope.add_argument("--candidate", type=Path, help="single .sv with the elastic_buffer interface")
    ap.add_argument("--json", action="store_true", help="emit the report as JSON to standard output")
    ap.add_argument("--seed", type=int, default=17, help="scoreboard seed (default: 17)")
    ap.add_argument("--timeout", type=float, default=10, help="seconds per compile/simulation")
    ap.add_argument("--iverilog", default="iverilog")
    ap.add_argument("--vvp", default="vvp")
    ap.add_argument("--ivl-base", help="tool library directory for relocatable Icarus installations")
    args = ap.parse_args()
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        ap.error("--timeout must be finite and positive")
    if not 1 <= args.seed <= 2**31-1:
        ap.error("--seed must be within 1..2147483647")
    tools = (shutil.which(args.iverilog), shutil.which(args.vvp))
    data = {"seed": args.seed, "runs": []}
    if not all(tools):
        data["error"] = "Icarus Verilog is required. Put both iverilog and vvp on PATH."
        code = 2
    else:
        iverilog, vvp = (str(Path(tool).absolute()) for tool in tools)
        demo = not (args.variant or args.candidate)
        selected = FIXTURES if demo else (
            {"candidate": args.candidate.resolve()} if args.candidate
            else {args.variant: FIXTURES[args.variant]}
        )
        data["runs"] = [simulate(label, source, args, iverilog, vvp)
                        for label, source in selected.items()]
        verdicts = [run["outcome"] for run in data["runs"]]
        if demo:
            expected = verdicts == ["REJECT: original bug still present",
                                    "REJECT: regression", "ACCEPT: target and regressions pass"]
            data["expected_outcomes_observed"] = expected
            code = 2 if "ERROR" in verdicts else 0 if expected else 1
        else:
            code = 2 if "ERROR" in verdicts else 0 if verdicts[0].startswith("ACCEPT") else 1
    if args.json:
        print(json.dumps(data, indent=2))
    else:
        show(data)
    return code


if __name__ == "__main__":
    sys.exit(main())
