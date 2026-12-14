# Sony SIRC (ir_sirc)

**Speaks it.** The unmodified sigrok decoder recovered all three seeded
messages, one each of 12, 15 and 20 bits, and a held-key repeat. It
reported no command from the program with a shortened start burst.
The source for timing and field order was the
[SB-Projects SIRC article](https://www.sbprojects.net/knowledge/ir/sirc.php).

## What runs on the chip

| Machine | Program | Words | Pads | Divider at 40 MHz |
| --- | --- | ---: | --- | ---: |
| 0 | ir_sirc_tx | 22/32 | 12 LED drive, 13 envelope | 250 |
| 1 | ir_sirc_rx | 19/32 | 9 demodulated input | 2000 |

Transmission alone takes one machine. Both programs use ordinary PIO
instructions. TX uses PULL, OUT, SET, JMP, MOV and NOP. RX uses JMP, SET,
MOV, WAIT, IN and PUSH, plus Mimic's stall watchdog. Neither uses the
store, lookups, addressed store writes, PIN_MATCH or the four host data
lines. The two assemblers, mimic.asm and pioasm, agreed on all 41 words.

**Rate shown at 40 MHz.** Each carrier period is 250 clocks on and 750
off, giving 40 kHz at 25% duty. A 600 µs unit is 24 periods. The start
has 96 periods, a zero has 24 and a one has 48. Each data burst follows
600 µs of darkness. Including that space, the shortest bit takes 1.2 ms
(833⅓ bits/s locally). Queued frames start 1,800,000 clocks apart, or
45 ms, giving 22.22 frames/s and up to 444.44 payload bits/s for 20 bits.

The host supplies one FIFO word per frame. The low six bits encode the
final silence. Above them come the seven command bits, five or eight
address bits, the optional eight extended bits, and a single 1 to mark
the end. OUT shifts right. Once that 1 leaves the OSR, nothing remains
and the machine enters the silence loop. For N bits containing K ones,
the time through the last burst is 4 + 2N + K units. The driver subtracts
this from 75 and allows for the loop's extra iteration and one unit of
setup. To hold a key, keep queuing the same word. An empty FIFO leaves
both pins low and delays the next start.

## Evidence

The test sends pad 13 directly from mimic.sim.Sim to sigrok-cli, one
sample per chip clock, with `ir_sirc:ir=0:polarity=active-high` and
`ir_sirc=fields:warnings`. Pad 13 stays high throughout a burst. Pad 12
carries the actual pulses. The test independently constructs the expected
levels from the fields and compares **both** pads at every clock, including
the gap to the next frame.

With seed `0x51AC3`, the field text returned by sw/tests/sigrok.py was
as follows, grouped by frame. There were no warnings.

```text
Start  Command: 0x50  Address: 0x0A
Start  Command: 0x65  Address: 0xC8
Start  Command: 0x4F  Address: 0x03  Extended: 0x74
Start  Command: 0x4F  Address: 0x03  Extended: 0x74
```

A separate run covered the shortest and longest trains, the longest
15-bit train, and the article's example.

```text
Start  Command: 0x00  Address: 0x00
Start  Command: 0x7F  Address: 0x1F  Extended: 0xFF
Start  Command: 0x7F  Address: 0xFF
Start  Command: 0x13  Address: 0x01
```

For the negative control the test reassembles TX with `set x, 1` in
place of `set x, 3`. The start of the article's example measures 1.2 ms
instead of 2.4 ms. Sigrok returned `[]` and RX delivered no frame.

## Receiving and limits

SIRC has no reply on the wire. I also tried the receiving end, feeding
pad 13 back to input 9. RX checks for a continuous leader at 100 µs
intervals and samples each data pulse 900 µs after its rise. A marker
shifted into the ISR before the bits preserves length even for all zeros.
After 12 or 15 bits the watchdog waits 256 ticks (12.8 ms) for another
rise. An independent input test checks the FIFO is still empty at 10 ms
and the frame is available by 14 ms. After bit 20 RX finishes immediately,
since an all-ones frame leaves only 6.6 ms until the next start.

No chip addition was needed. This is a digital test. A physical link
would need an LED driver and a demodulating IR receiver with the chosen
polarity. Optical range, noise tolerance and real remotes were untested.
RX distinguishes pulse widths at a threshold and does not validate every
timing limit. The host must drain its four-word FIFO or new frames drop.

## Reproduce

Use sigrok-cli (here 0.7.2) with SIGROKDECODE_DIR pointing at the
`decoders` directory of libsigrokdecode commit
`71f451443029322d57376214c330b518efd84f88`. From the repository root run

```sh
testfile=verif/heldout/runs3/ir_sirc/test_ir_sirc.py
python3 -m pytest -qs "$testfile"
SIRC_FULL_CLOCK=1 python3 -m pytest -qs "$testfile" -k seeded
```

The quick run uses a 160 kHz model clock, dividers 1 and 8, preserving
all wire timings. The second command runs the seeded sequence at the full
40 MHz. For Verilog replay, build `verif/replay` per its README and run
pytest with `PYTHONPATH=verif/replay:sw` and `-p recorder`.

The four quick tests passed with 76,992 clocks replayed on the Verilog.
The seeded test also passed at 40 MHz with the same decoded fields.
Both runs agreed with the Verilog on pad values, output enables and host
reads. The ten checks in `sw/tests/test_heldout_3.py` passed as well.

Time spent was approximately ten minutes including workspace startup,
obtaining the pinned decoder, implementation, tests and replay.
