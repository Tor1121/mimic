# Digital full-speed USB reply to an IN token

On endpoint zero with no data queued, **NAK starts at clocks 17–23
and STALL at 18–24** across all 128 matching addresses and all seven
SE0 widths. With eight low samples they start at 18 and 19 respectively,
as in the table below. Count the first J sample after the host's SE0 as clock one. Look at the registered outputs after each
clock. This is a digital result at four 48 MHz clocks per bit.

| Device state | Drives J from | First K | First SE0 | Back to J | Releases both pins |
| --- | ---: | ---: | ---: | ---: | ---: |
| No data ready | 12 | 18 | 82 | 90 | 94 |
| Stalled | 13 | 19 | 83 | 91 | 95 |

Count to the first driven K. The revised proof checks the tighter
[8–26 clock window](program-deadlines-2026-12-17.md#usb-reply).
For width `w`, the first J is at step `132 + w`. The first K stays
at step 158 or 159, so add `8 − w` to every table entry. The
[separate check from a captured prefix](program-deadlines-2026-12-17.md#follow-up-on-the-full-speed-receiver)
allows more starting states and includes queued DATA and ACK.
The monitor also checks every symbol of SYNC
and the handshake PID, the two SE0 bit times, one J and the release.
Both output enables must agree.

## What runs

The [runner](../../verif/formal/programs/usb_reply.py) assembles
[usb_device.pio](../../sw/examples/usb_device.pio) and loads it through
[UsbDevice](../../sw/mimic/drivers/usb_device.py) in full-speed mode
without retry or interrupt IN. It takes the two instruction images and
registers **after** the driver's full-speed transformations. The
[independent host](../../sw/mimic/peers_usb.py) builds the correct
CRC5, bit stuffing and NRZI waveform for every seven-bit address and
both expected replies. The runner checks each token against the value
the driver preloads into Y.

The [harness](../../verif/formal/programs/usb_reply.v) runs two actual
`mimic_sm` instances. It models the core's two input registers, the
line-active bit, registered IRQ updates and masked pad writes with SM3
last. D− is pad 0, D+ pad 1. The output latches start at J, both pins
released. Forced instructions preload the constants. After setup both
machines run at one tick per clock. The request starts on the raw pins,
with no assumption about decoding, matching or the IRQ being raised.

- The solver chooses any of 128 matching addresses and either value of
  the stalled flag. All requests are valid IN tokens for endpoint zero.
  Three addresses need a stuff bit. Shorter requests have one extra
  idle bit before SYNC, aligning the ends. The solver also chooses the SE0
  width from 3 through 9 samples before the return to J. During transmission the chip reads back
  its own drive.
- In both cover traces SM2 listens, compares the token, sees no complete packet and raises
  IRQ 0 at clock five. SM3 takes the WAIT at six. The independent
  instruction walk from WAIT to the first coded OUT takes 12 or 13
  ticks. The extra tick shifts the NAK half of Y away to expose STALL.
- No other writer, FIFO traffic, host access, subsequent token, new
  reset, bypass or IRQ source intervenes. The CRC send input stays off.
  SM0 and SM1 have no role in this reply. A separate four-machine run
  with the driver and model replays the 256 nominal cases on the core Verilog.

## Reproduce

From the repository root run `python3 verif/formal/programs/run.py usb`
with the [program proof tools](program-deadlines-2026-12-17.md#reproduce).
Omit the last argument for all four program checks.

[SBY](../../verif/formal/programs/usb_reply.sby) checks the 250 base steps
together with Yices and uses the full depth for induction. An independent
shift register counts the six setup edges and 240 running edges. After
that the proof requires both machines to stay at their idle waits,
IRQ 0 clear, lines released and the synchronized inputs at J indefinitely.
The finite transaction is entirely inside the base case. No periodic
request or eventual response is assumed.

The two BTOR covers use eight low samples and address 0 for NAK and 127 for a stuffed IN
followed by STALL. The checks below use depth 185. BTOR reports a
property one step after the monitor sample.

| In-memory change before the first coded OUT | NAK / STALL start in the model | Verilog result | BTOR bound |
| --- | --- | --- | --- |
| None | 18 / 19 | Both first K transitions reached | 165 / 166 |
| One NOP | 19 / 20 | Misses the exact first K at 18 | 165 |
| One NOP with delay 11 | 30 / 31 | STALL still at J at the protocol limit of 30 | 177 |

These copies keep the loop target on OUT. The extra instruction runs
once per response. The last check disables the exact waveform assertions
to test the turnaround limit alone. No shipped program changes.

### Full-core replay

To replay all 256 replies and the [three SPI boundary cases](spi-target-deadline.md)
against the Verilog with the normal driver and host accesses, run

```sh
make -C verif/replay
PYTHONPATH=sw:verif/replay python3 -m pytest -q -p recorder verif/formal/programs/test_replies.py
```

After the receiver fix this compared 183,960 clocks for USB and 700 for SPI, with zero
differences. Two SPI cases deliberately reproduce a late output that
the model and hardware agree on.

## Limits

This proves one correctly addressed IN request after setup at the nominal bit rate.
It does not prove a data reply, ACK after OUT or SETUP, rejection of
bad packets, arbitrary traffic history, retries, clock error, jitter,
metastability, pad timing, electrical compliance or operation on hardware.
