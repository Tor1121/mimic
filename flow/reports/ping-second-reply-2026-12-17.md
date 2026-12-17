# Where the second ping goes · 17 December 2026

**The modelled chip misses request 2 while it is answering request 1.**
Receiving and sending share a queue and a CRC unit. If the next ping
comes too soon, the host gets either the tail of the frame or all its
bytes with a failed check. The host correctly discards both. There is no second
reply on the pins for Linux to miss.

**The test's timing makes this intermittent.** Linux sends once per second
by the clock on the wall. In that second the simulation advances only a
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

## Repeat it offline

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
receiver claim the unit. The unchanged
[host](../../sw/board/eth_ping.py) answers the identical request.
The three runs also matched Verilog on pad outputs, enables and bus reads
for 225,075 clocks (`make -C verif/replay`, then from `sw` run the command
above with `PYTHONPATH=../verif/replay:.` and pytest option `-p recorder`).

## How often on a cable?

A one-second interval on a real 40 MHz chip is 40 million clocks. Two
ordinary once-a-second pings alone cannot produce this overlap. Bursts
can. At 10 Mbit/s the preamble through FCS takes (8 + 98 + 4) × 0.8 =
88 µs. The next preamble can legally start 97.6 µs after the first.
In a separate sweep of the first two pings (release clocks 16,768 to
19,904 in steps of 64), every start spacing from
99.2 through 172.8 µs lost the second (28 truncated, 19 intact but bad).
174.4, 176 and 177.6 µs passed. Removing IPv6 and keeping the same
99.2, 172.8 and 174.4 µs spacings gave the same outcomes.

That leaves roughly 76 µs of vulnerable legal starts per answered frame
of this size in this setup. For scale, 10 such isolated exchanges per
second would expose about 0.076% of wall time to an independently timed
next request. A burst can hit the window every time. This is a timing
estimate. Actual loss depends on traffic and host speed. In this replay
echoes 3–5 follow ignored IPv6 frames at the next opportunity and all
pass. Those frames require no reply. A board host over SPI can take much
longer to rearm. The [board record](../fpga/de10_standard/README.md#on-the-board)
reports 69/70 and 299/300 answered on one setup. It does not establish
why those two were lost.

## Choices for the owner

| Choice | Cost and coverage |
|---|---|
| Keep the live check as is | Preserves real Linux startup and burst exposure. Occasional red jobs and reruns remain. |
| Increase `--interval` for this leg, keeping five required | Two seconds adds about four seconds per run. A slower runner can still lose a ping. Increasing only the reply timeout cannot recover a discarded frame. |
| Pace requests by model time or wait for each reply with a bound | Makes the spacing repeatable. Requires harness work and removes some live burst coverage. The offline test still covers overlap. |
| Require the chip to handle overlapping traffic | Budget independent receive buffering and CRC state, host and program changes, verification and new area and timing checks. A larger single frame store alone still shares CRC and waits for rearming. |

The live check still requires all five replies in this leg. The choice remains open.
