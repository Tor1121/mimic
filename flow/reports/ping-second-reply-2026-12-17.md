# Where the second ping goes · 17 December 2026

**The original ping program missed request 2 while the chip was answering
request 1.** The receiver and transmitter shared a queue and a CRC unit.
When the next ping came too soon, the host got either the tail of the
frame or all its bytes with a failed check. It correctly discarded both.
There was no second reply on the pins for Linux to miss.

**The new program answers all five on the same schedules.** The chip can
receive one new frame while sending a reply. A third request still goes
by if the host has yet to read the second and rearm reception. The
[comparison below](#receiving-during-a-reply) uses unchanged Verilog.

**The test's timing made the loss intermittent.** Linux sends once per
second by the clock on the wall. In that second the simulation advances a
fraction of a millisecond. Address resolution and IPv6 startup traffic can
delay the first ping without moving the second one's deadline. The
[line](../../verif/linux/tap_ping.py) checks the TAP every 64 chip clocks,
including during host accesses. It serialises incoming frames with a
9.6 µs gap after the cable is free, independently of outgoing traffic.
So requests never overlap each other on the wire, but a request can
overlap a reply. A faster run can finish the exchange in time.

## Evidence from the Linux job

| Verify run / job | Commit | IPv6 frames | First ping, wall time | Echo replies |
|---|---|---:|---:|---|
| 50103624950 / 154481524279 | `2db1f24` | 7 | 1,099 ms | 1, 3, 4, 5 |
| Same run, retry / 154578453795 | `2db1f24` | 6 | 905 ms | 1–5 |
| 50036198982 / 154246333763 | `ddb59f6` | 7 | 1,492 ms | 1, 3, 4, 5 |

In both failures the first round trip exceeded the one-second interval.
On the same-commit retry it fit. Each failed job shows a successful ARP
exchange, five echo requests on the line, four host answers to pings and
four echo replies decoded from the pins. Both passed all five without
IPv6 (first replies in 666 and 906 ms). Both used the register bus.
The slow-SPI exception for **first** ping loss after ARP does not apply.
The logs give counts and round trips only. They cannot tell us the exact
frame order or payloads. The overlap is the explanation supported by
the timing and the replay. Identifying the precise loss in either job
would require a trace of arrivals and receiver state.

## Original FIFO path

From `sw`, run `python -m pytest -q -s tests/test_ping_second_reply.py`.
The [test](../../sw/tests/test_ping_second_reply.py) replaces the TAP with
a timed source. It uses the same frame mix as the failures, with seven
representative IPv6 neighbour solicitations, one ARP request and five
numbered 98-byte IPv4 echoes. ARP resolution releases echo 1. Only the
release time of echo 2 changes. The real board loop runs
through all five, with time to drain even if a reply never comes.

| Ready at clock | Receiver detects echo 2 | Start spacing from echo 1 | What `poll()` gives the host | Replies decoded on TD |
|---:|---:|---:|---|---|
| 16,000 | 17,408 | 99.2 µs | 42 bytes, bad, 445 bits lost | 1, 3, 4, 5 |
| 19,712 | 20,352 | 172.8 µs | All 98 bytes intact, bad | 1, 3, 4, 5 |
| 19,776 | 20,416 | 174.4 µs | Same 98 bytes, good | 1–5 |

At 40 MHz, the decoder sees echo 1 at clock 13,440. Its reply drives
the output pair from clock 16,858 for 3,536 clocks. Machine 0
[parks](../../sw/examples/ethernet_rx.pio) after receiving it. While
[send](../../sw/mimic/drivers/ethernet.py) uses the shared queue,
machine 0 stays at PC 0 or 1. In the first case the decoder finds the
new frame but overwrites unread bits. The host raises flag 5 to listen
again at 19,184, partway through that frame.

In the second case machine 0 is already listening at PC 7. It tries to
enable CRC once. [Machine 3](../../sw/examples/ethernet_tx.pio) owns it
until clock 20,381, so the [model](../../sw/mimic/model.py) ignores that
write. Moving echo 2 just one service interval (1.6 µs) lets the
receiver claim the unit. The same
[host](../../sw/board/eth_ping.py) answers the identical request.
The three runs also matched Verilog on pad outputs, enables and bus reads
for 225,075 clocks (`make -C verif/replay`, then from `sw` run the command
above with `PYTHONPATH=../verif/replay:.` and pytest option `-p recorder`).

## Receiving during a reply

The board default and the Linux ping check now use
[`ConcurrentEthernet`](../../sw/mimic/drivers/ethernet.py), a
`StoreEthernet` variant. No chip change was needed.

1. [Machine 0](../../sw/examples/ethernet_store_rx.pio) keeps the hardware
   CRC and streams into store words 0–760, enough for 1,518 bytes with
   the frame check sequence (FCS), a tail word and the CRC verdict.
2. The host copies out the frame and rearms reception **before** computing
   the reply. It pads short replies to 60 bytes, then appends the reflected
   Ethernet CRC-32, low byte first.
3. Machines 1–3 stay linked for sending. Their 29 words hold a count,
   two preamble words and 104 bytes including FCS. [Machine 3](../../sw/examples/ethernet_tx_fcs.pio)
   sends all the bits as data without touching the CRC unit. This costs
   four bytes of reply space. A default ping fits (98 of 100 bytes before
   FCS). The host skips answers over 100 bytes even if the request fits
   in the store.

The [new test](../../sw/tests/test_ping_store.py) uses the same release
clocks, including release of ping 1 on the ARP reply. The new program
changes when that reply reaches the peer. In all three runs the receiver
detects request 2 **during** reply 1. At the earliest release the host rearms at
clock 17,020, reply 1 drives the pair from 17,086 for 3,536 clocks and
the receiver detects request 2 at 17,536.

| Request 2 ready | FIFO replies | Store replies |
|---:|---|---|
| 16,000 | 1, 3, 4, 5 | 1, 2, 3, 4, 5 |
| 19,712 | 1, 3, 4, 5 | 1, 2, 3, 4, 5 |
| 19,776 | 1, 2, 3, 4, 5 | 1, 2, 3, 4, 5 |

**Sweep.** In a separate pair of 98-byte pings, request 2's preamble
started 0–3,584 clocks after the transmit command in steps of 64 clocks
(1.6 µs). Reply 1 drove the pair from offset 4 for 3,536 clocks. All
57 positions, from just before to just after the burst, gave two intact
replies with good FCS and IP and ICMP checksums. This samples the whole
reply at the Linux harness cadence, without claiming every possible phase.

**One unread frame.** Request 2 starts 5 µs after the command. Request 3
starts 9.6 µs after the end of request 2's FCS. With the host read at offset
8,000, after both have ended, the store still holds request 2 intact.
Rearming finds no queued third frame. The decoded replies are 1, 2 and 4.
Reading instead at offset 3,800, in the gap, gives 1, 2, 3 and 4. The
fourth request checks recovery in both runs.

**Reproduce from the repository root** with pytest and Verilator installed.

```sh
make -C verif/replay
cd sw
PYTHONPATH=../verif/replay:. python -m pytest -p recorder -q -s tests/test_ping_second_reply.py tests/test_ping_store.py
```

The original tests keep the FIFO path. Board calls to `eth_ping.run(host)`
use the store. Supplying a `wait` callback retains the original simulation
timing unless `store=True` is passed, as in Linux. All 64 new cases
matched Verilog on transmit pads, enables and bus reads over 1,310,625
clocks. In a separate SPI check, MicroPython reproduced all 422
transactions recorded from the board loop under CPython for ARP and a
ping at eight chip clocks per bit. The SPI model accounts for transfer
time. This replay checks the register bus, without exercising the physical
SPI pins.

## How often on a cable?

A one-second interval on a real 40 MHz chip is 40 million clocks. Two
ordinary once-a-second pings alone cannot produce this overlap. Bursts
can. At 10 Mbit/s the preamble through FCS takes (8 + 98 + 4) × 0.8 =
88 µs. The next preamble can legally start 97.6 µs after the first.
On the old FIFO path, in a sweep of the first two pings (release clocks 16,768 to
19,904 in steps of 64), every start spacing from
99.2 through 172.8 µs lost the second (28 truncated, 19 intact but bad).
174.4, 176 and 177.6 µs passed. Removing IPv6 and keeping the same
99.2, 172.8 and 174.4 µs spacings gave the same outcomes.

That left the FIFO path roughly 76 µs of vulnerable legal starts per answered frame
of this size in this setup. For scale, 10 such isolated exchanges per
second would expose about 0.076% of wall time to an independently timed
next request. A burst can hit the window every time. This is a timing
estimate. Actual loss depends on traffic and host speed. In this replay
echoes 3–5 follow ignored IPv6 frames at the next opportunity and all
pass. Those frames require no reply. A board host over SPI can take much
longer to rearm. The [board record](../fpga/de10_standard/README.md#on-the-board)
reports 69/70 and 299/300 answered on one setup. It does not establish
why those two were lost.

With the store, the reply no longer defines the loss window. What matters
is the time from a completed reception to the next rearm. Even a frame
for another address occupies the slot. A 98-byte request plus FCS takes
51 store words, then two more for the tail and verdict. The 53 individual
40-bit SPI reads alone take 424 µs at 5 MHz or 2.12 ms at 1 MHz, before
polling, control writes and software delays. A closely spaced burst can
therefore still lose requests. The cable measurements above predate this
program. No loss percentage for the new path follows from them.

## Choices for the owner

| Choice | Cost and coverage |
|---|---|
| Keep the store path and the strict live check | One incoming frame during transmission, at the cost of 761 store words, host CRC work and a 100-byte reply limit. A burst can still fill the slot. |
| Use the FIFO path (`store=False`) | Frees the store and allows 104-byte replies with hardware CRC. Restores both original losses and the 100-byte receive limit before FCS. |
| Shorten readout or queue more frames | Faster host access narrows the gap. Multiple slots require space, frame boundaries and a way to rearm without waiting for the host. Two maximum frames alone exceed the 1,024-word store. |
| Space the live pings farther apart | Two seconds between pings costs about four extra seconds for five. It reduces contention in the test and leaves real burst handling unchanged. |

The live register-bus check still requires all five replies. Only the
SPI check allows loss of the first ping alone.
