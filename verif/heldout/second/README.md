# Non-blind second attempts

These programs and host drivers were written with knowledge of the first
results. The [summary](../../../docs/held-out-3.md#second-attempts-with-knowledge-of-the-first-results)
keeps them outside the blind totals. The verdicts still refer to the
documents named by the rounds. A different wire format, selection count
or glyph can work with the judge while leaving the original gap open.

* [IRMP](ir_irmp/REPORT.md) is the earlier second attempt, rerun here.
* [Caliper](caliper/REPORT.md) translates readings between two formats.
* [cJTAG](cjtag/REPORT.md) counts selection changes by reading the pad back.
* [LFAST](lfast/REPORT.md) sends data on channel A using the round's sender.
* [Seven segments](seven_segment/REPORT.md) changes two store entries.

## Skipped second attempts

The proxy refused each of these registered URLs twice with HTTP 403.
No program or test result is claimed for these rows.

| Protocol | Document | Registered host |
| --- | --- | --- |
| aud | SH7058 F-ZTAT Hardware Manual, Rev. 3.00, AUD section | www.renesas.com |
| lpc | Low Pin Count Interface Specification 1.1, 251289-001 | archive.org |
| xy2-100 | ScannerMAX Mach-DSP User's Manual, pages 12–14 | manualshive.com |
| z80 | Z80 Family CPU User Manual, UM008005-0205 | archive.air.cit.tum.de |

The exact addresses are in [round one](../specs.tsv) and [round two](../specs2.tsv).
The LPC clock and Z80 pad limits on the summary page follow directly
from the original results, without a new measurement.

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
for run in runs/ir_irmp runs3/caliper runs3/cjtag runs3/lfast runs3/seven_segment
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
