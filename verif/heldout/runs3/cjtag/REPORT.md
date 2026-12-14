# cJTAG, held-out round 3

**Speaks part of it.** The part judged is the two-way OScan1 transport,
including IR and DR scans. The model also performs the complete
[SEGGER short connect](https://kb.segger.com/J-Link_cJTAG_specifics#Short_connect_sequence),
but I could not get the pinned judge to recognise that connect.

## The discrepancy

The probe starts TMSC high, raises TCKC and makes ten changes while it
stays high. It clocks 24 ones, then a zero to enter Idle. While TCKC
is still high it makes **seven** changes for Selection. Then come OAC,
EC and check, respectively 0011, 0001 and 0000 in time order. I take
WriteTMS values low bit first, consistent with the article's 0x1B
example and its stated TAP walk. The test counts high-phase transitions
and checks all rising-edge data and both output enables on the pads.

On that capture the unmodified cjtag decoder continued to print
`FOUR_WIRE` through activation, entered `SHIFT-IR`, printed `None`
and failed with `invalid literal for int() with base 2: '0b0NoneNone'`.
The three complete-capture decoder tests mark only this error as an
expected failure. I ran the decoder as a black box.

For a separate measurement of the part after Selection, the test
assembles a second probe with the seventh toggle replaced by a nop of
equal length. This six-change diagnostic **does not follow the article**
and is never used by the driver. Both captures come straight from Sim.
The test compares every sample starting at the falling edge before OAC,
including the entire activation, turnaround, pauses and scans. They are
identical. The output enables are identical throughout. Only the
diagnostic run gives the following decoder results. No trace was
spliced or edited to present to the judge.

## What ran

| Role | Machine | Instructions | Pads in the test |
| --- | --- | --- | --- |
| Probe | 0 | 31/32 | TCKC 0 by side-set, TMSC 1 bidirectional |
| Scripted target | 1 | 31/32 | TCKC 0 input, TMSC 2 bidirectional |

Each role takes one machine on its own. The test wires pads 1 and 2
together and models a keeper that retains the most recent driven level.
Both driving at once fails the test. The probe shifts TDI into Y, drives
its inverse, drives TMS, releases at the third falling edge and samples
TDO with the rising-edge instruction through the normal input synchroniser.
The host reuses the repository's ordinary JTAG TAP walks for reset,
shift_ir and shift_dr.

The probe reserves the store. The TX stream takes words 0–511, each a
four-bit count minus one followed by up to six TDI/TMS pairs. The RX
stream writes words 512–1023, one group of TDO bits per word. Between
bursts the probe waits with TCKC high. No page changes, lookup, addressed
writes by a machine, PIN_MATCH, or four-line host transfers. The target
uses its FIFOs alone.

**Fastest demonstrated at 40 MHz** was 4 MHz TCKC, five clocks low and
five high, or 1.333 million OScan1 packets/s within a burst. The test
checks all periods in a 3,072-packet burst with TDO held high and the
pause before packet 3,073. With the other machine answering, each
seeded case exchanges 64 packets in four calls at this rate. The first
case also runs with the host behind the model's 5 MHz SPI port. These
are wire rates. Loading and retrieving the store takes extra time.

The target watches the reset pairs, clocks through Idle, waits for
three selection pairs and accepts either final level. It compares all
12 activation bits before answering. It captures nTDI and TMS and plays
a preloaded TDO script, including navigation clocks. At this fixed rate
the synchronised TMS-slot clock rise is seen three ticks later. The
target samples at +4, enables at +5 and releases at +10, exactly at
the TDO rising edge. The test checks these drive intervals. This is a
limited responder for the demonstrated timing and 16–64 packets in
groups of 16. It has no independent register bank or general escape
recovery. It relies on a keeper outside the digital pad model. Arbitrary
external clock timing would need a different responder, with edge-driven
output enable for exact release on an unpredictable edge.

## Decoder results and controls

With seed 11497, sigrok printed four each of `CJTAG_OAC`, `CJTAG_EC`,
`CJTAG_CP` and 64 `OSCAN1` annotations per diagnostic capture. The
hex values from its bitstrings were as follows.

| Case | IR TDI (4 bits) | IR TDO (4 bits) | DR TDI (32 bits) | DR TDO (32 bits) |
| --- | --- | --- | --- | --- |
| 1 | 0x4 | 0x1 | 0x8e45d8d7 | 0x442e13e4 |
| 2 | 0xb | 0x9 | 0xe0b545d1 | 0xad067ef1 |
| 3 | 0x9 | 0x9 | 0x4cb2eeed | 0xe97b150a |

The test compares the whole annotations, including leading zeroes,
order and widths. Removing the inversion in `mov pins, !y` makes the
target receive the complement of every TDI bit on the seven-change
run. On the diagnostic run sigrok then reports IR 0xb and DR 0x71ba2728
in case 1, with TDO unchanged. The original comparison rejects that result.

The longer standard connect calls SetCmdLevel and WriteTAP7Cmd1Param
without specifying their wire encodings. I did not guess them. I found
no missing chip instruction for the short sequence or OScan1, and no
evidence that more chip resources would resolve the decoder discrepancy.
This is a model result only.

## Reproduce

Use pytest, sigrok-cli and an unmodified libsigrokdecode checkout at
`71f451443029322d57376214c330b518efd84f88`. From the repository root run

```sh
export SIGROKDECODE_DIR=/path/to/libsigrokdecode/decoders
PYTHONPATH=sw:sw/tests python3 -m pytest -q -s -rx verif/heldout/runs3/cjtag/test_cjtag.py
```

Result here was 6 passed and 3 expected failures. Both programs also
assembled word for word with the Pico SDK's pioasm. The round's frozen
chip and registration tests passed. Time spent was about 8 minutes
from checkout to final checks, plus about two minutes for startup.
