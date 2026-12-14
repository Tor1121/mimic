# HDMI-CEC

**Speaks it** by the round's pad and decoder test. Both roles ran on
`mimic.sim.Sim`. For three seeded messages the pinned decoder reported
every byte, the right EOM on every block and successful acknowledgements.
A change to one instruction made it reject the start. The claim covers
digital CEC frames. The limits below matter for use on a shared bus.

I used the [HDMI 1.3 CEC supplement](https://fpga.mit.edu/6205/_static/F24/default_files/CEC_HDMI_Specification.pdf),
especially CEC 4–7 and 9, Figures 3–7 and Tables 4–6, 13, 15, 18 and 22.

## What ran

| Machine | Program | Instructions | Job |
| --- | --- | ---: | --- |
| 0 | `cec_tx` | 32 | Wait for a free line, generate start and blocks, sample the line and ACK |
| 1 | `cec_start` | 31 | Check start low time and total time, signal the first data edge on IRQ 4 |
| 2 | `cec_rx` | 32 | Receive bytes, compare destination, extend ACK pulses when addressed |

Three machines together, 95 words. Machine 3 is free. The two assemblers
(`mimic.asm` and Pico SDK `pioasm`) agreed on all 95 words.

The test ties pads 0 and 1 to one pulled-up wire so the two endpoints
can sink it independently. Both output latches stay zero. Each clock the
bench feeds the resolved level back to both pads. The decoder gets this
pad input trace, one sample per clock. Nothing in the bench generates
ACKs for the seeded transfers. The tests also measure each pad's output
enable separately.

The fastest transmission shown is the nominal **416⅔ bits/s**. At
40 MHz the divider is 4,000 for SM0 and SM2 and 2,000 for SM1. A start
takes 37 ticks low and 8 released (3.7 and 4.5 ms low and total). Each
data bit takes 24 ticks or 96,000 clocks, low for 6 ticks for a one and
15 for a zero. The initiator sends eight bits MSB first and EOM, then
always sends a one for ACK. It samples at 1 ms. The follower resynchronizes
at each fall. It takes over an addressed ACK one tick after observing
the fall and releases at tick 15. The test checks the 350 µs response
deadline and the 1.3–1.7 ms release window. On broadcast the follower
leaves the line alone and the initiator expects a high ACK level.

The host gives SM0 a quiet-time count, then the store's TX stream feeds
one 16-bit word per block from address 0. The top bits carry the byte,
EOM, expected ACK level and a copy of EOM for the loop exit. IRQ 0 means
success and IRQ 1 means a conflict or wrong ACK. The RX stream writes up
to 512 blocks starting at address 32, with a header marker, byte and EOM.
`frames()` collects them and restarts a full stream. The four-word FIFO
buys the host about 96 ms at nominal timing when the stream fills.
No page changes, lookups, machine-directed addressed writes, `PIN_MATCH`
or four-line host transfers. The model used the direct register bus.

## Evidence

Seed `0xCEC`. The frame and section annotations from sigrok were

```text
40:47:4d:56
HDR: Playback_1, TV | OPC: SET_OSD_NAME | OPS: 0x4d, 0x56 | R: ACK
4f:82:40:00
HDR: Playback_1, Broadcast | OPC: ACTIVE_SOURCE | OPS: 0x40, 0x00 | R: ACK
40:90:01
HDR: Playback_1, TV | OPC: REPORT_POWER_STATUS | OPS: 0x01 | R: ACK
```

The same comparison rejected the first message when `nop [4]` became
`nop [15]` in the initiator. That stretched start low to 4.8 ms. Sigrok
printed `Invalid pulse: Wrong timing`, then `Expected START: BIT found`,
with no frame. The follower also ignored it and the sender saw no ACK.

Additional checks covered a poll (`40`, `PING`), a missing destination
(two `45` headers with `NACK` and no payload), a subsequent 14-operand
Vendor Command, a busy wire, consecutive messages, a dominant zero during
arbitration, a rejected broadcast and a receive-buffer boundary. A separate
initiator stimulus sent `04:46` (`GIVE_OSD_NAME`) to the follower at
address 4. Both extremes of start timing worked with alternating 2.05 and
2.75 ms data periods. A 4.9 ms total start was ignored.

## Reproduction

From the repository root with pytest and sigrok-cli on PATH, point
`SIGROKDECODE_DIR` at the `decoders` directory of libsigrokdecode commit
`71f451443029322d57376214c330b518efd84f88`. I used the unmodified decoder
from that revision with sigrok-cli 0.7.2 and libsigrokdecode runtime 0.5.3.

```sh
run=verif/heldout/runs3/cec/test_cec.py
python3 -m pytest -q -s "$run"
CEC_HZ=40000000 python3 -m pytest -q -s "$run" -k 'link or wrong_program'
```

The quick run uses a 100 kHz model clock and proportionally smaller
dividers, preserving wire times. The second command runs every chip clock
at 40 MHz for the three seeded messages and the negative control.

## Limits

- This is a link driver. Logical address allocation, opcode semantics,
  operand validation and application replies belong to a host. The
  follower acknowledges individual blocks and records traffic, including
  frames for other addresses. It does not apply backpressure on overflow.
- `send()` retries once. The quiet loop counts high samples after the
  host arms it. Tests check the Table 4 windows with prompt host service.
  Long host delays can miss a priority window. The initiator checks for
  contention after start release and on transmitted ones. It does not
  continuously monitor every released interval or automatically take over
  as follower on losing arbitration.
- The watchdog recovers after a missing edge. There is no CEC 7.4 short
  period error notification. A shared-bus implementation would need
  additional edge timing and error signalling logic, and coordination of
  arbitration loss with reception. I found no demonstrated need to change
  the chip. The spare machine was not tried for those jobs.
- The digital model assumes an ideal pull-up. Electrical limits, rise
  times and powered-off isolation in CEC Tables 1–2 need board-level
  verification. No hardware or RTL run is claimed.

## Run record

13 CEC tests and 10 round-three repository checks passed. All three
seeded cases and the malformed start also passed their respective checks
at 40 MHz. The task took about 10 minutes from checkout through testing
and reporting, excluding cloud startup. No organiser messages.
