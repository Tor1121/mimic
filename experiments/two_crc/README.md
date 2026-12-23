# Two live checks

See [the notebook](../../docs/two-crc.md) for measured results.
Start at the experiment checkout with a fresh work directory, full
history, Python 3.11 or newer, pytest and the same HDL tools as C2.

```sh
set -eu
work=$(mktemp -d)
lab="$PWD/experiments/two_crc"
for variant in c2 two; do
    chip="$work/$variant"
    python3 -B experiments/design3/stage.py --variant "$variant" "$chip"
    make -C "$chip/verif/replay"
    export PYTHONPATH="$PWD/experiments/design3/overlap:$PWD:$chip/sw:$chip/sw/tests:$chip/verif/replay"
    export REPLAY_SIM="$chip/verif/replay/obj_dir/Vreplay_top"
    export REPLAY_LOG="$work/$variant.tsv"
    python3 -B -m pytest -qx -s -p recorder "$lab/check_live.py"
done
python3 -B -m pytest -qx -s -p recorder "$lab/check_off.py" "$lab/check_damage.py"
python3 -B "$lab/prove.py"
```

Each live row prints the OUT start clock, DATA0 final J clock, stored
Ethernet verdict and ACK presence. Times are relative to the first
input sample after setup. The test checks every ACK sample and the
enable interval including the leading J. Both payloads must be recovered
even if a CRC fails. A wrong token must receive no response. A clean
USB-only transaction on C2 must succeed. The C2 comparison asserts the
observed failure at every overlap, so a new successful one-unit program
would invalidate this result.

This is a one-shot digital job with the endpoint already configured,
nominal full-speed USB, fixed gap, DATA0 and a fixed payload size. It
does not establish enumeration, recovery after malformed signals, USB
frequency tolerance or operation of physical transceivers. After arming,
the host waits through both receptions before reading either buffer.
Use a fresh setup per transaction.

## Register interface

Program the two shared profiles as usual. Write a four-bit machine
mask to 0x63 with both units idle and no simultaneous enable command.
Use `host.crc_route(mask)` for checked writeback. A one routes that
machine's controls and send operation to the auxiliary unit. Each
unit takes shifts only from its owner. Input pins 24/25 remain the
primary verdict and send bit. The auxiliary pair is 28/29. Read
auxiliary controls in bits 18–16 of 0x63 and the saved remainder at
0x64. Both addresses read zero with the mask clear. Release enable
before returning to mask zero.

## Physical runs

Stage `two-dev4` with [the C2 layout tools](../design3/layout).
The two older variants reproduce source for inspecting rc1 archives only.
The new variant includes the pin repair and uses LibreLane 3.1.0.dev4
with its selected PDK. Keep the supplied macro LEF throughout.

```sh
lab=experiments/design3/layout
bash "$lab/build.sh" trial tools3 50 two-dev4
bash "$lab/grid.sh" trial
python3 -B "$lab/collect.py" trial
python3 -B experiments/two_crc/dev4/verify.py trial > trial/evidence/dev4.json
```

New dev4 layouts set `CTS_APPLY_NDR="none"` and retain 50 overflow
iterations. The build script records the override alongside the density
in the merged configuration. The restarted 50% pilot and its hold pass
use the same default as the other densities. The original `half` pilot
failed and cannot supply a hold pass. If final timing regresses, use
`DEV4_CLOCK=half5` for the retry at that density.
This restores the default rule and sets `GRT_OVERFLOW_ITERS=5`. Use the
same profile when restoring an archive or preparing a hold pass.

After CTS, `Mimic.CheckClockGates` checks all 40 gate clocks back to
the primary input. It can restore one lost gate clock when exactly one
of the ten four-gate leaves has a vacancy. It verifies every original
connection after writing the netlist. A failed provisional route or
sizing pass leaves its temporary files under the repair step for replay.

Read `clock_report` in `dev4.json` for the actual settings and signed
setup and hold skew alongside both slacks at all three extracted corners.
Compare overflow only with identical clock and iteration settings on
every design including the control. Use matched placement and pass
when attributing timing changes to the rule.

Treat the raw Magic overlap count as a warning on dev4. Every route
must pass `verif/layout/macro_supply.py overlaps` using its own extraction
feedback, DEF and verified map. The receipt preserves the count and
binds those inputs to the timed layout. The independent precheck must
pass all ten cases on both the ordinary and held layouts.

For the hold pass, use `install_pdk.sh "$PDK_ROOT" two-dev4` in the
archive workflow. Use a fresh directory. Both passes verify the image,
expanded PDK and step identities. The workflow requires an explicit
release commit after the pilot checks succeed. Keep ordinary and held
archives separate. Match the source, version, initial density, timing
views and all three corners before using a held result. See the notebook
for the current release decision.
