# EM4100 on Mimic: report of the held-out session

First command: **2026-12-10 15:00:42 UTC**. Report closed: **2026-12-10 15:41:41 UTC** (41 minutes of the 90).

**REPORT.md is not on disk.** The session's file tool refused to write a report file from a sub-session, and I did not go round the refusal. This message is the report: save it as `verif/heldout/runs/em4100/REPORT.md`. The other three deliverables are there (`em4100.pio`, `driver.py`, `test_em4100.py`), with `run_all.log`, the last run of the test file.

Specification: EM Microelectronic-Marin, EM4100 "Read Only Contactless Identification Device" data sheet (2004), at the address the organiser gave, read with the web fetch tool. Judge: sigrok's `em4100` decoder of the pinned commit, run and not read.

## Verdict claimed: **Speaks it**

This is for the card (the EM4100 itself) in its Manchester version, the one coding the decoder decodes.

By the definition in `docs/held-out.md`:

- **Content:** the decoder, unmodified, reads the pad's waveform from the reference model and reports the content sent.
  - Three contents drawn from seed 4100 pass at 150 kHz and 32 periods a bit, the fastest Manchester rate of the data sheet.
  - A fourth passes at the decoder's default settings (125 kHz, 64 periods a bit).
  - The test builds every line the decoder must print for a frame from the content and the data sheet's memory array. The frame the decoder accepts, and all it prints after it, must be those lines exactly.
- **Wrong on purpose:** three wrong programs, one wrong setting and two wrong cards are not accepted (table below).

Two things a reader of this verdict must know:

1. **Which way round a Manchester 1 is came from the judge, not from the specification.**
   - The data sheet's text says only that there is "always a transition from ON to OFF or from OFF to ON in the middle of bit period". Which of the two is a 1 is drawn in its figure 6, and the fetch tool gives the text without the drawings.
   - I tried once to download the same PDF from the same address with `curl`, to look at the figure. The network refused the host and I left it at that.
   - I chose "a 1 is high, then low" on the pad, and the decoder at its default (`polarity=active-high`) agreed. Had it not, I could not have told which of us was wrong.
   - The other way round is one driver setting (`invert=True`, which is `PAD_OUT_INV`). The test shows the decoder then reads nothing until it is told `polarity=active-low`.
   - The pad is the data sheet's "modulator control". Whether high means the switch is on depends on the transistor behind the pad, so a board would settle this bit in any case.
2. **Bi-phase and PSK have no judge.**
   - The data sheet has three codings and I wrote programs for all three. The decoder reads only Manchester: given the bi-phase or the PSK waveform it reports no tag.
   - Those two programs are checked by the test's own reading of the data sheet's sentences, which is the weaker kind of check this round was made to avoid.
   - If the organiser counts them as parts of the protocol that must be judged, the whole is "speaks part of it: the Manchester version".

## What was written

Everything is in `em4100.pio`; the host's part is in `driver.py`.

| Program | What | Instructions | Machines | Pads | Checked by |
| --- | --- | --- | --- | --- | --- |
| `em4100_tag` | The card, Manchester, timed from the chip's clock | 15 | 1 | 1, any | **sigrok**, and lengths to the clock |
| `em4100_tag_field` | The same card, timed by counting periods of the field on a pin, as the real chip is | 18 | 1 | 2 (card pad bidirectional) | **sigrok**, and lengths |
| `em4100_biphase` | The card, bi-phase version | 14 | 1 | 1, bidirectional | the data sheet's rule, in the test |
| `em4100_psk` | The card, PSK version | 17 | 1 | 1, bidirectional | the data sheet's rule, in the test |
| `em4100_reader` | The other side: finds bit middles and the header, gives the host whole cards | 21 | 1 | 1 | against the cards the judge accepted |
| `em4100_field` | A square wave for a reader's coil driver | 2 | 1 | 1 | its period |

The card as the brief asks for it is the first line: **15 instructions, one machine, one pad**, and none of the chip's additions to PIO.

**How it works.** The data sheet says the 64 bits "are outputted serially" and "when the last bit is sent, the chip will continue with the first bit until the power goes off". So the card must not depend on a host that keeps feeding it.

- The host writes two words once.
- The program keeps the 32 bits being sent in the OSR with a copy in X, and the other 32 in the ISR.
- When the OSR is empty (`jmp !osre`, so no counter is needed) the halves change places in three MOVs. Y holds the bit.
- Every path through a bit is sixteen ticks, also across the change of halves and from the last bit to the first. The test measures every half bit of the recording to the clock (10,240 clocks each at 125 kHz and 64 periods).

**Host.** Load, `set_sideset_pins`, shift left without autopull, the divider, two words. After that the test checks the host is silent and the FIFOs are empty. One test puts the driver through the modelled SPI port (`Sim(spi=True)`).

**Memory array** (driver `frame()`): nine 1s; ten rows of four data bits and an even row parity; four even column parities; stop bit 0. The data sheet does not say which bit of a row is the most significant. I send D_n0 as bit 3, and the decoder prints the ten values the same way.

## Rates shown, for a 40 MHz clock

| Rate | Tick | Result |
| --- | --- | --- |
| 150 kHz field, 32 periods a bit: 4,687.5 bit/s, the fastest Manchester rate in the data sheet | 533.33 clocks (divider fraction 85/256: half bits of 4,266 or 4,267 clocks) | three cards, sigrok: pass |
| 125 kHz, 64 periods: 1,953 bit/s, the decoder's defaults | 1,280 clocks | one card, sigrok: pass; every half bit 10,240 clocks |
| **Outside the data sheet:** 16 clocks a bit, 2.5 Mbit/s | 1 clock | three cards, sigrok: pass |
| `em4100_tag_field`: fields with a period of 20 and 16.5 clocks (2 and 2.4 MHz; the real one is 320 clocks), 64 and 32 periods a bit | 1 clock | sigrok, told the field's frequency: pass |

- For the 2.5 Mbit/s row the decoder was told a "field" of 160 MHz, so that 64 periods are 16 clocks. It shows the program has no slow step; it is not a rate of the protocol.
- `em4100_tag_field` was not run at 125 kHz: a card is 1.3 million clocks on a model of about 40,000 clocks a second.
- The protocol is some five hundred times slower than the chip. Speed is not what this protocol tests.

## What the decoder printed

Three cards of seed 4100, at 150 kHz and 32 periods, in the first full run of the session (3.3 times round each card):

```
[['Tag: 84985D0A2B', 'Tag: 84985D0A2B'], ['Tag: 87C8A2C047', 'Tag: 87C8A2C047'], ['Tag: BFB37D17F1', 'Tag: BFB37D17F1']]
```

In the test as delivered (2.1 times round, to keep the file inside the ten minutes of a command), from `run_all.log`:

```
[['Tag: 84985D0A2B'], ['Tag: 87C8A2C047'], ['Tag: BFB37D17F1']]      150 kHz, 32 periods
['Tag: 46A1547A3C']                                                  125 kHz, 64 periods
19 passed in 306.37s (0:05:06)
```

One whole frame as printed (card 1). The test asserts that the lines of an accepted frame are the same at every rate:

```
1 1 1 1 1 1 1 1 1 Header 1 0 0 0 1 Version/customer: 8 Row parity: OK 0 1 0 0 1 Version/customer: 4 Row parity: OK
1 0 0 1 0 Data: 9 Row parity: OK 1 0 0 0 1 Data: 8 Row parity: OK 0 1 0 1 0 Data: 5 Row parity: OK
1 1 0 1 1 Data: D Row parity: OK 0 0 0 0 0 Data: 0 Row parity: OK 1 0 1 0 0 Data: A Row parity: OK
0 0 1 0 1 Data: 2 Row parity: OK 1 0 1 1 1 Data: B Row parity: OK 0 1 1 0 0 Stop bit
Column parity 1: OK Column parity 2: OK Column parity 3: OK Column parity 4: OK Tag: 84985D0A2B
```

Two things about the judge that the test had to be built around:

- **It does not read a card's first time round.**
  - A card that begins from a resting pad is printed one bit early the first time: ten 1s, a header found a bit too soon, parity errors and no tag.
  - From the second time round it is right. The stream has no start, so this is the decoder finding its place.
  - The test looks from the frame of the first `Tag:` line on, which is why every run goes at least twice round.
- **It is generous about time.**
  - A program whose second half bits are half as long again (a bit of 20 ticks, told to the decoder as 16) is read as the same card (`test_what_the_judge_does_not_see`).
  - So "sigrok accepts it" says nothing about lengths, and the test measures them itself.

## A program made wrong on purpose

The decoder is at the same settings as for the right program, which is run beside each wrong program as the control.

| Made wrong | Decoder |
| --- | --- |
| A 0 sent with the levels of a 1 | no tag |
| No change in the middle of a 0 | no tag |
| The two halves never change places (first 32 bits for ever) | no tag |
| OSR shifting right (a setting): each half last bit first | no tag |
| Pad turned over, decoder not told | no tag; told `active-low`: the card |
| Twice the speed the decoder was told | no tag |
| A card with one data bit changed, parities left | `Row parity: ERROR`, `Column parity 3: ERROR`, no tag |
| A card without its stop bit | no tag |
| Second half bits 50% long | **accepted** (above); caught by the count of clocks |

## The second role

The data sheet describes the card only. The card never listens, so there is no "asking and answering". The other side is a reader, and I tried it.

`em4100_reader` (21 instructions, one machine) takes the level a reader's front end would give:

- It follows the middle of every bit. Five eighths of a bit after one middle, an eighth into the next bit, it samples that bit and waits for its middle, as `dali_rx.pio` does.
- It counts the nine 1s of the header and pushes the 55 bits after it as two words, only when all 64 have come.
- The stall watchdog (two bit times without a change) takes it back to the hunt when the card leaves.
- The driver checks the parities and the stop bit and asks for two readings alike.

Shown on the model, with a wire from the card's pad to the reader's:

- the three cards at 150 kHz and 32 periods, in the same run as the judge, with `em4100_field` making 150 kHz on a third machine;
- cards whose clock is 3% fast or slow;
- a card taken away in the middle: nothing half is pushed, the watchdog flag is up, the next card is read;
- wrong parities and a missing stop bit refused;
- an inverted line refused and, with `PAD_IN_INV`, read;
- a reader made wrong on purpose reads nothing.

**None of this has an outside judge.** sigrok decodes cards; it does not check a reader. The reader was tested against my own card program, whose waveform (the same samples) the judge accepted.

## What I could not do, and what the chip would need

- **See figure 6** (above). This is not the chip's matter.
- **The analogue half of both sides.**
  - The EM4100 is powered and clocked by the field and talks by loading its coil. A reader drives a coil and demodulates the load.
  - Mimic is digital pads: the coil, rectifier, clock extractor, load switch, coil driver and envelope detector are parts on a board.
  - The chip does everything between "modulator control" and "serial data out" in the data sheet's block diagram, and the counting of field periods if it is given the field as a square wave (`em4100_tag_field`).
- **A card that needs nobody at power-up.**
  - The EM4100's 64 bits are laser-programmed. Mimic has no memory that keeps a program or a card without power.
  - After every power-up a host must load 15 instructions and two words; from then on it needs no host.
  - A chip meant to *be* a tag would need non-volatile program and data memory. No program can supply that.
- **Reading back its own pad.**
  - Bi-phase, PSK and the field-timed card use `mov pins, !pins`, so they need a bidirectional pad (0 to 7).
  - In the model a driven pad reads back only if the bench arranges it, which the test does in one line. `SYSCFG.LOOPBACK` is documented to do it inside the chip; I did not try it.
  - X, Y, the OSR and the ISR are all taken by the 64 bits and the bit in hand. A third scratch register would let these programs do without the read-back.
- **PSK's memory.** The data sheet says the PSK version has "odd parity for P0 and P1 and always with a logic zero", which I could not fully parse. The driver makes P0 and P1 odd and leaves the rest as for Manchester. Its figure 8, like figure 6, I could not see.
- **Not run:**
  - the Verilog or the gate-level netlist (the brief asks for the reference model, and that is all I used);
  - `em4100_tag_field`, bi-phase and PSK at the data sheet's own rates (short ticks only);
  - the reader at 125 kHz and 64 periods.

## Mistakes on the way, and what caught them

- **Bi-phase, first version:** a bit of 14 ticks, the second half two short. sigrok could not have seen it, since it does not read bi-phase; the count of clocks in my own check did.
- **Field-timed card:** its first half bit can be most of a period short, because the count begins on a level, wherever in a period the host's words arrive. The same count found it. I left it and said so in the program: a card entering a field has no defined first bit either.
- **A wrong assertion:** a test that expected the reader to miss a card's first time round failed at 150 kHz, because the reader had read it. Its hunt sometimes begins on a true middle. The assertion was wrong, not the program.
- **Assembler syntax:** it takes `wait 1 jmppin`, not `wait 1 jmppin 0`.

## How to run

```
export SIGROKDECODE_DIR=/tmp/sigrok_src/lsd/decoders LD_LIBRARY_PATH=/tmp/sigrok_judge
cd sw && python3 -m pytest -q -s ../verif/heldout/runs/em4100/test_em4100.py
```

It takes five minutes on a quiet computer (19 tests). On a busy one, split it with `-k "not usual_rate"` and `-k usual_rate` to stay inside ten minutes a command.

## The rules

- **Frozen files:** nothing in `src/`, `sw/mimic/model.py`, `isa.py` or `asm.py` was touched (`sw/tests/test_heldout.py`: 5 passed at the end). All files written are in `verif/heldout/runs/em4100/`.
- **The decoder:** its source and the files under `/tmp/sigrok_src` were not read. It was run through `sigrok-cli` only, including `sigrok-cli -P em4100 --show` for its list of settings.
- **Sources:** no memory, past conversations, project documents or other web pages were used. The one thing outside the letter of the instructions is the refused `curl` of the specification itself, told above.
- **Organiser messages** beyond the brief: none but `ORGANISER.md` as found at the start.

Closed 2026-12-10 15:41:41 UTC.
