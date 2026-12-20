# RTL Patch Gate

**On this branch:** [Reset-precedence regression](rtl-patch-two-track/README.md). A deliberately wrong patch passed all 32 seed runs but failed both directed tests with reset asserted during traffic. Start there for the results and the one-command reproducer.
**An RTL patch should fix the reported failure without breaking behavior that already worked.** This small proof of concept runs that check against three versions of a one-entry, ready/valid buffer. It invokes real SystemVerilog simulation through Icarus Verilog; it is not a canned or Python-only simulation.

## Verified: 32-seed scoreboard sweep

On Icarus Verilog 12.0, the corrected patch passed **32/32 deterministic seeds (1–32), completing 8,192 scoreboard cycles** at 256 per seed. The baseline and target-only patch each failed all 32 seeds with zero simulator errors. Failures stop at the first mismatch; the rejected variants did **not** each complete 8,192 cycles. This measures simulation coverage, not formal correctness.

```sh
python3 seed_sweep.py
python3 seed_sweep.py --json > seed-sweep.json
```

See the [captured per-seed report](evidence/seed-sweep-report.json). Use `--seed-start` and `--seed-count` to reproduce a seed range. The sweep exits 0 when the expected reject/reject/accept pattern holds on all seeds, 1 for an unexpected functional result, and 2 for tool/setup errors. The original single-seed demo remains available below.

## See the result in 30 seconds

Open [the generated HTML demo](evidence/demo.html) locally in a browser (no install required). It shows real timestamped Icarus samples for the dropped beat and the corrupted stalled beat. [JSON evidence](evidence/report.json) includes the raw samples and all five verdicts.

## Run in under a minute

Requirements: Python 3.9+ and Icarus Verilog (`iverilog` and `vvp` on PATH). No Python packages or API keys. On Debian/Ubuntu/WSL run `sudo apt install iverilog`; on macOS with Homebrew, `brew install icarus-verilog`. For Windows, WSL is the simplest path. Open a terminal in this folder:

```sh
python3 patch_gate.py
python3 patch_gate.py --json > report.json
python3 patch_gate.py --variant naive        # expected exit: 1
python3 patch_gate.py --candidate rtl/fixed.sv  # expected exit: 0
```

Without flags, the demo returns 0 when it observes the expected reject/reject/accept pattern. For a single candidate: 0 = accepted by this suite, 1 = functional rejection, 2 = setup/compile/simulator error. Paths for custom Icarus installs can be set with `--iverilog`, `--vvp`, and `--ivl-base`. Use `--seed` for the scoreboard and `--timeout` (seconds) for each subprocess.

## Verified on Icarus Verilog 12.0, default seed 17

| RTL | Simultaneous dequeue/enqueue | Hold under backpressure | Ordered drain | Reset flush | 256-cycle scoreboard | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline | Fail | Pass | Pass | Pass | Fail | Reject: bug remains |
| Naïve patch | **Pass** | **Fail** | Pass | Pass | Fail | Reject: regression |
| Corrected patch | Pass | Pass | Pass | Pass | Pass | Accept |

The baseline silently drops accepted beat B when beat A leaves on the same edge. The naïve patch keeps B during the original reproducer, but it writes input data even when no handshake took place. During a stall, an unaccepted B therefore overwrites buffered A (expected `0x3a`, observed `0xc5`). The corrected patch writes only on `in_valid && in_ready` and preserves occupancy when push and pop coincide.

The gate reports the targeted failure separately from regressions. Each scenario runs with a fresh simulator process. The scoreboard uses a fixed-seed producer/sink schedule and checks the buffer against a one-entry reference model each cycle. The producer respects backpressure by holding a blocked beat stable.

## How this relates to Silimate

Silimate's public [TuRTLe](https://github.com/Silimate/turtle) fork evaluates LLM-generated RTL using simulation and synthesis tooling. This companion experiment asks whether an RTL **repair** preserves behavior. The optional adapter was smoke-tested against the fork's real task base and registry constructor at the pinned commit: 3 candidates, 2 passed the targeted reproducer, only 1 was accepted. The full model/CLI pipeline was not run. See [adapter and verification notes](integrations/README.md). This is not a report of a bug in TuRTLe or Silimate's product.

The bundled fixture is deliberately small and original. The result is not a claim about Silimate’s internal tools or customer designs, a proof of correctness, a PPA/timing check, or a benchmark of any LLM. Use a separate sandbox for RTL from untrusted sources; timeouts and temporary build directories are not a security boundary.

## CI and evidence generation

The included GitHub Actions workflow installs Icarus, runs the tests, checks the actual traces and publishes HTML/JSON as workflow artifacts after a repository owner pushes the code. Its same commands were verified locally; it has not run on GitHub.

```sh
python3 patch_gate.py --json > /tmp/rtl-report.json
python3 build_evidence.py /tmp/rtl-report.json /tmp/rtl-demo.html
python3 -m unittest discover -s tests -v
```

## Files

- `patch_gate.py`: compiles, runs, and scores the five checks; supports JSON and candidate exit codes.
- `rtl/`: baseline, target-only repair, and regression-safe repair.
- `tests/buffer_tb.sv`: reproducer, regressions and scoreboard.
- `example-output.txt`: captured output from the verified demo.
- `example-report.json`: machine-readable output from the same run.
- `build_evidence.py` and `evidence/`: renderable trace, simulated report, and captured adapter check.
- `integrations/`: optional TuRTLe task and pinned task-contract smoke test.
