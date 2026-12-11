# avr_pdi (Atmel PDI): report

Started 2026-12-11 22:05:23 UTC (`date -u`, first command).
The process that ran this session stopped at about 22:36 UTC and was
restarted; `date -u` after the restart gave 22:37:04 UTC. The organising
session said so in one message (quoted at the end) and that the minutes
lost do not count. Nothing was lost: the files were as left and no command
was cut off (the last one had finished at 22:35:50).

## Verdict claimed: **Speaks it** (the programmer's role), with three things to read beside it

sigrok's `avr_pdi` decoder at 71f4514, unmodified, reads PDI_CLK and
PDI_DATA from the reference model and reports the instructions the test
sent, with their addresses and data, and the answers that came back, for
three contents drawn from seeds 1, 2 and 3; programs made wrong on purpose
are not accepted. All eight instructions of the manual's figure 32-14 are
in every content (LDS, STS, LD, ST, LDCS, STCS, REPEAT, KEY), in both
directions, with every address and data size.

Beside it:

1. **BREAK is sent but not judged.** The program sends a BREAK (twelve low
   bits) and the PDI model written here counts it. The judge stops with an
   exception of its own (`break_es` is `None`, `pd.py` line 487) at any
   run of eleven or more low bits, also on a waveform drawn by hand with
   no chip in it. `test_break_is_sent_but_the_judge_cannot_read_one` shows
   both. So for BREAK there is only this session's own reading.
2. **An answer is at most 15 characters for one instruction** (the word
   that carries a character has four bits for it). A longer read has to be
   cut into pieces (REPEAT 14, LD), which is legal PDI and slower. This is
   a limit of the program, and I did not find room to lift it: see "What
   I could not do".
3. **How the specification was read.** The tool that fetches pages does
   not return the page; it returns a small model's answers about it, and
   it declined to reproduce the chapter. I asked it four times for facts.
   The physical layer came back complete and the program is written from
   that alone. The figure of the instruction set (32-14) came back as
   scrambled tokens: the names, the three leading bits of each
   instruction (LDS 000, LD 001, STS 010, ST 011, LDCS 100, REPEAT 101,
   STCS 110, KEY 111) and the lists "Byte, Word, 3 Bytes, Long" and
   "*(ptr), *(ptr++), ptr, ptr++ reserved", but not which two-bit code
   goes with which entry, and nothing on the order of the bytes of an
   address beyond "the pointer is updated little-endian". I took the
   codes in the order of the lists (00, 01, 10, 11) and the low byte
   first. My questions to the tool also named these tokens as examples of
   what to look for, which is something I expected and not something I
   had read. The judge then read the first run right, without any change,
   so the two readings agree; but on these two points the judge is the
   confirmation, not the manual's text. None of it is in the program:
   `avr_pdi.pio` moves characters and knows no instruction. The opcodes
   are in `driver.py` (helpers) and `pdi_peer.py` (the bench's PDI).

## What was built

| File | What |
| --- | --- |
| `avr_pdi.pio` | `avr_pdi`: the programmer, 30 instructions, one machine. `pdi_device`: the second role, 28 instructions, one machine |
| `driver.py` | `Pdi` (loading, settings, words in, answers out, helpers for the eight instructions) and `PdiDevice` |
| `pdi_peer.py` | Not asked for: the other end of the wires for the bench, written from the manual. `PdiDevice` (a PDI that answers) and `PdiProgrammer` (for the second role) |
| `test_avr_pdi.py` | 37 tests, 37 s here |

    export SIGROKDECODE_DIR=/tmp/sigrok_src/lsd/decoders LD_LIBRARY_PATH=/tmp/sigrok_judge
    cd sw && python3 -m pytest -q ../verif/heldout/runs2/avr_pdi/test_avr_pdi.py

Nothing outside `verif/heldout/runs2/avr_pdi/` was changed;
`sw/tests/test_heldout_2.py` (the frozen files' sums) passes.

### The programmer (`avr_pdi`)

- Every instruction is half a cycle of PDI_CLK and carries its level as
  side-set, high and low in turn on every path. PDI_CLK is the tick rate
  divided by two and never stops, whether the host has anything to send
  or not (the manual: below about 10 kHz the PDI switches itself off).
  With nothing to send the program checks `STATUS` in a two-instruction
  loop, and the line is IDLE.
- PDI_DATA changes only in instructions that make PDI_CLK fall, and is
  read only in such instructions (what is read is the pad before the
  fall).
- Enabling: the host puts PDI_DATA and PDI_CLK high and starts the
  machine; the program makes 16 cycles with PDI_DATA high before anything
  else. The "longer than a reset pulse, within 100 us" between the two is
  the host's timing: 17 us over SPI at an eighth of 40 MHz in the bench.
- A character: start bit, eight bits from the OSR, the parity bit, two
  stop bits; one IDLE bit to the next character: 13 cycles a character.
- **Parity is the chip's.** The CRC unit, set to one bit with polynomial
  x + 1, is the parity of what `out pins, 1` sent; with `CRC_SEND` the
  next `out pins, 1` sends it. The host never computes a parity bit for
  what it sends. For answers the program hands over the nine bits it
  took and the host checks the parity (`answer_char`).
- Turning round: after the second stop bit of the last character the
  program lets go of PDI_DATA at the next fall, looks for a start bit
  cycle by cycle (so any guard time is served: 2, 8, 16 and the PDI's
  own 128 are in the tests), takes nine bits, pushes, and after the
  counted characters takes the line back, high.
- BREAK: the word 0x0008 (see the file's header).

Instructions used: `jmp` (always, `x--`, `y--`, `pin`), `in pins`,
`out pins/x/y`, `push noblock`, `pull block`, `mov` (pins, pindirs, y from
status), `set` (x, pins), `nop`. No `wait`, no `irq`.

Of the chip's additions: the CRC unit; the store, both streams; 16-bit
host words with `HOSTRX_TOP`. One machine of four; three are free.

### Was the store used, and for what

Yes, twice.

- **Programmer: the two streams.** The host writes the words of some
  instructions into the store, names a place for the answers and starts
  `STREAM_TX` and `STREAM_RX`. The chip feeds the machine and keeps what
  comes back, so the host is not in the timing: characters of one
  instruction are 13 cycles apart at 10 and 20 MHz, and an answer of 14
  characters is kept although the RX FIFO holds four and a host on SPI
  needs 17 us to fetch one (`test_through_the_store_with_the_host_on_spi`).
  Without the store the same program works over the host port
  (`test_through_the_host_port`, 625 kHz, answers of at most four
  characters), with IDLE bits wherever the host is late.
- **Second role: looking up.** See below.

The four data lines of the host port were not used.

### The fastest rate shown, for a 40 MHz clock

| | PDI_CLK | Test |
| --- | --- | --- |
| Programmer, both directions, three contents | **20 MHz** (divider 1): 1.54 million characters a second | `test_fastest_both_ways`, `test_fastest_towards_the_pdi` |
| The same, the registered three contents | 10 MHz | `test_three_contents` |
| Second role | 3.33 MHz | `test_second_role_reads_from_the_store` |

What the 20 MHz is worth for answers: the bench's PDI puts its bit on the
pad one clock of the chip (25 ns) after PDI_CLK fell there, and the model
counts in whole clocks. `test_how_late_an_answer_may_be` shows answers
taken right for a PDI that is 1 to 5 clocks late at 20 MHz and 1 to 10 at
10 MHz (a later bit is read a cycle on, and the search for the start bit
absorbs that; the limit is the PDI still sending when the chip sends
again). What no model shows is a bit that changes just as the pad is
sampled; that is the synchroniser's business on silicon. The part of the
manual I was given names no highest PDI_CLK, so I cannot say whether a
real XMEGA takes 20 MHz.

### What the decoder printed

Seed 1, the first lines of 37 (162 characters sent, 58 taken as answers):

    LDCS status 0x00
    STS 0x78e51061 0xa6cecc1b
    LDS 0x18072e8c 0xb4f8
    REPEAT 0x00000004
    ST *(ptr++) 0x9b 0xc3 0xc4 0x00 0xb2
    LD ptr 0x000005
    KEY 0x1289ab45cdd888ff
    REPEAT 0x0b
    LD *(ptr) 0x09 0x09 0x09 0x09 0x09 0x09 0x09 0x09 0x09 0x09 0x09 0x09
    STCS status 0x86
    ST *(ptr++) 0x8d88348a

and below that row `Insn: LDCS status, m1`, `Start bit`, `Data: 80`,
`Parity OK`, `Stop bit` for every character. The test compares the
command lines with what was sent and what the bench's PDI answered, the
`Data:` bytes of every character in both directions, and requires that
there is no `Parity error` and no `Stop bit error`. The form of the lines
(`as_the_judge_prints`) was written after seeing the decoder's output;
the program was not changed after any run of the judge.

The decoder has annotations "Enable PDI" and "Disable PDI". It printed
neither for any waveform I gave it, hand-made ones included, so the
enabling sequence is checked only by `wire_is_strict` and the bench's PDI.

Each run is read three ways: by the judge; by the bench's PDI (no parity
or frame error, the same instructions understood, the pad never driven
from both sides at different levels); and by `wire_is_strict` (PDI_CLK
steady and never stopping, PDI_DATA changing only where PDI_CLK falls, 16
cycles with PDI_DATA high first). The third is needed: with PDI_CLK
upside down the judge prints the same lines (`test_wrong_edge`), because
it sees one sample a clock.

### Programs made wrong on purpose

| Change | The judge |
| --- | --- |
| Parity bit always 0 | `Parity error`, other lines |
| Stop bits low | `Stop bit error`, none of the right lines; then its exception at the low line |
| Seven data bits | other lines |
| Bit 7 first (the setting) | other lines (the test also allows its exception at a run of low bits) |
| PDI_CLK upside down | **the same lines**: caught by `wire_is_strict` only |
| A PDI that answers with wrong parity | `Parity error` for each, and the driver reports each |

## The second role: tried, a part of it works

`pdi_device` puts the chip in the place of the PDI. It answers one
instruction: LDS with an address of two bytes and one byte of data, "read
the byte at this address", from a memory image of 1,024 bytes in the
store, by looking up: the program pushes the address and pulls the
character to send, which the host made ready when it filled the store
(the byte, its parity, two stop bits). After that the host does nothing.
The guard time is two IDLE bits (three at 3.33 MHz, where the store's
answer takes part of a cycle). The watchdog takes the program back to its
start when PDI_CLK has stopped for 102 us, which is the manual's "the PDI
is switched off", and is what puts it back in step.

Judged by sigrok for three seeds at 3.33 MHz, twelve reads each
(`LDS 0x0305 0x7c` and so on), against `PdiProgrammer`, with no
collision. A memory image without parity bits gives `Parity error`.

What it is not: it takes any three characters as that instruction, checks
no parity on the way in, knows no BREAK, no pointer, no REPEAT, no
control and status registers, and cannot store. It is a demonstration
that the direction works and that looking up serves it, not a PDI.

Its rate is set by the pads: the chip's bit is on the pad four clocks
after PDI_CLK fell (two of the synchroniser, one of `wait`, one of
`out`), and it must be there before PDI_CLK rises. At 4 MHz the bench's
programmer reads wrong (`test_second_role_too_fast`). `INPUT_SYNC_BYPASS`
might buy two clocks; I did not try it.

## What I could not do, and what the chip would have needed

- **Answers longer than 15 characters.** The count comes with the
  character in a 16-bit word (4 + 8 + 4 bits), because the store's words
  are 16 bits. A count in a word of its own costs a `pull` and an `out`
  more and a test for which kind of word it is, and the program has two
  instructions left of 32, in a layout where every path must alternate
  between the two levels of PDI_CLK. Needed: a few more instructions, or
  store words of 32 bits.
- **Parity of an answer checked by the chip.** The CRC unit could do it
  (`CRC_OK`), but a program has one JMP pin and this one needs it for
  PDI_DATA. Left to the host, which gets the nine bits.
- **A whole PDI in the second role.** Taking a character is 11
  instructions and sending one 10, and there is no call and return: a
  decoder for eight instructions with one to nine characters each does
  not fit beside them in 32. Two machines with a FIFO link might do more;
  I did not try for lack of time. Storing (STS, ST) cannot be done
  without the host at all, because looking up never writes the store.
- **BREAK before the judge.** Not the chip's: the decoder's exception.
- **The enabling sequence's first step** (PDI_DATA high for longer than a
  reset pulse before PDI_CLK moves, and PDI_CLK moving within 100 us) is
  the host's timing, not the program's. The two instructions that are
  left could count ticks, but a count of ticks is a different time at
  every divider and cannot keep both bounds at all rates, and the manual
  leaves the length of a reset pulse to the device's data sheet. I left
  it with the host and say so.
- Not done and not needed by the manual's programmer: detecting a
  collision; looking at the stop bits of an answer.

## Messages from the organising session

One, after the stop, about the tools: the process that ran the session
had stopped at about 22:36 UTC and been restarted, through a fault of the
tools; carry on; files as left, a running command may have been cut off;
the minutes lost do not count; run `date -u` and note the stop and the
restart here. Nothing about the chip or the protocol.

Ended 2026-12-11 22:44:28 UTC (`date -u`, last command): 39 minutes after the start, the stop of about one minute included.
