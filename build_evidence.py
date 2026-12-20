#!/usr/bin/env python3
"""Render a self-contained HTML walkthrough from the simulator's JSON report."""
from __future__ import annotations
import argparse
from html import escape
import json
from pathlib import Path


def render(report):
    runs = {run["variant"]: run for run in report["runs"]}
    if set(runs) != {"baseline", "naive", "fixed"} or not report.get("expected_outcomes_observed"):
        raise ValueError("Need the successful three-way simulator demo report")
    check = {name: {case["name"]: case for case in run["checks"]} for name, run in runs.items()}

    def values(name, case):
        return check[name][case]["trace"]

    a, b = values("naive", "hold")
    wrong = values("baseline", "rollover")[-1]
    good = values("fixed", "hold")[-1]
    if (a["out_data"], b["out_data"], good["out_data"], wrong["out_valid"]) != ("3a","c5","3a","0"):
        raise ValueError("Simulation did not reproduce the cited examples")

    def tile(variant, case, title, note):
        current = check[variant][case]
        rows = "".join(
            "<tr>" + "".join(f"<td>{escape(str(row[key]))}</td>" for key in (
                "time_ns", "in_valid", "in_data", "in_ready", "out_valid", "out_data", "out_ready"))
            + "</tr>" for row in current["trace"]
        )
        return (f'<section><p class="chip {current["result"].lower()}">{current["result"]} · {title}</p>'
                f'<p>{note}</p><div class="scroll"><table><thead><tr><th>ns<th>in valid<th>in data (hex)'
                f'<th>in ready<th>out valid<th>out data (hex)<th>out ready</thead>'
                f'<tbody>{rows}</tbody></table></div></section>')

    cards = tile("baseline", "rollover", "Original bug",
                 "The buffer accepts B while sending A. On the next cycle out_valid drops to 0: B was lost.")
    cards += tile("naive", "hold", "A patch that only passes the reproducer",
                  "The naïve patch passes rollover. Here both ready signals remain 0, yet the buffered output changes from A to B.")
    cards += tile("fixed", "hold", "A repair that preserves behavior",
                  "Under the same stall, the corrected patch holds A. It also passes rollover and the other regression checks.")
    scores = "".join(f'<li>{escape(name.title())} <strong>{sum(c["result"] == "PASS" for c in runs[name]["checks"])}/5</strong></li>'
                     for name in ("baseline", "naive", "fixed"))
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>RTL Patch Gate · simulation evidence</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#101521;color:#e5edf7;font:16px/1.5 system-ui,sans-serif}}
main{{max-width:830px;margin:auto;padding:32px 18px}}h1{{margin:4px 0;font-size:2.5rem;line-height:1.1}}
.kicker{{font-weight:700;letter-spacing:.09em;color:#7fd5eb}}p{{margin:10px 0 16px}}
ul{{display:flex;flex-wrap:wrap;gap:13px;list-style:none;padding:0}}
li,section{{padding:13px 17px;background:#192233;border:1px solid #33415b;border-radius:14px}}
section{{margin:14px 0}}.chip{{font-weight:750;margin:0 0 6px}}.fail{{color:#ffac9b}}.pass{{color:#86e6b6}}
.scroll{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;min-width:530px}}
td,th{{padding:8px;text-align:left;border-top:1px solid #33415b}}td{{font-family:ui-monospace,monospace}}
code{{color:#bde4ff}}footer{{color:#bac8dc;font-size:.92rem;margin-top:18px}}
</style>
<main><div class="kicker">30-SECOND DEMO · REAL ICARUS VERILOG OUTPUT</div>
<h1>Fix the bug. Keep the behavior.</h1><p>Three RTL candidates. One targeted reproducer and four regression checks.</p>
<ul>{scores}</ul>{cards}
<footer>Data generated from the standalone fixture at seed {int(report["seed"])}. Reproduce with <code>python3 patch_gate.py --json</code>. The snapshots show simulator samples one nanosecond after the falling edge; they are not a timing-signoff waveform.</footer>
</main></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(render(json.loads(args.input.read_text(encoding="utf-8"))), encoding="utf-8")


if __name__ == "__main__":
    main()
