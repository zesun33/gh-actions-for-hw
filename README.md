# gh-actions-for-hw

<!-- BEGIN GENERATED PROJECT GUIDE -->

## Purpose and first steps

Run hardware checks through reusable GitHub Actions.

**Who it is for:** Repository maintainers adding hardware checks to GitHub CI.

**First task:** Copy the Verilog simulation action usage into a workflow for your RTL and testbench.

**What to expect:** A CI job that executes the selected EDA check and reports failure to GitHub.

**Current scope:** Six composite actions backed by container images. Simulation, synthesis, and physical-design checks have different inputs and prerequisites.

**Start here:** [Workflow usage](README.md#usage).

**Related projects:** [eda-docker-images](https://github.com/zesun33/eda-docker-images), [mcp-verilog](https://github.com/zesun33/mcp-verilog).

[Choose another project](https://github.com/zesun33/personal-projects/blob/main/GETTING_STARTED.md).
<!-- END GENERATED PROJECT GUIDE -->

> Reusable GitHub Actions for hardware CI — the `actions/setup-python` equivalent for RTL-to-GDS flows.

[![CI](https://github.com/zesun33/gh-actions-for-hw/actions/workflows/ci.yml/badge.svg)](https://github.com/zesun33/gh-actions-for-hw/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](./LICENSE)

Six composite actions backed by the published [`zesun33` EDA images](https://github.com/zesun33/eda-docker-images) (`ghcr.io/zesun33/...`), so CI runners pull in seconds instead of building toolchains. Every action is tested by this repo's own `ci.yml`. This checkout defaults to digest-pinned GHCR v0.2.0 images.

| Action | Engine | What it gates |
| :--- | :--- | :--- |
| `verilog-lint` | verible | Style/syntax diagnostics (fails the job) |
| `verilog-simulate` | iverilog + vvp | Testbench pass, `$fatal` triage, hang timeout |
| `yosys-synthesize` | Yosys | Gate mapping with `cells` output |
| `openroad-pnr` | OpenROAD + OpenSTA | Global routing, measured setup WNS and a fresh DEF |
| `cocotb-test` | cocotb + icarus | Python regression with JUnit `results.xml` gate |
| `spice-simulate` | ngspice | Batch transient/OP simulation |

## Usage

```yaml
jobs:
  hw:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Lint
        uses: zesun33/gh-actions-for-hw/verilog-lint@v1
        with:
          files: rtl/counter.v

      - name: Simulate
        uses: zesun33/gh-actions-for-hw/verilog-simulate@v1
        with:
          files: rtl/counter.v tb/counter_tb.v
          top-module: counter_tb

      - name: Synthesize
        id: synth
        uses: zesun33/gh-actions-for-hw/yosys-synthesize@v1
        with:
          files: rtl/counter.v
          top-module: counter
          target: liberty
          liberty-file: pdk/NangateOpenCellLibrary_typical.lib
          output-netlist: counter_gate.v

      - name: Place and route
        id: pnr
        uses: ./openroad-pnr  # local checkout with explicit clock support
        with:
          netlist: counter_gate.v
          clock-port: clk
          clock-period-ns: "2.0"
          top-module: counter
          tech-lef: pdk/NangateOpenCellLibrary.tech.lef
          macro-lef: pdk/NangateOpenCellLibrary.macro.lef
          liberty-file: pdk/NangateOpenCellLibrary_typical.lib
```

## Checking P&R in this checkout

Give `openroad-pnr` exactly one of `clock-port` (simple input name, default period 2 ns) or `sdc-file` (trusted Tcl). Older releases may still infer the first input. Use this checkout for the explicit clock contract. The action requires Python 3 and Docker. The local regression also accepts `CONTAINER_ENGINE=podman`.

```bash
python3 -B cocotb-test/test_regression.py -v
python3 -B openroad-pnr/test_run.py -v
NANGATE45_DIR=../mcp-openroad/platforms/nangate45 python3 -B openroad-pnr/test_run.py -v
```

The last command runs Yosys and OpenROAD with the Nangate45 fixtures. It checks both clock forms and rejects missing clocks, unconstrained paths and a 0.01 ns target. A successful result requires a constrained max path, no setup violation, a parseable finite WNS and a nonempty DEF written by this invocation. Failure preserves any prior DEF and emits no result outputs. Consume `steps.pnr.outputs.def-file` only on success.

The flow uses metal2/metal3, global routing, an ideal clock and placement-based wire estimates. A WNS of zero means no negative slack on the analyzed setup paths. It gives no guarantee of full constraint coverage, hold closure, detailed routing, DRC or signoff.

## Notes and limits

- **All file inputs must live inside the workspace.** Only `github.workspace` is mounted into the containers; absolute host paths such as `/tmp/x.lib` are unreachable from the tools. Download PDK data into the workspace (e.g. `pdk/`) first.

- **P&R needs liberty-mapped netlists.** Generic (operator-expression) netlists are unreadable to OpenROAD; synthesize with `target: liberty` first. The action fails loudly (missing DEF) instead of reporting vacuous success.
- **PDK files are caller-supplied.** The actions ship no foundry data; [`mcp-openroad/platforms`](https://github.com/zesun33/mcp-openroad/tree/main/platforms) hosts the Nangate45 set this repo's CI pins for self-tests.
- **Cocotb execution** must exit successfully and produce a fresh JUnit report with at least one executed test and no failures or errors. The workspace `results.xml` and `tests` output update only on success. CI runs the intentional DFF failure separately after the passing regression.
- **Cocotb Verilator path** needs Verilator ≥ 5.036 in the image; default `simulator: icarus` works everywhere.
- **Artifacts stay in the workspace** (`sim_build/`, `*.def`, `*.vcd`, `rc_out.txt`): gitignore them or upload via `actions/upload-artifact`.
- Pin to a release tag (`@v1`) in production; `@main` tracks development.

## License

Apache-2.0 © 2026 Md Zesun Ahmed Mia
