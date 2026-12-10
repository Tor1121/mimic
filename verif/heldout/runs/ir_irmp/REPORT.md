# ir_irmp: report of the run

Started 2026-12-10 15:00:42 UTC (first command). Finished: see the last line.

## Verdict: speaks part of it

`ir_irmp` is not one protocol but IRMP, a decoder for about fifty infrared
remote-control codes. The chip sends **twelve of them** (thirteen kinds of
frame), in all five ways of coding a bit that I tried, and sigrok's
`ir_irmp` at the pinned commit, unmodified, reports what was sent: for
each kind, three contents drawn from a seed, and programs made wrong on
purpose are not accepted. That is the test of "speaks it", passed for a
named part. It is "part" because the other codes of IRMP were either not
tried, or tried and not reported by the decoder (five), or cannot be
written from this specification (KASEIKYO). Nothing was found that the
chip lacks.

| Program | Coding | Codes the decoder reported as sent |
| --- | --- | --- |
| `ir_pdist` | pulse distance | NEC (also with a 16-bit address, and its key-repeat frame), NEC42, JVC, SAMSUNG32, SAMSUNG48, MATSUSHITA, TECHNICS, VINCENT |
| `ir_pwidth` | pulse width | SIRCS, 12 bits (20 bits: decoded as SIRCS, only the 12 bits the article describes compared) |
| `ir_biphase` | biphase | RC5, RC5X (a 7-bit command) |
| `ir_pdwidth` | pulse distance width | SPEAKER |
| `ir_rc6` | biphase, leader, long toggle bit | RC6 with addresses below 0x80 (see "The judge", point 3) |

What the pad carries is the line IRMP reads: the output of an infrared
receiver module, high at rest and low during a burst. For light, a second
machine (`ir_carrier`) turns that line into 38 kHz pulses for an LED; its
output, through a plain model of a receiver module, was decoded too.

## Instructions and machines

| Program | Instructions | Machine |
| --- | --- | --- |
| `ir_pdist` | 13 | one machine sends; it holds one of these five at a time, and the driver loads the one a code needs while the line rests |
| `ir_pwidth` | 9 | |
| `ir_biphase` | 9 | |
| `ir_pdwidth` | 8 | |
| `ir_rc6` | 20 | |
| `ir_carrier` | 3 | a second machine, only if an LED is driven |
| `ir_pdist_rx` | 11 | a third machine, only for the other role |

One machine and one pad are enough to send every code above (a test
sends eight kinds one after another on one machine). No CRC unit, coder,
link or watchdog is used for sending; the receiver uses the watchdog.

The host's part (`driver.py`): load the program, set the divider to the
code's time unit, and write one frame as a stream of bits into the TX
FIFO: a few lengths (start pulse and pause in ticks, number of bits, dark
time after the frame), then the data bits in the order they are sent.
Every time on the line is made by the program. Which bits a frame has
(address, command, complements, start and toggle bits) is the host's
business, from the article's tables.

## Rate, for a 40 MHz clock

These codes have fixed times, so "fastest" is not a free choice. Shown
with the model's clock really at 40 MHz, the pad sampled at every clock
and given to the decoder at 40 MS/s: one frame each of NEC (divider
11,200), SIRCS (12,000) and RC5 (8,890), and one each of NEC and
SAMSUNG48 (three FIFO words) with the host behind the SPI port at a
eighth of the clock. All five were reported as sent, on the files as
delivered (`IR_IRMP_40MHZ=1`; about five minutes for each of two runs,
so the test skips them unless asked).

Everything else ran at a model clock of 200 kHz with the dividers scaled
(320 kHz for the carrier). The shortest time shown is RC6's half bit of
444 us (tick 111 us; divider 4,440 at 40 MHz); the carrier is 38 kHz
(tick 6.58 us; divider 263.16). All dividers at 40 MHz are between 263
and 17,440, inside the 16 bits the chip has; the longest tick the chip
can make at 40 MHz is 1.6 ms. The carrier machine was not run at 40 MHz.

## What the decoder printed

Raw, for three of the kinds (contents from the seed 20261210):

```
NEC    sent (0xddd3, 0xd7) (0xe76e, 0xbf) (0x5f52, 0x4f)
    Protocol: NEC (2), Address 0xddd3, Command: 0x00d7, Flags: -
    Protocol: NEC (2), Address 0xe76e, Command: 0x00bf, Flags: -
    Protocol: NEC (2), Address 0x5f52, Command: 0x004f, Flags: -
SIRCS  sent address, command (0x1a, 0x63) (0x17, 0x0e) (0x0f, 0x10), each frame three times
    Protocol: SIRCS (1), Address 0x0000, Command: 0x0d63, Flags: -
    Protocol: SIRCS (1), Address 0x0000, Command: 0x0b8e, Flags: -
    Protocol: SIRCS (1), Address 0x0000, Command: 0x0790, Flags: -
RC5    sent (0x13, 0x1c) (0x13, 0x2e) (0x0d, 0x22)
    Protocol: RC5 (7), Address 0x0013, Command: 0x001c, Flags: -
    Protocol: RC5 (7), Address 0x0013, Command: 0x002e, Flags: -
    Protocol: RC5 (7), Address 0x000d, Command: 0x0022, Flags: -
NEC, then its key-repeat frame
    Protocol: NEC (2), Address 0xddd3, Command: 0x00d7, Flags: -
    Protocol: NEC (2), Address 0xddd3, Command: 0x00d7, Flags: repeat
```

The others, as (name, address, command) in decimal, all with `Flags: -`:

```
NEC42      sent (0x1cb3,0xc6) (0x161c,0x96) (0x0adb,0xea)       NEC42 7347/198, 5660/150, 2779/234
SAMSUNG32  sent (0x196a,0x82d6) (0xe04a,0x303e) (0x996b,0xb924) SAMSG32 6506/33494, 57418/12350, 39275/47396
SAMSUNG48  sent (0xc1d3,0xbaa4) (0x194f,0xdad1) (0x2d8e,0xb0b4) SAMSG48 49619/47780, 6479/56017, 11662/45236
MATSUSHITA sent (0xd03,0x09) (0xeab,0x24) (0xff5,0x3b)          MATSUSH 3331/576, 3755/2304, 4085/3776
TECHNICS   sent commands 0x1a0, 0x4b3, 0x544                    TECHNICS 0/416, 0/1203, 0/1348
JVC        sent (0xf,0x0e8) (0x4,0xfcf) (0x4,0x53b)             JVC 15/232, 4/4047, 4/1339
VINCENT    sent (0x5e1f,0x84) (0xf781,0x06) (0x12a0,0xc3)       VINCENT 24095/132, 63361/6, 4768/195
RC5X       sent (0x08,0x6f) (0x19,0x5f) (0x03,0x7a)             RC5 8/111, 25/95, 3/122
SPEAKER    sent commands 0x30d, 0x0ef, 0x2ee (each twice)       SPEAKER 0/781, 0/239, 0/750
RC6        sent (0x5e,0xdd) (0x31,0x74) (0x14,0x13)             RC6 94/221, 49/116, 20/19
```

Programs made wrong on purpose (one line of the source changed, same
three contents): a 1's pause too short, no stop bit, the start pause cut
(`ir_pdist`); a 1's burst too short (`ir_pwidth`); no change in the
middle of a bit, a short first half (`ir_biphase`); bits complemented
(`ir_pdwidth`); a short leader (`ir_rc6`). For six the decoder printed
nothing; for two it printed `SIEMENS (17), Address 0x02aa, Command:
0x015a`. None of the contents sent appeared.

## The judge: four things a reader should know

1. **Two of the comparisons rest on what the decoder showed, not on the
   article.** MATSUSHITA: IRMP's "command" is the frame's first twelve
   bits, the six customer bits (sent as 0) below the six command bits, so
   a command c is printed as c << 6. SIRCS: IRMP's "command" holds the
   five device bits above the seven command bits and its "address" is
   for bits past twelve; the article's change notes say as much. The
   waveforms follow the article's tables either way.
2. **The article was read through a fetch tool that answers questions
   about the page**, not as raw text. JVC's bit order was not in what I
   got; I took it as NEC's (LSB first) and the decoder agreed. VINCENT's
   order carries a question mark in the article (MSB first, agreed), and
   its 1-pause is 1540 us in the table and 1650 us (three units) here.
3. **RC6 with the first address bit 1 is not reported as sent** (nothing,
   or other numbers). The article does not say why. sigrok's separate
   `ir_rc6` decoder reads the very same waveforms right, address, command
   and toggle bit (`test_rc6_top_address_bit`), so I take the waveform to
   be RC6 and the restriction to be IRMP's.
4. **Neither decoder checks the length of RC6's toggle bit.** A program
   that sends it as short as the other bits is still read as sent by
   both. So that this program makes it twice as long rests on my own
   timing test against the table, not on a judge. The same holds for the
   toggle bits' values in RC5 and RC6: `ir_irmp` does not print them.

Also: the decoder wants a sample rate that is a multiple of 20 kHz, and
it reads the low level of an output-only pad (8 to 15) between reset and
the driver's set-up as a burst, after which the first frame was lost or
misread. The tests use a bidirectional pad with a pull-up, which is how a
receiver module's output is wired anyway.

## Two mistakes the work turned up

- **A length taken from two FIFO words.** The first version sent the
  dark time after the frame as eight bits *behind* the data. An `out x,
  8` that begins in one word and ends in the next does not get the next
  word's bits (docs/isa.md does not say so; the model does it, as PIO
  does). The three-content test of the first six codes passed, because
  their lengths happened to leave the eight bits inside one word; a
  23-bit frame hung the machine. Now the lengths fill the first bits of
  the frame's first word, the dark time waits in the ISR, and only the
  one-bit shifts of the data cross words. Found by trying more codes, not
  by the first test.
- **The receiver's first version** needed three instructions between
  looking at the line and waiting for the end of the next burst, and
  fell behind a remote 10% fast over a run of zeros. With a tick of a
  sixteenth of a unit it read one frame at every speed tried by hand
  from 0.8 to 1.35 times nominal, and failed at 0.75; the test keeps
  0.82, 1.0 and 1.2.

## The second role: tried

IRMP's own role is the receiver, so the chip was put there too.
`ir_pdist_rx` (11 instructions, a third machine, watchdog as frame
timeout) reads 32-bit pulse-distance frames behind a receiver module:
NEC frames from a remote written in the test from the article's table
with its clock 18% slow, exact and 20% fast, a key-repeat frame among
them, and NEC and SAMSUNG32 frames from the chip's own sender on the same
pad. All words arrived as sent. sigrok cannot judge this direction (a
decoder does not send), so it does not enter the verdict. Limits: 32
bits only; a key-repeat frame is dropped, not reported; nothing for the
other codings.

## What I could not do, and what it would take

- **Tried, and the decoder printed nothing or something else**: PENTAX
  (start pause 27.1 ms) and ROOMBA: nothing. SIEMENS and RUWIDO:
  nothing, or an A1TVBOX frame. FAN: read as NUBERT with ten of its
  eleven bits. The waveforms followed my reading of the tables; I cannot
  tell whether the reading, or the decoder's build, is the cause, since I
  may not read the decoder. They are not in the driver.
- **Cannot be written from this article**: KASEIKYO (the frame fits
  `ir_pdist`, but the article does not say how its parity bits are
  computed), LGAIR (checksum not given), APPLE (fields not given).
- **Not tried**: the rest, among them the codes without a start bit
  (DENON, THOMSON), with other proportions of a bit (TELEFUNKEN, BOSE,
  PANASONIC, NIKON, RECS80, RCCAR, NUBERT), with a pause in the middle
  (SAMSUNG, NEC16), pulse position (NETBOX), RCMM, RC6A, GRUNDIG, NOKIA,
  and B&O with its 455 kHz carrier (a divider of 22 for `ir_carrier`).
  Each would be a small program of its own or a variant of one here; I
  have no evidence either way.
- **What the chip would have needed: nothing, for what was done.** Its
  limits that showed: the host must have written a frame's second and
  third FIFO word before the program reaches them (milliseconds; kept
  over SPI at 40 MHz), and if it had not, the program would stretch a
  burst without anyone noticing; one machine holds one coding at a time,
  so changing the family of code means loading a program between frames.
- **Not shown at all**: the Verilog (only the reference model ran), the
  carrier at 40 MHz, and real infrared hardware.

## Files

- `ir_irmp.pio`: the seven programs.
- `driver.py`: `IrTx` (sending, all codes), `IrCarrier`, `IrPdistRx`.
- `test_ir_irmp.py`: 39 tests; 34 pass in 85 s, 5 are the 40 MHz runs
  (passed when run with `IR_IRMP_40MHZ=1`). Run from `sw`:
  `python3 -m pytest -q ../verif/heldout/runs/ir_irmp/test_ir_irmp.py`
- Nothing outside this directory was changed; `sw/tests/test_heldout.py`
  (the frozen files' hashes) passes.

Messages from the organising session: only `ORGANISER.md`. No questions
were asked.

Finished 2026-12-10 15:43:06 UTC, 42 minutes after the first command.
