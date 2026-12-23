# Repeat the receive sweep

> **E1 rehearsal · Do not merge.** Repeat the sweep on the reviewed E1 route. Use the [E1 physical record](../../docs/adopting-e1.md#physical-record) to identify the source. Only the RTL control works before layout.

Use a fresh work directory and the [timed simulation environment](../../docs/final-chip.md).
The bench uses Python 3, a C++ compiler, Verilator and the same Icarus,
cocotb, OpenSTA and PDK as the pin tests. Keep Python assertions enabled.

Run the block below once per layout, starting in the repository root.
Set `work` to the same absolute directory for both. Use `layout=main` with
the submitted netlist and its own source. Use `layout=A` with the
[second route and corresponding staged source](../../flow/reports/slow-inputs-50136308829.md#which-candidate-was-simulated).
Set `source_dir` to the corresponding absolute RTL directory. Export
`REF` (PDK libs.ref), `NL` (netlist) and `SUB` (directory containing just
one matching nominal SPEF). Verify their digests against the report
before starting. Use the same software and bench checkout for both.

```bash
set -eo pipefail
bench=$PWD/verif/phase
runner=$PWD/verif/final
export PYTHONPATH=$PWD/sw:$runner
bash "$bench/build.sh" "$source_dir" "$work/$layout"
python3 "$bench/control.py" "$work/$layout/chip.so"
for corner in slow fast; do
    (
        mkdir "$work/$layout-$corner"
        cd "$work/$layout-$corner"
        export CORNER=$corner
        sta -no_init -exit "$runner/sta.tcl" >sta.log
        RESET_PATHS=1 sta -no_init -exit "$runner/sta.tcl" >reset.log
        bash "$runner/sim.sh" "$corner" rx_capture
    )
done
python3 "$bench/sweep.py" "$work" "$layout"
python3 "$bench/persistence.py" "$work" "$layout"
python3 "$bench/faults.py" "$work" "$layout"
for corner in slow fast; do
    (
        export CAPTURE=$work/$layout-$corner
        mkdir "$CAPTURE-direct"
        cd "$CAPTURE-direct"
        cp "$CAPTURE"/{sta.log,reset.log,raw.sdf} .
        bash "$runner/sim.sh" "$corner" rx_direct
    )
done
```

Finally set `run` to the numeric build ID and combine the two layouts.

```bash
python3 "$bench/report.py" "$work" "$work/report" "$run"
```

The direct tests require the capture file, identical annotated netlist
and SDF, and the sweep table for that layout. The report checks every
phase and skew for overlaps and gaps and requires both simulations at
each corner to finish. It checks wire writes and cell readback, retains
the two observations bracketing each capture threshold, and compares
every selected pin transaction with the replay. Bypass has a different
path, so the pin table gives just the direct observations for those rows.
A mismatch stops the report after writing the tables for diagnosis.
Inspect the actual transaction verdicts even when the tables agree.

The [worked example](../../flow/reports/receive-phase-50136308829.md)
defines the transactions, phase origin, retry rules, limits and USB
program experiment. The scripts expect these two design variants and
pin assignments. Recheck the resolved registers, programs, source and
clocks if the design changes.
