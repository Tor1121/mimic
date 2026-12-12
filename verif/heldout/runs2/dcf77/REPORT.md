# dcf77 (the PTB's time signal on 77.5 kHz): report of the held-out run, second round

Started: 2026-12-11 22:05:23 UTC (the first `date -u`).
Finished: 2026-12-11 22:47:05 UTC (the last `date -u`). About 42 of the 90 minutes were used, the stop of about a minute included.

The tests take long on this computer, which other work was loading: 7.5 minutes for the 17 on the slow-clocked model and 9.5 minutes for the 2 at 40 MHz, run side by side.

The process that runs the session stopped at about 22:36 UTC and was restarted (a fault of the tools, the organising session said; its message is the only one I received). I ran `date -u` on return: 22:37:05. Nothing was lost: the test run that was going had finished, and I started it again anyway for the files as they are now.

## Verdict: Speaks it

sigrok's `dcf77` decoder at the pinned commit, unmodified, reads the pad from the reference model and reports every one of the 59 marks and every field (minute, hour, day, weekday, month, year, zone, announcements, three parities "OK") of three minutes drawn from a seed, as they were sent. Four transmitter programs made wrong on purpose, a wrong receiver and a wrong driver are not accepted.

The verdict has one limit, and the reader should weigh it:

- **The three contents were not run at a 40 MHz clock.** A minute of this signal is 2,400,000,000 clocks at 40 MHz, and the model does about 45,000 clocks a second on this computer: 15 hours a minute. The three-content tests run the model as a chip clocked at 1,280 Hz with a divider of 2. At 40 MHz the divider is 62,500. The tick (1.5625 ms), the programs' words and every count of ticks are the same; only the `CLKDIV` register differs.
- **What was run at 40 MHz** with the divider 62,500: the first mark of a second, once as a 0 and once as a 1. The pad is high for exactly 4,000,000 clocks (0.1 s) and exactly 8,000,000 clocks (0.2 s).

## What was written

| File | What |
| --- | --- |
| `dcf77.pio` | `dcf77` (the transmitter, 6 instructions) and `dcf77_rx` (the receiver, 13 instructions) |
| `driver.py` | `frame()` and `parse()` (the 59 marks from a time and back), `Dcf77Tx`, `Dcf77Rx` |
| `test_dcf77.py` | 19 tests |
| `run_all.log`, `run_40mhz.log` | the last run of the tests: 17 on the 1,280 Hz model, 2 at 40 MHz |

Machines taken: one for each role, each with its own program memory. Two machines stay free.

**The signal on the wire.** The specification describes a carrier whose amplitude drops to 25% at the beginning of each second, for 0.1 s (a 0) or 0.2 s (a 1), and not at all in the 59th second. The programs speak the level a demodulator gives: the pad is high while the carrier is reduced. The specification names no logic level, so the polarity is my choice. I chose it before running the decoder; the decoder turned out to want it (inverted, it prints only `Invalid bit timing`).

**The transmitter.** One tick is 1.5625 ms, so `[31]` is 50 ms and a second is twenty instructions' worth. The host gives two bits for a second: the level of the first 0.1 s and the level of the second 0.1 s. `1,0` is a 0, `1,1` is a 1, `0,0` is the second without a mark. After 0.2 s the program puts the pad low itself and counts out 0.8 s. What the marks mean is the driver's business; the program makes seconds.

**The driver** builds a minute from the specification's table: mark 0 always 0, marks 1 to 14 reserved, antenna, zone change, zone (0,1 = MEZ; 1,0 = MESZ), leap second, start bit 1, then BCD with the lowest weight first and the three even-parity marks.

## The store

Used, for one thing: feeding the transmitter with no host.

- A stream out of the store (`STREAM_TX`) fills the machine's queue. The store's words are 16 bits, so a word carries six seconds (12 bits, autopull at 12) and a minute is ten words. The 1,024 words hold 102 minutes.
- `test_three_minutes_from_the_store_with_the_host_silent`: the host writes 32 words and starts the stream, then does nothing for 196 seconds. The wave is right to the clock and the decoder reports the three minutes.
- Fed by the host instead, a word carries 15 seconds and a minute is four words; the joined queue of eight holds two minutes.

Pages, looking up and the four data lines of the host port were not used. Nothing here needed them: the host owes the chip four words a minute.

Of the chip's other additions, the receiver uses the stall watchdog (below).

## The rate

The protocol has one rate: a mark a second. That is the rate shown.

- At 40 MHz the divider is 62,500, a whole number, so nothing jitters.
- The divider's largest value is 65,536. This program therefore works up to a chip clock of 41.9 MHz. A faster chip would need a program with more ticks to the second and a counter for each stretch.
- The same six words run faster with a smaller divider, but there is no faster DCF77.

## What the decoder printed

First minute of seed 0xDCF77, host-fed. Sent: minute 59, hour 8, day 22, weekday 1, month 4, year 10, MEZ, zone change announced, backup antenna, reserved marks 0x23BB.

```
Bit 0: 0, Start of minute (always 0),
Bit 1: 1, Bit 2: 1, Bit 3: 0, Bit 4: 1, Bit 5: 1, Bit 6: 1, Bit 7: 0, Bit 8: 1, Bit 9: 1, Bit 10: 1,
Bit 11: 0, Bit 12: 0, Bit 13: 0, Bit 14: 1, Special bits: 10001110111011,
Bit 15: 1, Call bit: set, Bit 16: 1, Summer time announcement: active,
Bit 17: 0, CEST: not in effect, Bit 18: 1, CET: in effect,
Bit 19: 0, Leap second announcement: not active, Bit 20: 1, Start of encoded time (always 1),
Bit 21: 1, Bit 22: 0, Bit 23: 0, Bit 24: 1, Bit 25: 1, Bit 26: 0, Bit 27: 1, Minutes: 59, Bit 28: 0, Minute parity: OK,
Bit 29: 0, Bit 30: 0, Bit 31: 0, Bit 32: 1, Bit 33: 0, Bit 34: 0, Hours: 8, Bit 35: 1, Hour parity: OK,
... Day: 22, Day of week: 1 (Monday), Month: 4 (April), Year: 10, Date parity: OK
```

(The whole of it is in `run_all.log`.) The other two, fields only:

```
Minutes: 46, Hours: 22, Day: 3, Day of week: 6, Month: 4, Year: 64, CET, both announcements active, parities OK
Minutes: 41, Hours: 7, Day: 15, Day of week: 6, Month: 2, Year: 17, CEST, both announcements active, parities OK
```

Three things about the judge:

- **It needs a missing mark first.** Until it has seen one it prints `Unknown bit n`. Every test therefore sends the last 15 seconds (12 from the store) of an earlier minute in front, and the comparison starts at the first whole minute.
- **It is lenient about lengths.** A transmitter whose marks are 0.052 s and 0.152 s is read as all zeros with every parity "OK", and a transmitter whose seconds last 0.5 s gets no output at all, not even a warning. So the decoder does not show that the lengths are the specification's. `test_the_wave_is_the_descriptions` does: every mark and every second to the clock, and it rejects both of those programs.
- **It names things the specification does not.** Mark 15 is its "call bit" (the specification: antenna bit), marks 1 to 14 its "special bits" (the specification: reserved), and weekday 1 its Monday (the specification gives weights and no names). The test compares numbers, not names.

## Programs made wrong on purpose

Each transmitter is the source with one line changed, fed the three contents of the first test.

| Change | The result |
| --- | --- |
| Every mark a long one (`out null` for the second `out pins`) | the decoder: three minutes of all ones: `Minutes: 85`, `Month: 25 (invalid)`, two parities `INVALID!` |
| A mark that never ends (`set pins, 1`) | the decoder: `Invalid bit timing` only, no minute |
| The first half of a mark cut short (marks of 0.052 and 0.152 s) | the decoder: three minutes of all zeros, parities "OK", `Start of encoded time != 1`; not what was sent |
| A second of 0.5 s (`set x, 4`) | the decoder prints nothing |
| Driver: digits highest weight first | the decoder: minutes with other numbers |
| Receiver: looks 0.05 s after a mark began | not the decoder's business. The receiver gives 59 ones for every minute; `parse` says not ok |

Also, with the right programs: one parity mark turned over (28, 35 or 58) makes the decoder print `Minute parity: INVALID!`, `Hour parity: INVALID!` or `Date parity: INVALID!`, and the driver's `parse` of what the receiver read says the same.

## The second role: the receiver

Tried, and it works on the model. `dcf77_rx` is 13 instructions on one machine.

- It waits for a mark, looks once 0.15 s after the mark began (high: 1, low: 0), and shifts the bit in.
- The missing mark is found by the **stall watchdog** set to 1,024 ticks (1.6 s): between two marks of a minute the program waits 0.85 s at most, across the 59th second 1.85 s. The watchdog sends it to `minute`.
- Y counts the marks. At `minute` the program pushes what is left and then a word made of Y's low eight bits over 24 ones. After exactly 59 marks that word is 0xC5FFFFFF; the driver gives a minute only then.
- Autopush is at 31 bits, not 32, so a word of marks always has bit 0 clear and cannot be taken for the minute's word. My first version pushed at 32 and used all ones as the minute's word. The wrong-receiver test, which reads every mark as 1, showed the two could be confused, and a test with a lost mark showed a count was needed.

Tests:

- The chip's receiver reads the chip's own transmitter: three minutes, compared bit for bit, while the decoder reads the same wire.
- It reads a signal the test builds from the specification, with marks of 0.1/0.2 s and also 0.08/0.22 s and 0.12/0.18 s (the specification gives no tolerance).
- A minute that lost a mark is dropped and the next one is read.

## What was not done, and what the chip lacks

- **The chip cannot keep the time.** It sends the minutes it is given. Going from one minute to the next means adding one in BCD with carries into the hour and the date and making three parities, and a machine cannot add. A host does it with no deadline to speak of (four words a minute), or works out 102 minutes ahead for the store. A chip that had to be a clock by itself would need an adder a program can step, or a much larger store.
- **An empty queue stops time.** The transmitter waits in its first `out` with the carrier full, and goes on when a word comes; the seconds after that are late by the wait. A real transmitter never waits. I did not write a version that keeps the beat and sends something by default.
- **The carrier itself.** The specification is about 77.5 kHz at 100% and 25% amplitude. The pads are digital, so an amplitude needs parts outside (a modulator, or two pads and two resistors). I did not write a program for the carrier and the decoder could not have judged one.
- **The phase modulation.** The specification describes a pseudo-random phase keying of the carrier, experimental in 1984. Not attempted.
- **A leap second.** The specification says a minute can have 61 seconds and announces it in mark 19; it does not say what is sent in the added second. `symbols()` takes any list of seconds, so the driver can send whatever that is, but I wrote nothing for it.
- **Left open by the specification, and so by the driver:** whether a minute's code names that minute or the next, and which weekday is 1. The caller decides.
- **The receiver has no filter.** A glitch counts as a mark. The count of 59 rejects such a minute; nothing repairs it. A real receiver's output is noisy, and this was tested only on clean signals.
- **Not run:** the SPI port (at the model's 1,280 Hz its timing would mean nothing; at 40 MHz the host owes four words in a minute of 2.4 thousand million clocks), the Verilog and the gate-level netlist. Everything here is the reference model.

## What was not touched

- Nothing in `src/`, `sw/mimic/model.py`, `store.py`, `isa.py` or `asm.py`; `sw/tests/test_heldout_2.py` passes. `git status` shows only `verif/heldout/runs2/dcf77/` as new.
- I did not read the decoder's source. I ran `sigrok-cli -P dcf77 --show`, which prints the decoder's own list of annotations and its description, and I ran the decoder on waves from the model.
- The specification was read through the fetch tool, which gave me its account of the page (three questions), not the page's text; quotations in `dcf77.pio` are as the tool gave them. I used no other description and nothing from memory about the protocol. What the specification did not say, I left open (above).
- One slip: to see whether my test was still running I listed processes with their command lines, and the list included commands of other sessions on this computer. I used nothing from it.
- Two scratch files of mine were deleted. One of them was first written to `/tmp`, outside the copy; it failed there without running the model and was moved into this directory before it ran.
- The file-writing tool refused `REPORT.md`; it was written with a shell command, as the assignment allows.
