# Optional TuRTLe task adapter

The official [Silimate TuRTLe benchmark extension](https://github.com/Silimate/turtle/tree/3f37967d1cba8a34748274c5570d46b341642d1b#add-your-benchmark) specifies a task and registry entry. The fork's actual registry at commit `3f37967d1cba8a34748274c5570d46b341642d1b` constructs tasks with `kwargs=args_dict`. The adapter follows this constructor and the fork's `tasks.base.Task` contract. It evaluates **trusted local RTL fixtures** by default in the smoke test; no model endpoint, accelerator, hosted dataset or upstream repo modification is required for this check.

## Reproduce the pinned task-contract smoke test

After [installing Icarus Verilog](../README.md), run from this project's root in a Python environment that has `datasets` (verified with 4.8.5):

```sh
git clone https://github.com/Silimate/turtle.git /tmp/silimate-turtle
git -C /tmp/silimate-turtle checkout 3f37967d1cba8a34748274c5570d46b341642d1b
python3 -m pip install datasets==4.8.5
RTL_PATCH_GATE_ALLOW_SIM=1 python3 integrations/smoke_turtle.py /tmp/silimate-turtle
```

This imports the actual upstream base and constructs this task through the upstream registry's `get_task` method. The harness bypasses unrelated task imports, then validates the prompt/response interface and scores all three bundled RTL fixtures using real Icarus simulation. It confirms two target passes, only one acceptance, one original-bug rejection and one regression rejection. The [captured smoke output](../evidence/turtle-task-smoke.json) shows the pinned commit and counts.

## How to register it in a full TuRTLe checkout

This part is an integration recipe, **not a verified end-to-end TuRTLe CLI/model run**.

1. In your own local checkout, copy `turtle_task.py` from this folder into `turtle/tasks/rtl_patch_gate.py` and put this MVP's root on `PYTHONPATH` so the task can find `patch_gate`.
2. In TuRTLe's `turtle/src/utils/task_updater.py`, add `self.rtl_patch_gate = import_module("tasks.rtl_patch_gate")` in `_load_new_modules()`, and add `"rtl_patch_gate": self.rtl_patch_gate.RTLPatchGate,` to the mapping in `_create_extended_registry()`.
3. Configure the full fork following its own installation/generation guide and select the new task. This task declares `requires_execution=True`; the full evaluator has a separate execution gate. The adapter additionally requires explicit `RTL_PATCH_GATE_ALLOW_SIM=1`.

For model-generated candidates, use an isolated sandbox without secrets or network and with OS resource limits. Icarus executing untrusted RTL is code execution; the CLI timeout alone is not a security boundary. Do not enable execution for arbitrary code on a machine with sensitive access. This adapter adds no model calls or network logic.
