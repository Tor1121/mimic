# am230x (Aosong AM2302 / DHT22 single-wire bus): report of the held-out run

Started: 2026-12-10 15:00:42 UTC (the first `date -u`).
Finished: 2026-12-10 15:27:32 UTC (the last `date -u`). 27 of the 90 minutes were used.

## Verdict: Speaks it

Both ends of the bus work, each as one program on one machine: the chip as the sensor (the answering side, which sends the content) and the chip as the MCU (the asking side). sigrok's `am230x` decoder at the pinned commit, unmodified, reads the wire from the reference model at a 40 MHz chip clock. It reports the bytes the test sent, for three contents drawn from a seed, and six programs made wrong on purpose are not accepted.

The verdict has one limit. The decoder also prints a humidity and a temperature, and the test does not compare those in the decoder's default setting. The specification I was given does not say how the bytes make a number (see "The specification and the decoder disagree on one point"). What is compared is every bit, every byte, the check-sum verdict, the start, the response and the end.

## What was written

| File | What |
| --- | --- |
| `am230x.pio` | `am230x_sensor` (25 instructions) and `am230x_host` (16 instructions) |
| `driver.py` | `Am230xSensor.set_reading(four bytes)`, `Am230xHost.request()` / `.reading()` |
| `test_am230x.py` | 13 tests, all passing; 3.5 to 5.5 minutes on this computer |

Machines taken: one for each role. The test that runs both roles on one chip takes two machines and 41 instructions; the other two machines are untouched.

The wire needs nothing beyond the PIO instruction set. Three of the chip's own additions are used:

- **Stall watchdog as a timer.** "The wire has been low for 512 us" is how the sensor finds a start. "No edge for 256 us" is how the MCU side gives up on a sensor that is not there.
- **A 32-word memory per machine.** 25 + 16 instructions would not share 32 words.
- **`FDEBUG`'s watchdog flag.** The host reads it for "the sensor did not answer".

How the sensor program works:

- `out pc, 1` jumps to address 0 for a 0 and to address 1 for a 1, so the length of a bit's high costs no register.
- X counts the 40 bits; Y holds 39, loaded by the driver.
- The 40 bits come from two FIFO words by autopull.
- It answers a start only if a whole reading (two words) is queued, tested with `mov x, status`.

## Timing, and the rate shown

The protocol has one speed, fixed by the data sheet in microseconds, so "the fastest rate" is that speed. Both programs run at a tick of 1 us (`CLKDIV` = 40 at 40 MHz), and every delay in the source is the data sheet's number. Measured on the model's pads, per clock:

| Part | Data sheet | The chip as sensor | The chip as MCU |
| --- | --- | --- | --- |
| Start low | at least 1 ms | accepts 512 us or more (tested: 1, 1.5, 3 ms) | 1025 us |
| Wait before the response | 20 to 40 us | 30.6 us | accepts 20, 30, 40 us (tested) |
| Response low, then high | 80 us, 80 us | 80, 80 us exactly | waits for the edges |
| Bit: low | 50 us | 50 us exactly | waits for the edges |
| Bit: high for a 0 | 26 to 28 us | 27 us exactly | reads 26, 27, 28 us as 0 (tested) |
| Bit: high for a 1 | 70 us | 70 us exactly | reads 70 us as 1; samples 48 us after the rise |
| After the last bit | not given | low 50 us, then lets go | not looked at |

A reading takes 4.3 to 6.1 ms on the wire (40 bits in 3.1 to 4.8 ms). In the test, readings follow each other about every 6.4 ms. The data sheet asks for 2 s between readings for the sensor's own sake; no program here enforces that. A 1 us tick needs only a 1 MHz clock, so at 40 MHz the chip has a factor of 40 in hand.

## What the decoder printed

Both roles on one wire, first of the three contents from seed 0xA230 (sent `7c 20 a8 74`, check-sum `b8`):

```
Start, Response,
Bit: 0, Bit: 1, Bit: 1, Bit: 1, Bit: 1, Bit: 1, Bit: 0, Bit: 0, Byte: 0x7c,
Bit: 0, Bit: 0, Bit: 1, Bit: 0, Bit: 0, Bit: 0, Bit: 0, Bit: 0, Byte: 0x20,
Humidity: 3177.6 %,
Bit: 1, Bit: 0, Bit: 1, Bit: 0, Bit: 1, Bit: 0, Bit: 0, Bit: 0, Byte: 0xa8,
Bit: 0, Bit: 1, Bit: 1, Bit: 1, Bit: 0, Bit: 1, Bit: 0, Bit: 0, Byte: 0x74,
Temperature: -1035.6 °C,
Bit: 1, Bit: 0, Bit: 1, Bit: 1, Bit: 1, Bit: 0, Bit: 0, Bit: 0, Byte: 0xb8,
Checksum: OK, End
```

- **Sent:** `7c20a874`, `28efe7df`, `7827b33d`. The chip's MCU side read the same three with the check-sum good.
- **Decoder's values for the three:** 3177.6 % / -1035.6 °C, 1047.9 % / -2659.1 °C, 3075.9 % / -1311.7 °C. They are not physical because the contents are random bytes, drawn so that every bit pattern is exercised.
- **A plausible reading:** for the bytes `02 8c 01 5f` the decoder printed `Humidity: 65.2 %`, `Temperature: 35.1 °C`, `Checksum: OK`.

The tests:

| Test | What it shows |
| --- | --- |
| Both roles on one wire | Three contents in at the sensor's FIFO, out at the MCU's FIFO; the decoder reads the wire |
| Both roles through the SPI port | The same, one content, with the drivers behind the chip's SPI port |
| Sensor role alone | Starts made by the test: 1 ms (the shortest allowed), 1.5 ms, 3 ms; three more contents |
| The wave is the data sheet's | Every level of an answer to the microsecond, so the program is right by the specification and not only within what a decoder tolerates |
| MCU role alone | A sensor modelled in the test from the data sheet, at both ends of its ranges; three more contents; the decoder accepts the chip's start |
| MCU role without a sensor | No reading, watchdog flag up, the next request works |
| A wrong check-sum | The right programs, check-sum off by one: the decoder ends `Checksum: not OK, End`; the chip's MCU side returns the bytes and "does not fit" |
| Five wrong sensor programs, one wrong MCU program | Below |

## Programs made wrong on purpose

Each is the source with one line changed, assembled and run like the right one.

| Change | The decoder printed (bits left out) |
| --- | --- |
| A 1 held as briefly as a 0 | `Start, Response`, `Byte: 0x00` five times, `Checksum: OK, End` |
| No response low | `Start` |
| A bit's low never let go | `Start, Response` |
| `out pc, 2` in place of `out pc, 1` | `Start, Response` |
| No last low after bit 40 | Everything up to the fourth byte; no check-sum byte, no `End` |
| MCU: start of 65 us, not 1 ms | Nothing; the chip's own sensor does not answer and the MCU side reads nothing |

The decoder is satisfied by the first row: it prints `Checksum: OK`, because five zero bytes sum to zero. Only comparing the bytes with what was sent rejects it, which is what the test does.

## The specification and the decoder disagree on one point

The copy of the data sheet I was given names the 40 bits as an integral byte and a decimal byte of humidity, the same pair for temperature, and a check-sum, highest bit first. According to the fetch tool it shows no worked example, no scaling and nothing about temperatures below zero. I asked the tool for those passages three times in different words, and each time it reported they are not in the document. I saw the tool's account of the PDF, not its pages, so "the document does not say" rests on that.

The decoder, by what it printed:

- **Default setting:** reads each pair as one 16-bit number of tenths, with the top bit of temperature as a sign.
- **`device=dht11` setting:** reports the first byte of each pair as the value, which is what "integral RH data" and "integral T data" say.

So I kept the chip's side neutral:

- The programs carry four bytes and a check-sum and take no side.
- The driver takes and gives the four bytes, not a humidity in percent.
- The test compares the decoder's bytes in the default setting. In the `dht11` setting it also compares the two values with the two integral bytes.

I did not write an encoder from a number to bytes. The one the data sheet's words suggest and the one the decoder's default expects are different, and nothing I was allowed to read settles it.

The data sheet also leaves open what follows the 40th bit. A bit's value is the length of its high, so something must end the last high. The sensor program pulls low for 50 us once more and lets go. I chose that before running the decoder; the decoder turned out to need it (the row "No last low" above).

## The second role

Tried, and it works; both roles are in the verdict. The answering side (sensor) is the one whose content the decoder reports. The asking side (MCU) contributes the start, which the decoder reports as `Start`. Its reading is compared with what was sent, against the chip's own sensor program and against a sensor modelled separately in the test.

## What was not done, and what the chip lacks

Nothing about the wire is out of the chip's reach. What remains is outside the wire or was left out:

- **The check-sum is made and checked by the host driver.** A PIO program cannot add, and the chip's CRC unit computes CRCs, not an arithmetic sum of bytes. It costs nothing here: the host has the four bytes before they are sent and after they are read, with no deadline. A chip that had to make or check such a sum with no host would need an adder that a program can step.
- **The chip measures nothing.** As a sensor it sends the reading the host queued. One start takes one reading, and with none queued it stays silent, where a real sensor always has a last measurement. I did not write "repeat the last reading" and did not establish whether it fits beside the rest.
- **The sensor accepts a start of 512 us or more**, not exactly "1 ms or more", because the watchdog counts in powers of two ticks. Every start the data sheet allows is accepted; a low between 0.5 and 1 ms, which it does not allow, is answered too. A watchdog period that is not a power of two would make it exact.
- **Not enforced:** one second of silence after power-up and two seconds between readings.
- **A queue filled in two halves.** A start that arrives between the two words of `set_reading` is not answered (by design: better silent than half a reading); the next start is.
- **Electrical:** the pad needs the bus's pull-up, and a sensor powered from 5 V needs a level the pad tolerates. Not modelled.
- **Not run:** the Verilog and the gate-level netlist. Everything here is the reference model, direct and through its SPI port.
- **Values, scaling, negative temperatures:** see the section above.

## What was not touched

- Nothing in `src/`, `sw/mimic/model.py`, `sw/mimic/isa.py` or `sw/mimic/asm.py`; `sw/tests/test_heldout.py` (the SHA-256 of the frozen files) passes.
- I did not read the decoder's source or anything under `/tmp/sigrok_src` or `/tmp/sigrok_judge`.
- I used no page about the protocol other than the data sheet, and no memory, past conversations or project documents.
- Outside `verif/heldout/runs/am230x/` the only new files in the repository are Python's and pytest's caches (`__pycache__`, `.pytest_cache`) from running the tests.

## One thing for whoever keeps the documents

`mimic-asm` refused my first label names: it said "unexpected 'zero'" for a label called `zero`. I renamed `zero`, `one` and `next` together without testing the other two. Which words cannot be labels is not in `docs/isa.md`.
