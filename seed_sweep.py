#!/usr/bin/env python3
"""Run deterministic producer/backpressure schedules against the same RTL scoreboard."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import shutil
import tempfile

from patch_gate import FIXTURES, TB, invoke

CYCLES_PER_SEED = 256
EXPECTED_OUTCOME = {"baseline": "FAIL", "naive": "FAIL", "fixed": "PASS"}


def sweep(seed_start: int, seed_count: int, iverilog: str, vvp: str, timeout: float):
    seeds = range(seed_start, seed_start + seed_count)
    report = {"seed_start": seed_start, "seed_count": seed_count,
              "cycles_per_seed": CYCLES_PER_SEED, "variants": {}}
    with tempfile.TemporaryDirectory(prefix="rtl-patch-sweep-") as folder:
        workdir = Path(folder)
        for name, rtl in FIXTURES.items():
            executable = workdir / f"{name}.vvp"
            ret, log = invoke([iverilog, "-g2012", "-s", "buffer_tb", "-o",
                               str(executable), str(TB), str(rtl)], workdir, timeout)
            if ret != 0:
                report["variants"][name] = {"error": f"compile failed: {log}"}
                continue
            outcomes, completed, cycle_counts = Counter(), 0, 0
            by_seed = []
            for seed in seeds:
                ret, log = invoke([vvp, str(executable), "+CASE=scoreboard", f"+SEED={seed}"],
                                  workdir, timeout)
                lines = log.splitlines()
                fatal = next((line for line in lines
                              if re.match(r"^FATAL: .*buffer_tb\.sv:\d+:", line)), None)
                if ret == 0 and "PATCH_GATE_PASS scoreboard" in lines:
                    outcome, cycles = "PASS", CYCLES_PER_SEED
                    completed += 1
                    diagnostic = None
                elif ret == 1 and fatal:
                    outcome = "FAIL"
                    match = re.search(rf"seed {seed} cycle (\d+)", fatal)
                    # A failure at zero-based cycle n means n prior checks passed.
                    cycles = (int(match[1]) if match else CYCLES_PER_SEED
                              if "schedule terminal state" in fatal else None)
                    diagnostic = fatal.split(": ", 2)[-1]
                else:
                    outcome, cycles = "ERROR", None
                    diagnostic = log or f"simulator exit {ret} without a scoreboard verdict"
                by_seed.append({"seed": seed, "outcome": outcome, "cycles_checked_ok": cycles,
                                "diagnostic": diagnostic})
                outcomes[outcome] += 1
                if cycles is not None:
                    cycle_counts += cycles
            report["variants"][name] = {
                "passed": outcomes["PASS"], "failed": outcomes["FAIL"], "errors": outcomes["ERROR"],
                "full_schedules_passed": completed,
                "cycles_in_full_passing_schedules": completed * CYCLES_PER_SEED,
                "cycles_checked_ok": cycle_counts,
                "seeds": by_seed,
            }
    rows = report["variants"]
    errors = any(row.get("error") or row.get("errors") for row in rows.values())
    expectation_met = not errors and all(
        (rows[name]["passed"] if outcome == "PASS" else rows[name]["failed"]) == seed_count
        for name, outcome in EXPECTED_OUTCOME.items())
    report["expected_outcomes_observed"] = expectation_met
    return report, 2 if errors else (0 if expectation_met else 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seed-start", type=int, default=1)
    ap.add_argument("--seed-count", type=int, default=32)
    ap.add_argument("--timeout", type=float, default=10, help="seconds per compile or simulation")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    if (not 1 <= args.seed_count <= 1024 or
            not 1 <= args.seed_start <= 2**31 - args.seed_count):
        ap.error("seed-count must be 1..1024; all seeds must be in 1..2147483647")
    if not 0 < args.timeout < float("inf"):
        ap.error("timeout must be finite and positive")
    iverilog, vvp = shutil.which("iverilog"), shutil.which("vvp")
    if not (iverilog and vvp):
        error = "Icarus Verilog is required (iverilog and vvp on PATH)"
        print(json.dumps({"error": error}) if args.json else error)
        return 2
    report, status = sweep(args.seed_start, args.seed_count, str(Path(iverilog).absolute()),
                           str(Path(vvp).absolute()), args.timeout)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"Seeds {args.seed_start}–{args.seed_start + args.seed_count - 1}, "
              f"{CYCLES_PER_SEED} scoreboard cycles per fully passing schedule")
        for name, row in report["variants"].items():
            if "error" in row:
                print(f"{name}: {row['error']}")
                continue
            print(f"{name}: {row['passed']}/{args.seed_count} pass, {row['failed']} reject, "
                  f"{row['errors']} errors; {row['cycles_in_full_passing_schedules']} "
                  f"cycles in full passing schedules")
        print(f"Sweep expectations: {'PASS' if report['expected_outcomes_observed'] else 'FAIL'}")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
