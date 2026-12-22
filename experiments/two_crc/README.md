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

Stage variant `two-rim` for the pin repair or `two` for the original route with the [C2 layout instructions](../design3/layout).
The branch workflow starts only for a commit prefixed `[guides two-crc]`.
The ordinary route and hold jobs archive their evidence separately.
Match each held route to the ordinary archive with the same density and
source. Check actual initial densities and all three corners. Never
substitute an ordinary route for its hold result.
