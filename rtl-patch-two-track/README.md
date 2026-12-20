# Reset-precedence regression

**An RTL candidate passed all 5 existing checks and 8,192 scored cycles, yet canceled reset when an upstream beat was pending.** Two directed reset checks detect it. This is a deliberate functional mutant of our toy buffer, not a reported bug in Silimate software.

| Candidate | v2.1 gate | v2.1 seeds 1–32 | Reset + stalled sink | Reset + ready sink |
|---|---:|---:|---:|---:|
| Reset-gating mutant | 5/5 pass | 32/32 pass | Fail: retained old beat `0x3a` | Fail: latched pending beat `0xc5` |
| Corrected reference | 5/5 pass | 32/32 pass | Pass | Pass |

## Reproduce

Use Python 3.9+ and Icarus Verilog (`iverilog` and `vvp` on PATH). From the repository root, point Python at this folder's runner:

```sh
python3 rtl-patch-two-track/run.py
python3 rtl-patch-two-track/run.py --json
```

The runner discovers the enclosing v2.1 checkout; if this folder is outside it, pass `--gate-root /path/to/v2.1`. The legacy gate invocation and all 32 scoreboard runs use the unchanged v2.1 testbench. Exit codes: 0 = expected paired outcomes, 1 = unexpected functional result, 2 = compile/simulation error. The checked-in [JSON report](evidence/report.json) was captured on Icarus Verilog 12.0.

## Why the older checks missed it

The existing directed reset holds `in_valid=0` at the reset edge, and the seeded scoreboard never asserts midstream reset. A mutation that only clears state when `!rst_n && !in_valid` therefore survives both. Each added case first fills the buffer, then asserts reset while a second beat is pending. The test samples after the rising edge, checks that no stale beat emerges on release, and checks that a fresh beat can still be accepted and drained. It never asserts a meaningful value for `out_data` while `out_valid=0`.

This extends the repair-acceptance idea prompted by the public [TuRTLe](https://github.com/Silimate/turtle) RTL evaluation work: more seeds cannot cover a class of events the stimulus never enables. The experiment is standalone; it neither measures an LLM nor establishes comprehensive RTL correctness.

## Where this fits

Silimate's [SMDB release note](https://www.silimate.com/blog/2025-year-end-review) describes its root-cause debugger. This branch focuses on the next question: what did the proposed repair break? For the earlier triage step, see the companion [trace localizer](https://github.com/teambugbusters00/RTL--ROOTE-CAUSE-LOCALIZER-ISSUE). Neither project uses Silimate code or data.
