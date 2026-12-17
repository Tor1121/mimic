# Non-blind second attempts

These programs and host drivers were written with knowledge of the first
results. The [summary](../../../docs/held-out-3.md#second-attempts-with-knowledge-of-the-first-results)
keeps them outside the blind totals. The verdicts still refer to the
documents named by the rounds. A different wire format, selection count
or glyph can work with the judge while leaving the original gap open.

* [AUD](aud/REPORT.md) preempts a branch trace with a new header.
* [LPC](lpc/REPORT.md) adds memory cycles to the I/O target.
* [Z80](z80/REPORT.md) samples /WAIT and extends whole T states.
* [IRMP](ir_irmp/REPORT.md) is the earlier second attempt, rerun here.
* [Caliper](caliper/REPORT.md) translates readings between two formats.
* [cJTAG](cjtag/REPORT.md) counts selection changes by reading the pad back.
* [LFAST](lfast/REPORT.md) sends data on channel A using the round's sender.
* [Seven segments](seven_segment/REPORT.md) changes two store entries.

## Supplied manuals and the XY2-100 stop

The original links in [round one](../specs.tsv) and [round two](../specs2.tsv)
returned HTTP 403 for four protocols. Supplied copies covered the
SH7058 manual (Rev. 3.00, AUD chapter), LPC 1.1 (251289-001),
the Z80 manual (UM008005-0205) and the following registered document.

| Protocol | Document | Registered host |
| --- | --- | --- |
| xy2-100 | ScannerMAX Mach-DSP User's Manual, pages 12–14 | manualshive.com |

**XY2-100 · non-blind second attempt, skipped.** Neither attachment
defines the parity bit checked by the decoder. MACH-DSP-9021, p. 13,
describes 19 bits in 20 clocks and explicitly says “parity is not used
by this protocol”. Technical bulletin AN00006 explains how to convert
the Lightning II interface from XY2-100 to GSBus. It gives no parity
rule. Work stopped there, with no guessed bit, program or decoder run.

## Reproduce from the repository root

Use sigrok-cli with `SIGROKDECODE_DIR` pointing to the decoders in a
clean libsigrokdecode checkout at
`71f451443029322d57376214c330b518efd84f88` and `LD_LIBRARY_PATH`
including libirmp built from that checkout. The software suite uses the
packaged decoders separately. Run each original file in its own process
because they all import a local module named `driver`.

```sh
set -e
make -C verif/replay
export PYTHONPATH=.:sw:sw/tests:verif/replay PYTHONDONTWRITEBYTECODE=1
export IR_IRMP_40MHZ=1
for run in runs/aud runs/ir_irmp runs/lpc runs2/z80 \
           runs3/caliper runs3/cjtag runs3/lfast runs3/seven_segment
do
    python3 -m pytest -q -p recorder verif/heldout/"$run"/test_*.py
done
REPLAY_LOG="$(mktemp)"
export REPLAY_LOG
python3 -m pytest -q -p recorder verif/heldout/second
diff -u verif/heldout/second/replay.tsv "$REPLAY_LOG"
```

The unchanged round-three tests still have three expected failures each
for caliper and cJTAG. The new tests call their original generators,
wire checks and decoder comparisons where applicable, and check the
deliberately broken programs. [replay.tsv](replay.tsv) records the
second attempts only. Each line gives a test, model count, clock count
and agreement with Verilog. The last column concerns the replay alone.
