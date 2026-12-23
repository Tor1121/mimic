# Receive phase and retries on build 50136308829 and candidate-A

**Keep both input synchronizers enabled.** The stock USB device can
miss a valid request repeatedly on either layout. On candidate-A all
low-speed cases passed, but full speed still has a failing window at
both corners. A host retry sometimes helps when the clocks drift.
It cannot be relied on to rescue these windows.

For USB bring-up, try the [registered input program](../../verif/phase/registered.py)
below. It cleared every tested window without a silicon change. It is
an experiment for the control endpoint. Keep the stock driver results
visible and validate the new timing with the intended host before use.
For CAN and Ethernet keep the standard receiver and synchronizer settings.

## Which phases work

[Every phase and skew](receive-phase-50136308829.csv) ·
[Register measurements](receive-edges-50136308829.csv) ·
[Routed pin transactions](receive-pins-50136308829.csv) ·
[Repeat the runs](../../verif/phase/README.md)

The grid advances **10 ps** from the negative half-period to the positive
half-period. Zero means the first incoming transition coincides with a
rising edge at the chip clock pin. Negative means before that edge.
For USB the reference is D+ and positive skew means D− arrives later.
Select layout, corner, protocol, bit-time change in ppm, program and
skew in the phase table. Each row includes **both** endpoints
`lo_ps` and `hi_ps`, with every 10 ps step between them.

| Result | Observed sequence |
|---|---|
| P | Completed on the first attempt |
| MP | No ACK, then completed on the first ordinary retry |
| MMM | No ACK on any of three attempts, also none in the extended 12-attempt replay |

No case needed exactly two retries. “Persistent” here means all attempts
in this experiment failed. The finite run cannot rule out recovery with
a different host schedule. Counts are grid points, not probabilities.

### USB at nominal bit rates

These are **all persistent intervals** for the stock program at three
skews, in ps. Every other phase at those skews passed on the first try.
No nominal-rate retry rescued a miss. With clocks at an integer ratio
each repeated request lands at the same phase.

| Layout | Corner | Speed | −90 ps | 0 ps | +90 ps |
|---|---|---|---:|---:|---:|
| Main | Slow | Low | 50…580 | −40…580 | −130…580 |
| Main | Fast | Low | 410…560 | 320…560 | 230…560 |
| Main | Slow | Full | −40…670 | −40…580 | −40…490 |
| Main | Fast | Full | 320…650 | 320…560 | 320…470 |
| A | Slow | Low | None | None | None |
| A | Fast | Low | None | None | None |
| A | Slow | Full | 0…120 | −90…120 | −180…120 |
| A | Fast | Full | 260 only | 170…260 | 80…260 |

The [USB 2.0 specification](https://www.usb.org/document-library/usb-20-specification),
§7.1.3 and Table 7-12, gives a 100 ps cable skew limit.
The text says **less than 100 ps**. The totals below cover the 19
skews from −90 to +90 ps in 10 ps steps. Both signs of exactly 100 ps
are additional boundary tests in the CSV. This is cable propagation
skew, separate from output slew, hub jitter and single-ended thresholds.

### Which retries helped

Each USB cell below gives **first pass / recovered on retry / persistent**
for the stock program. The slower peer columns stretch the transmitted
bit time by 2,500 ppm at low speed and 500 ppm at full speed.

| Layout | Corner | Low, nominal | Low, slower peer | Full, nominal | Full, slower peer |
|---|---|---:|---:|---:|---:|
| Main | Slow | 77,976 / 0 / 1,197 | 49,248 / 0 / 29,925 | 38,380 / 0 / 1,197 | 28,441 / 9,272 / 1,864 |
| Main | Fast | 78,698 / 0 / 475 | 67,298 / 0 / 11,875 | 39,102 / 0 / 475 | 29,705 / 8,533 / 1,339 |
| A | Slow | 79,173 / 0 / 0 | 79,173 / 0 / 0 | 39,159 / 0 / 418 | 29,597 / 8,724 / 1,256 |
| A | Fast | 79,173 / 0 / 0 | 79,173 / 0 / 0 | 39,387 / 0 / 190 | 32,632 / 6,182 / 763 |

For example, on slow main at full speed, +500 ppm and zero skew,
**−3,740 ps recovers** and **−1,640 ps stays silent**. From −5,340
through −2,140 ps there was one miss, from −2,130 through −1,140 ps
there were only misses, and from −1,130 through +530 ps the first
retry worked. All other phases in that row passed immediately.

The peer sends a SETUP token to address 0x5a, endpoint 0, and DATA0
with the eight-byte descriptor request. A pass requires every ACK
symbol and the exact SETUP bytes from the driver. The clock is 24 MHz
at 1.5 Mbit/s or 48 MHz at 12 Mbit/s. Pins 2 and 3 are D+ and D− at
low speed, D− and D+ at full speed. On silence the host resends the
whole transaction every 192 peer bit times, a 137-bit request plus
room for response timeout and idle. There is no forced phase shift,
driver service or reset between attempts. At +500 ppm the next full-speed
start moves 8 ns modulo the chip period. A partially received packet
can affect the next attempt, so looking up a fresh start at the new
phase would give a different answer.

In the 950,000 in-range USB points, 866,315 passed immediately, 32,711
recovered and 50,974 persisted. The two boundary skews added 91,459
immediate, 3,204 recovered and 5,337 persistent points. The
[extended replay](../../verif/phase/persistence.py) repartitioned every
persistent interval for 12 transmissions. All 56,311 still failed.

### CAN and Ethernet

| Stock receiver | Clock | Per-corner phase range in ps | First pass | Retried or lost |
|---|---:|---|---:|---:|
| CAN, 1,000 ns bit | 24 MHz | −20,830…20,830 | 16,668 | 0 |
| CAN, 1,002 ns bit | 24 MHz | −20,830…20,830 | 16,668 | 0 |
| Ethernet, both layouts | 40 MHz | −12,500…12,490 | 10,000 | 0 |
| Ethernet, A tracking mode only | 48 MHz | −10,410…10,410 | 4,166 | 0 |

Counts sum both corners and the applicable layouts. CAN uses the mixed
receiver, the all-ones 29-bit ID and eight zero bytes from the
[original failure](slow-inputs-50136308829.md#can-sent-the-ack-too-early).
The peer checks the ACK at 75% of its bit and checks both neighboring
delimiters. The driver must receive that one frame with no errors.
The peer here has its own bit clock. The previous test rounded each
transition to a chip clock before driving RXD. Its original failure
remains in the build report. No ACK error triggered CAN retransmission
in this sweep.

Ethernet uses a 10 Mbit/s Manchester preamble, start delimiter, bytes
0…59 and FCS. Both clock edges feed the decoder. The driver must deliver
all 60 bytes and report good CRC. A damaged receive frame has no automatic
Ethernet retry. At 48 MHz only A has the tested tracking mode, enabled
by writing 2 to register 0x69 before listening.

## USB program experiment

On main a falling pin 2 can arrive a clock before rising pin 3.
For example, at slow, their last same-edge captures were +580 and
−50 ps. Between them the synchronized pair briefly reads both low.
That clears the NRZI history as if a packet ended. The opposite
split on A can also fool a full-speed test of the line. The
[previous trace](slow-inputs-50136308829.md#usb-lost-the-setup-token)
shows how one transition can lose a token.

Set `INPUT_SYNC_BYPASS = 0`. With a dedicated USB bus and the same
programs and pads as this test, substitute `Registered(bus, 2, full_speed)`
for the ordinary host passed to `UsbDevice`. Reserve PIN_MATCH for pin
2. The [bench](../../verif/phase/traffic.py) shows the device arguments.
No default software or RTL changed.

* The three listeners take pin 26 (previous synchronized pin 2)
  and pin 27 (current pair active). The delayed high preserves history
  during a one-clock false end on the falling data wire.
* Full speed checks the line again before declaring an end, moves the
  payload sample one clock earlier and uses fixed four-clock sampling.
  It gives up the stock adaptive data loop.
* The IN responder uses the four-tick program at either speed. At low
  speed divide by four and disable edge resynchronization on that machine.
  A virtual pin lacks the pad output-enable indication that suppresses
  following the device's own transmit edges.

The registered version passed on the first attempt at all **1,050,000**
USB grid points including the boundary controls. A separate
[control read](../../verif/phase/control.py) checked SETUP, IN with
the eight-byte DATA1 answer, and status OUT. It passed 288 times in
compiled RTL across both layouts' sources, all 16 fixed early/late
combinations for the four wire transitions and all eight low-speed
divider alignments. This extra test uses exact bit rates. The phase
CSV covers the receive transaction through its ACK and driver readback.

## What happened at the routed USB pins

All 102 USB examples using the two synchronized programs agreed with
replay. This includes the −3,740 and −1,640 ps cases above. At nominal
rates I also revisited the same selected phases while changing only
the bypass mask in the stock configuration. The [pin table](receive-pins-50136308829.csv)
shows the individual attempts. These counts are **selected examples**,
so their ratios do not estimate an error rate.

| Program and bypass mask | Low P / MP / MMM | Full P / MP / MMM |
|---|---:|---:|
| Stock, both synchronized | 20 / 0 / 5 | 18 / 4 / 9 |
| Registered input, both synchronized | 23 / 0 / 0 | 23 / 0 / 0 |
| Stock, bypass pin 2 (4) | 0 / 0 / 19 | 0 / 0 / 19 |
| Stock, bypass pin 3 (8) | 19 / 0 / 0 | 0 / 0 / 19 |
| Stock, bypass both (12) | 19 / 0 / 0 | 18 / 0 / 1 |

With both bypassed, slow main failed all three full-speed attempts at
−5,270 ps and zero skew. The synchronized stock program passed there.
Bypass changes which logic first sees the asynchronous signal.
The synchronized capture thresholds no longer apply, so there is
no replay prediction for those 114 examples. A passing digital bypass
case gives no protection against metastability.

## How the delays enter the sweep

The two designs are [build 50136308829](final-chip-50136308829.md)
at `e8f5b9d33c895dd88e15ae262dbe0a7f3bfc4f9c` and the
[finished second route of candidate-A](slow-inputs-50136308829.md#which-candidate-was-simulated)
from staged tree `b06032fa2defc2b9c8e01ffc9579eb1ba22b654e`.
The linked reports identify the netlists and extraction. Both use
nominal SPEF, slow maximum at 1.08 V and 125 °C and fast minimum at
1.32 V and −40 °C (fast SRAM library at −55 °C). The tools were
OpenSTA 3.1.0, Icarus 14.0 devel, cocotb 2.1.0.dev0+41564633
and Verilator 5.049 devel.

1. On each SDF-annotated netlist, [measure](../../verif/final/rx_capture.py)
   D, local CLK and Q at the actual first registers. Run both polarities
   from −4 to +4 ns in 10 ps steps on rising-edge pins 2, 3, 5 and 6 and
   falling-edge Ethernet pin 6. Require a single change from same-edge
   to next-edge capture for each path. The edge table keeps both sides
   of each crossing from 32,040 observations. The calibration clock
   period is 25 ns.
2. [Replay](../../verif/phase/sweep.py) the measured captures on the
   matching compiled core with the actual software and peer waveforms.
   Use the last measured same-edge offset as the cutoff and compute
   edge times in thirds of a ps. Each interval splits wherever any
   sampled input, retry or CAN peer sample could change. Check both ends
   and simulate each distinct sequence. Each fresh trial resets the
   core and loads the program via the register bus. This gives a
   full-period digital sweep without simulating SPI at every grid point.
3. Independently [drive the annotated pins](../../verif/final/rx_examples.py)
   through the SPI-configured chip for one point per distinct nominal
   capture sequence and a point per observed drift verdict. Use the
   nearest even-ps chip period and scale the peer by the same ratio.
   Re-arm after an exhausted transaction only between separate experiments.
   Compare the pin verdicts with replay and retain bypass-only measurements
   separately.

All **183** synchronized pin transactions matched replay, including
20 CAN and 61 Ethernet transactions. The other 114 pin runs tested
bypass. All eight annotated simulations passed delay readback and
rejected a planted 1 ns wire error. The audits checked 95,435 wires
and 92,572 unconditional paths on main and 97,970 wires and 95,141
paths on A.

As a [negative control](../../verif/phase/faults.py), at +5 ns phase
and zero skew I flipped one bit of USB token CRC5, CAN CRC15 or Ethernet
FCS before line coding. All 26 original cases passed. Every damaged
USB or CAN request went unacknowledged on all three attempts and each
damaged Ethernet frame failed the delivery check.

## Limits

A digital capture boundary has about one grid step of resolution.
Near it a physical flop can go metastable. These runs model unconditional
cell and wire delays, with no dynamic setup/hold checks, analog line
receiver, pad slew, cable loss, noise or random jitter. The replay assumes
the measured first-stage decisions carry through the synchronous core.
It uses behavioral storage and ideal clocked output observations.
Only the selected direct transactions include the complete routed output
and SPI paths. The tests cover the stated traffic, clock ratios, constant
skew and retry timing. They do not qualify other payloads, hub timing,
enumeration, clock tolerances, other endpoints or operation on a board.
