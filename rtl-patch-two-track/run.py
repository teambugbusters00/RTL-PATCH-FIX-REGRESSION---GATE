#!/usr/bin/env python3
"""Prove that the reset-precedence mutation escapes the unmodified v2.1 gate."""
import argparse
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
CASES = ("reset_stalled", "reset_with_ready")
FATAL = re.compile(r"^FATAL: .*?\.sv:\d+: (.*)$", re.MULTILINE)


def invoke(command, timeout):
    try:
        p = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f"could not run {Path(command[0]).name}: {type(exc).__name__}"


def compile_and_check(args, source, tb, top, cases, work):
    out = work / f"{top}.vvp"
    iverilog = [args.iverilog] + (["-B", args.ivl_base] if args.ivl_base else [])
    ret, log = invoke(iverilog + ["-g2012", "-s", top, "-o", str(out), str(tb), str(source)],
                      args.timeout)
    if ret != 0:
        return [{"case": "compile", "outcome": "ERROR", "diagnostic": log}]
    results = []
    for case, flags, marker in cases:
        ret, log = invoke([args.vvp, str(out), *flags], args.timeout)
        if ret == 0 and marker in log.splitlines():
            results.append({"case": case, "outcome": "PASS"})
        else:
            m = FATAL.search(log)
            results.append({"case": case, "outcome": "FAIL" if ret == 1 and m else "ERROR",
                            "diagnostic": m.group(1) if m else log})
    return results


def default_gate_root():
    return next((p for p in HERE.parents if (p / "patch_gate.py").is_file()
                 and (p / "seed_sweep.py").is_file()), HERE.parent)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--gate-root", type=Path, default=default_gate_root(),
                    help="v2.1 checkout with patch_gate.py, rtl/ and tests/")
    ap.add_argument("--iverilog", default="iverilog")
    ap.add_argument("--vvp", default="vvp")
    ap.add_argument("--ivl-base")
    ap.add_argument("--timeout", type=float, default=10)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        ap.error("timeout must be finite and positive")
    for field in ("iverilog", "vvp"):
        path = shutil.which(getattr(args, field))
        if not path:
            ap.error(f"{field} is required")
        setattr(args, field, str(Path(path).absolute()))
    root = args.gate_root.resolve()
    old_tb = root / "tests/buffer_tb.sv"
    fixed = root / "rtl/fixed.sv"
    if not all(p.is_file() for p in (old_tb, fixed, root / "patch_gate.py", root / "seed_sweep.py")):
        ap.error("--gate-root must point at a v2.1 checkout")
    mutant = HERE / "rtl/reset_priority_mutant.sv"
    new_tb = HERE / "tests/reset_precedence_tb.sv"
    old_cases = [(f"seed_{s}", ["+CASE=scoreboard", f"+SEED={s}"],
                  "PATCH_GATE_PASS scoreboard") for s in range(1, 33)]
    new_cases = [(s, [f"+CASE={s}"], f"RESET_PRECEDENCE_PASS {s}") for s in CASES]
    old_cli = [sys.executable, str(root / "patch_gate.py"), "--json", "--iverilog", args.iverilog,
               "--vvp", args.vvp, "--timeout", str(args.timeout)]
    if args.ivl_base:
        old_cli += ["--ivl-base", args.ivl_base]

    report = {"seed_range": [1, 32], "cycles_per_seed": 256, "variants": {}}
    has_error = False
    with tempfile.TemporaryDirectory(prefix="rtl-reset-precedence-") as folder:
        for name, source in (("reset_priority_mutant", mutant), ("fixed", fixed)):
            ret, log = invoke(old_cli + ["--candidate", str(source)], args.timeout * 6)
            try:
                old_checks = [{"case": t["name"], "outcome": t["result"]}
                              for t in json.loads(log)["runs"][0]["checks"]]
            except (ValueError, KeyError, IndexError, TypeError):
                old_checks = [{"case": "legacy_gate", "outcome": "ERROR", "diagnostic": log}]
            legacy = "PASS" if ret == 0 and len(old_checks) == 5 and all(
                t["outcome"] == "PASS" for t in old_checks) else "FAIL" if ret == 1 else "ERROR"
            if legacy not in ("PASS", "FAIL"):
                has_error = True
            rows = compile_and_check(args, source, old_tb, "buffer_tb", old_cases, Path(folder))
            sweep = [r["outcome"] for r in rows]
            added = compile_and_check(args, source, new_tb, "reset_precedence_tb",
                                      new_cases, Path(folder))
            has_error |= ("ERROR" in sweep or any(c["outcome"] == "ERROR" for c in added))
            report["variants"][name] = {
                "v21_gate": legacy, "v21_checks": old_checks,
                "v21_sweep_passed": sweep.count("PASS"),
                "v21_sweep_completed_cycles": 256 * sweep.count("PASS"),
                "v21_sweep_failures": [r for r in rows if r["outcome"] != "PASS"],
                "new_checks": added,
            }
    report["expected_outcomes_observed"] = not has_error and all(
        row["v21_gate"] == "PASS" and row["v21_sweep_passed"] == 32
        and [r["outcome"] for r in row["new_checks"]] == [("FAIL" if name == "reset_priority_mutant" else "PASS")] * 2
        for name, row in report["variants"].items())
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("Variant                 v2.1 gate   v2.1 seeds   reset stalled   reset with ready")
        for name, row in report["variants"].items():
            left, right = ([c["outcome"] for c in row["new_checks"]] + ["ERROR", "ERROR"])[:2]
            print(f"{name:24}{row['v21_gate']:12}{row['v21_sweep_passed']:2}/32        {left:16}{right}")
        print("Expected behavior:", "PASS" if report["expected_outcomes_observed"] else "FAIL")
    return 2 if has_error else 0 if report["expected_outcomes_observed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
