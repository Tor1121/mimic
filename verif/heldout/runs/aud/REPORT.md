# AUD (sigrok decoder `aud`) on Mimic: report of the run

Started: 2026-12-10 15:00:42 UTC (first command, `date -u`).

## Verdict claimed: Speaks it

For branch trace mode, which is the whole of what sigrok's `aud` decoder
reads (its own description says it supports that mode only). sigrok-cli
with the decoders at 71f4514, unmodified, read the pads of the reference
model and reported exactly the destination addresses that were sent, for
three contents of 40 addresses each drawn from seeds 1, 2 and 3, at an
AUDCK of 20 MHz from a 40 MHz chip clock; six programs made wrong on
purpose were not accepted.

Two things a reader should weigh before agreeing with that word:

1. The manual's AUD has a second mode, RAM monitor (section 20.4). No
   decoder judges it. I wrote both of its sides and they pass tests against
   my own reading of the manual, but that is not the verdict's kind of
   evidence, and my reading had to fill gaps (below). If the row is meant
   as "the AUD interface of the manual" and not "what the decoder reads",
   the strict word is **Speaks part of it**: branch trace judged, RAM
   monitor unjudged.
2. The sender never produces the case of figure 20.3 (an address output cut
   short because the next branch came during it). It queues branches and
   finishes each address. That is a legal stream (a microcontroller whose
   branches are far enough apart sends the same), but it is a part of
   section 20.3 the sender does not do. The listener does understand it.

## What was built

All in `aud.pio`; host side in `driver.py`; 36 tests in `test_aud.py`, all
passing (`cd sw && python3 -m pytest -q ../verif/heldout/runs/aud/test_aud.py`
with the two environment variables of ORGANISER.md). Nothing in `src/`,
`model.py`, `isa.py` or `asm.py` was touched (`sw/tests/test_heldout.py`
still passes). I ran the decoder and did not read its source.

| Program | Role | Instructions | Machine |
| --- | --- | --- | --- |
| `aud_tx` | branch trace, the pins: AUDCK, AUDSYNC, AUDATA3-0 | 22 | 1 |
| `aud_cmp` | compares an address with the one before, picks 4/8/16/32 bits | 30 | 1 |
| `aud_dup` | hands `aud_cmp` each address three times | 7 | 1 |
| `aud_rx` | branch trace, the listening end (a second chip in the tests) | 31 (2 are never reached, they hold two tables in place) | 1 |
| `aud_mon` | RAM monitor, the tool that asks | 19 | 1 |
| `aud_ram_in`, `aud_ram_out` | RAM monitor, the side that answers | 28 + 20 | 2 |

The judged configuration is `AudTrace`: three machines joined by FIFO
links, 59 instructions. The host writes 32-bit destination addresses into
machine 0 and nothing else; the comparison with the previous address
(first one against H'00000000), the choice of header and the wire are done
in the chip. `AudTx` is `aud_tx` alone on one machine (22 instructions),
with the comparison done by the host; it is tested with the same three
contents.

How `aud_tx` keeps the clock: every instruction is half an AUDCK cycle and
carries AUDCK's level in its side-set, so AUDCK never stretches. A frame
starts only when both of its FIFO words are present (`mov y, status` with
STATUS_N = 2). The tests check that AUDCK has a constant period from its
first fall to the end of the recording, and that AUDATA and AUDSYNC change
only where AUDCK falls.

## Rates shown (40 MHz chip clock)

| What | Rate | Where |
| --- | --- | --- |
| Sending, branch trace | AUDCK 20 MHz: a 4-bit unit every 2 clocks. Also 10 MHz and 1 MHz | `test_three_contents_*`, `test_a_slower_clock` |
| The same through the chip's SPI port | 20 MHz | `test_through_the_spi_port` |
| Listening, at least two cycles of 0011 between addresses | 5 MHz | `test_one_chip_sends_another_listens`, `test_listening_to_the_manual` |
| Listening, headers back to back and outputs cut short | 2.5 MHz | `test_listening_to_outputs_cut_short_and_back_to_back` |
| RAM monitor, both sides | 2.5 MHz (3.3 MHz and faster failed) | `test_ram_monitor_*` |

20 MHz is the limit of this program, not a measured limit of the chip's
pads: it is one instruction per half cycle at divider 1. Between two
addresses `aud_tx` puts at least four cycles of 0011. The model counts
clocks; the manual's delays in nanoseconds (Table 27.17: data and SYNC
delay at most 40 ns, hold at least 0 ns) are not something it can show.

## What the decoder printed

For seed 1, the first eight of 40 (sent: 0x91, 0x94, 0x97, 0x78e51061,
0xc9e9c616, 0xc9e9c618, 0x741c7a8, 0x6ec9d286; on the wire as 8, 4, 4, 32,
32, 4, 32, 32 address bits):

```
aud-1: 0x00000091
aud-1: 0x00000094
aud-1: 0x00000097
aud-1: 0x78E51061
aud-1: 0xC9E9C616
aud-1: 0xC9E9C618
aud-1: 0x0741C7A8
aud-1: 0x6EC9D286
```

The units at AUDCK's rising edges for the first five of these (`-` AUDSYNC
high, `_` low):

```
-3 -3 -9 _1 _9 -3 -3 -3 -3 -3 -3 -8 _4 -3 -3 -3 -3 -8 _7 -3 -3 -3 -3 -3
-3 -3 -3 -3 -3 -B _1 _6 _0 _1 _5 _E _8 _7 -3 -3 -3 -3 -B _6
```

Each seed's 40 addresses contain all four sizes
(seed 1: fifteen 4-bit, seven 8-bit, five 16-bit, thirteen 32-bit).

Programs made wrong on purpose, seed 1 (the judge's count, and how many of
the 40 it had right in place):

| Mutation | Judge | Strict reading of 20.3 in the test |
| --- | --- | --- |
| AUDSYNC stays high during the address | 0 addresses | refused |
| AUDSYNC high again by the time AUDCK rises | 0 | refused |
| AUDCK does not toggle during the address | 0 | refused |
| One unit too few in a 32-bit address | 27 addresses, 3 right | refused |
| Header for 16 bits says 8 | 35, 13 right | refused |
| The 4-bit comparison looks at A31-A8 (in `aud_cmp`) | 40, 30 right | differs |
| Right program, OSR shifting left (A31-A28 first) | not the addresses sent | not checked |

## What the judge cannot see, and what I did about it

- **Under-shortening.** A sender that uses 8 bits where the manual's
  comparison calls for 4 is read correctly by the decoder
  (`test_what_the_judge_cannot_see` pins this). So every sending test also
  reads the wire with a strict parser written from section 20.3 (`frames`)
  and compares header by header with the manual's rule. That parser is
  mine, so it shares my reading; `test_what_the_first_branches_look_like`
  spells one sequence out by hand.
- **Clock edge.** The text of the manual that I could get does not say on
  which AUDCK edge AUDATA changes. I chose: change where AUDCK falls,
  stable across the rising edge. The decoder gave the same addresses when I
  inverted AUDCK or moved it half a cycle, so it does not confirm this
  choice either way.

## How the specification was read (a limit of this run)

The manual is 1.65 million characters and came through the fetch tool as
text, question by question; the tool would not return long passages word
for word and the timing drawings did not survive, only their labels. For
branch trace this was enough: the pin table, 20.3 and the labels of
figures 20.2 and 20.3 agree with each other (header 10xx for one cycle
with AUDSYNC still high, units A3-A0 first with AUDSYNC low, 0011 after).
For RAM monitor it was not: figures 20.5 to 20.7 came without an AUDSYNC
trace, and the text does not state AUDSYNC's active level in that mode, the
sampling edge, or when the first data unit appears after AUDSYNC is
negated. My assumptions are written at the top of the RAM monitor part of
`aud.pio`: AUDSYNC active low; one unit per AUDCK cycle, changed while
AUDCK is low and taken after it rises; AUDSYNC low from the spare-bits
unit until the tool has seen a Ready flag; first data unit as soon as
AUDSYNC is high.

## The second role

**Branch trace, listening: tried, works.** `aud_rx` on a second chip
returns full 32-bit addresses (it rebuilds them from the previous one in
the chip, using the header as a jump index). It agrees with sigrok's
decoder on waveforms from `aud_tx` and on waveforms drawn by hand from the
manual, including figure 20.3 and headers that follow the previous address
with no 0011 between. Limits: 5 MHz needs two idle cycles between
addresses; back-to-back needs 2.5 MHz (3.3 MHz worked in a probe, not in a
kept test). It relies on PAD_IN_INV for AUDSYNC. A header other than 10xx
directly before AUDSYNC falls would send it to an unintended instruction;
not handled.

**RAM monitor, asking and answering: tried, unjudged.** `aud_mon` (tool)
on one chip and `aud_ram_in` + `aud_ram_out` on another, six wires, AUDATA
on bidirectional pads. Byte, word and longword reads and writes, three
seeded scripts of 12 accesses with misaligned ones answered 0101 (bus
error), Not ready (0000) for as long as the answering chip's host takes
(tested up to 25 AUDCK cycles), no clock in which both chips drive AUDATA
against each other, and the units on the wires compared with my reading of
figures 20.5 to 20.7. Three wrong programs fail these tests. The answering
side needs its host to play the memory; the protocol's Not ready flag is
what makes that possible over a slow link. An SH7058 was not on the other
end, and nobody else's decoder was: this shows the two halves agree with
each other and with my reading, no more.

## What I could not do, or did not do

- **Sender: output cut short by the next branch (figure 20.3).** Not
  attempted. At 20 MHz the unit loop is two instructions with no room to
  look at the FIFO. At half the rate there is room, but then `aud_cmp`
  would also have to learn that an address was cut (the manual says a cut
  address is not the one the next is compared with), which needs a path
  back from `aud_tx`. I did not show that it can or cannot be done. Not a
  demonstrated lack of the chip.
- **RAM monitor at the manual's 10 MHz.** The answering side worked to
  2.5 MHz. The turn-round (see AUDCK or AUDSYNC through the two-stage input
  synchroniser, then an instruction, then drive) costs about five clocks.
  INPUT_SYNC_BYPASS might buy some back; not tried.
- **Command errors in RAM monitor.** The answering host sets bit 1 for
  size 11, but `aud_ram_in` then still waits for eight data units on a
  write. The manual text I had does not say what the real AUD does at that
  point.
- **AUDRST and AUDMD** are not modelled; mode is chosen by which programs
  are loaded.
- **Only the reference model.** Not run on RTL or gate level, not checked
  against the official `pioasm` (`mimic.asm` did not take `next` as a
  label, so that one is called `again`).

## What the chip would have needed

- **Somewhere to keep a word.** Comparing two 32-bit values at three
  alignments uses X, Y, ISR and OSR at once and destroys both values, so
  the previous address cannot survive inside one machine. I spent a whole
  machine (`aud_dup`) and a FIFO link on feeding copies. The RP2350's
  `mov rxfifo[]`/`mov osr, rxfifo[]` (listed as not implemented in
  `docs/isa.md`), or any spare register, would make the sender two
  machines, and would let `aud_cmp` hold back a cut address.
- **A shorter input path** for protocols where the chip must answer on
  wires clocked by the other side (RAM monitor's 10 MHz at a 40 MHz clock
  leaves four clocks a cycle).
- Nothing else. Branch trace needed no feature beyond PIO's own plus FIFO
  links and STATUS.

## Messages from the organiser

Only `ORGANISER.md` as it stood at the start. No questions asked, no other
messages.

Finished: 2026-12-10 15:31:40 UTC, 31 minutes after the start.
