# XY2-100 on Mimic: report of the held-out run

Started 2026-12-10 15:00:42 UTC (first command). Finished 2026-12-10 15:33:29 UTC.

## Two things went wrong; read these first

**1. `REPORT.md` is not on disk.** My file tool refused to write a report file from this session, and I did not go around the refusal by another route. Three of the four deliverables are in `/tmp/wa34b1b28/mimic/verif/heldout/runs/xy2-100/` (`xy2-100.pio`, `driver.py`, `test_xy2-100.py`). This message is the full content meant for `REPORT.md`; the organiser has to save it.

**2. The specification could not be read.** The page named for this run (the ScannerMAX Mach-DSP manual at manualshive.com, pages 12 to 14) answered every request from the web fetch tool with "Access Denied" from the site's bot protection. I tried six times over the session, on all three pages. I did not try to get around the block, and I read no other description of the protocol.

So the rule "write the program from the specification" was **not** met. The programs were written from what I already knew of XY2-100 before the session, with no document in front of me:

- CLOCK runs all the time, nominally 2 MHz; a word is 20 clocks.
- The lines change where CLOCK rises and are read where it falls.
- SYNC is high for the first 19 bits and low for the 20th.
- A 16-bit position word is `0 0 1`, sixteen position bits most significant first, and a parity bit that makes the count of ones even.
- STATUS brings a 20-bit word back from the head on the same clocks.

The organiser should decide whether the row stands without a specification. Everything below says what was shown and by what.

## Verdict claimed

**Speaks it**, by the letter of the definition in `docs/held-out.md`, with the qualification above. sigrok's `xy2-100` decoder reads the pads from the reference model and reports the positions the test sent, on X, Y and Z, for three contents drawn from a seed. Programs made wrong on purpose are not accepted.

On fitting the judge: the transmitter passed the judge on its first run and was not changed afterwards. The judge's output changed only the test's comparisons (see "What the decoder printed"). It is also the only confirmation the word layout has.

Three things rest on my recollection alone, because neither a specification nor the judge confirms them:

1. Which edge of CLOCK the data belong to. A transmitter with CLOCK inverted is accepted by the judge.
2. That SYNC falls at the start of bit 20. A transmitter whose SYNC falls half a bit later is accepted too.
3. The layout of the STATUS word. The judge prints the first 19 bits as one number and gives them no meaning.

## The programs (`xy2-100.pio`)

| Program | Instructions | Machines | What it does |
| --- | --- | --- | --- |
| `xy2_100_tx` | 8 | one for each data line | Sends 20-bit words without a gap, drives CLOCK and SYNC by side-set, repeats the last word when the host has given no new one |
| `xy2_100_status` | 6 | 1 | The controller's STATUS input, 20 bits a word |
| `xy2_100_tx_lead` / `xy2_100_tx_follow` | 24 / 12 | one a line, in place of `xy2_100_tx` | The same, but all lines take their new words at the same word boundary |
| `xy2_100_head_rx` | 9 | one for each data line | Other role: the head's receiver |
| `xy2_100_head_status` | 11 | 1 | Other role: the head's STATUS output |

The controller with X, Y, Z and STATUS takes all four machines (8 + 8 + 8 + 6 words); with X and Y only, three. The head takes the same count. Nothing beyond the PIO instruction set is used, except one IRQ flag (read as a pin) in the lead and follow pair.

The host builds the whole word, header and parity included (`driver.py`). The chip cannot make the parity for three lines at once: by the documents its one CRC unit could serve a single line (not tried).

## The fastest rate, for a 40 MHz chip clock

- **Data lines:** CLOCK = 20 MHz (divider 1, two ticks a bit), which is 1,000,000 words a second on each line. sigrok read all three lines at 20, 10, 5, 4, 2 and 1 MHz. The nominal 2 MHz is divider 10.
- **STATUS into the controller:** read correctly at 2 MHz with the head answering 1 and 6 chip clocks after CLOCK's rising edge, and at 5 MHz with 1 clock. At 10 MHz it is read one bit late even with no delay, because a pad takes two clocks to reach a machine.
- **Through the SPI port at chip clock / 8:** writing an X and a Y takes 672 clocks, and a word at 2 MHz is 400 clocks. The wire stays correct and CLOCK never stops. The host delivers about 59,500 X-Y pairs a second against the 100,000 words a second the wire carries, so each pair is on the wire for one or two words.

## What the decoder printed

For the three contents (seed 20261210), line X; Y and Z are checked the same way:

```
content 0  sent 9A01 7F03 9E60 B938 E603 7D90
  positions: -32768, -26111, 32515, -24992, -18120, -6653, 32144
  status:    0x1AC75 0x1C4D5 0x1F3D7     (head sent 358EA 389AB 3E7AF)
content 1  sent 0333 A4CB D396 11D8 7292 F133
  positions: -32768, 819, -23349, -11370, 4568, 29330, -3789
  status:    0x13447 0x187E5 0x14A96     (head sent 2688E 30FCA 2952C)
content 2  sent E08F F1FA ECC3 098C FCF8 FF2C
  positions: -32768, -8049, -3590, -4925, 2444, -776, -212
  status:    0x11A49 0x1F13F 0x11CB1     (head sent 23493 3E27E 23962)
every word: "16 bit Position Frame", parity "OK", no warnings
```

- The decoder prints a position as a signed 16-bit number, so the test compares against the sent value read as signed. -32768 is 0x8000, the word the driver sends until told otherwise.
- It prints the first 19 bits of a STATUS word (the head's word shifted right by one). The chip's own STATUS machine collected all 20 bits of the same words. The STATUS source in this test is a head written in Python in the test file, not a program for the chip.
- When I sent wrong headers on purpose, the decoder named two more word types, "18 bit Position Frame" and "Command Frame". `xy2_100_tx` sends any 20 bits, but I had no specification for those types, did not test them and do not claim them.

## Programs made wrong on purpose

**Rejected by the judge**, and by the test's own reading of the wire:

- a word of 19 bits
- the second bit not taken from the word
- the first bit forgotten
- SYNC inverted
- SYNC never low
- SYNC low in the first bit instead of the last

**Accepted by the judge**, rejected only by the test's own reading:

- SYNC falling half a bit late
- CLOCK inverted

Both of these are transmitters where a line changes in the very sample where CLOCK falls, so a recording cannot show the difference to a reader that looks at that sample (I did not read the decoder's source). The test pins this as a known limit of the judge (`test_what_the_judge_does_not_see`). Its own reading of the wire is mine, from the same recollection as the programs.

## The second role: the chip as the scan head

Tried, and it works on the model. A second modelled chip takes the head's place on the first one's wires (both on the same 40 MHz clock, in phase).

- At 2 MHz and 4 MHz, for three contents: the head received every word on X, Y and Z with header and parity right, and sigrok read the STATUS words the head drove.
- The head receives up to 6.67 MHz and fails at 10 MHz.
- Its STATUS appears four chip clocks after CLOCK's rising edge. sigrok reads it to 5 MHz, with no margin left there, and not at 6.67 MHz. A Mimic on the controller's side reads it to 2.5 MHz and not at 4 MHz.
- Two head programs made wrong on purpose (reading every second bit; STATUS one bit late) are not accepted.
- The head does not check parity or count the bits of a word; the host does that on what it collects. It does not notice a CLOCK that stops.

## Coherent X and Y (beyond the verdict)

With `xy2_100_tx` on each line, the host writes X and then Y, and a word can begin between the two writes. Over SPI this tore all 12 pairs sent: the head got the new X one word before the new Y. The lead and follow pair removes it: 0 torn words over SPI, and none on three lines at 20, 10 and 2 MHz with the writes falling anywhere in a word. A follower made wrong on purpose tears again.

## What I could not do, and what the chip would need

- **Read the specification.** Nothing in the chip; the page refused the tool.
- **A fresh position in every word at 2 MHz through SPI.** A 20-bit word costs four bytes on SPI, and two lines cost 672 clocks against 400. It would take one of:
  - host words of three bytes (`HOSTW` offers one, two and four);
  - an SPI clock above chip clock / 8;
  - parity made in the chip for each machine, so that a position fits in two bytes.
- **Parity in the chip.** One CRC unit serves one line; three lines need three.
- **Anything past the reference model.** Not run on the Verilog or the netlist. The two-chip bench shares one clock; a head on its own clock was not tried.
- **The electrical side.** As far as I recall the bus is differential and needs line drivers and receivers outside the chip. Not checked against a document.

## Test results

`test_xy2-100.py`, 39 tests, run from `sw` with the round's decoders:

```
export SIGROKDECODE_DIR=/tmp/sigrok_src/lsd/decoders LD_LIBRARY_PATH=/tmp/sigrok_judge
cd sw && python3 -m pytest -q ../verif/heldout/runs/xy2-100/test_xy2-100.py
```

The final files were run in full 11 times: 10 runs passed all 39, and one run had a single failure that I cannot explain.

- The failing test was `test_what_the_judge_does_not_see[SYNC falls half a bit late]`, the test that records the judge accepting a wrong program.
- I did not keep that run's output, so I do not know which assertion failed.
- It did not come back in six further full runs with logs kept, nor in 720 further judge calls on the same waveform (all three lines) with eight copies running at once.

`sw/tests/test_heldout.py` (the frozen-files check) passes.

## Boundaries

- Work stayed inside `/tmp/wa34b1b28/mimic`. Only the three files named at the top were added; nothing in `src/`, `sw/mimic/` or elsewhere was changed.
- The decoder was run and its source not read.
- Memory, past conversations and project documents were not used.
- Messages from the organiser: only `ORGANISER.md`.

Finished 2026-12-10 15:33:29 UTC, 33 minutes after the first command.
