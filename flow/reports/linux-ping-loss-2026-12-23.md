# Which receiver lost the Linux pings? · 23 December 2026

**All five failing jobs ran the old FIFO program.** In live reproductions
the host was still sending the preceding reply when the next request
arrived. It rearmed too late and read only the tail of that request.
The fault is in the old host program and driver, which shared a queue
and CRC unit between receive and transmit. This is the
[previously diagnosed FIFO problem](ping-second-reply-2026-12-17.md).
The fix is already on main. Keep the one-second interval and require all
five replies.

## What ran

I checked the checkout hash in each job log and read the files at that
hash. In a sample of 28 completed Linux jobs on pushes (runs 51254992621
through 51417143152), 22 used FIFO and six used the store. The five
failures match the reported sequences and times.

| Linux job | Checkout | First reply (ms) | Missing ping |
|---|---|---:|---:|
| 158767818432 | `34c8e2fa` | 1592 | 2 |
| 158765956095 | `3a984c25` | 1089 | 2 |
| 158757510595 | `3839a8c4` | 1087 | 2 |
| 158757064460 | `f16a88cc` | 1074 | 2 |
| 158401927432 | `5ef9cf27` | 1234 | 4 |

All five have identical trees for `verif/linux`, `sw/board`, `sw/mimic`
and `sw/tests`. In each, `verif/linux/tap_ping.py:225` calls
`eth_ping.run(..., wait=line.step)`. At `sw/board/eth_ping.py:100` that
function constructs `Ethernet` unconditionally. Lines 112–113 call
`send` **before** `listen`. None has commit `db9941b` in its ancestry.
The log counts agree in each case — five echo requests reached the line,
the host logged four answers and the pins produced four echo replies.
The plain IPv4 step passed in all five jobs.

On main at `42661fd8`, [the caller](../../verif/linux/tap_ping.py#L224)
passes `store=True` and [the loop](../../sw/board/eth_ping.py#L102)
selects `ConcurrentEthernet`. The four passes over one second included
three FIFO runs (1138, 1217 and 1316 ms) and one store run (1192 ms).
The first round trip includes ARP and queued traffic. Its duration alone
cannot tell which frame reaches the receiver during a reply.

## Two live failures

I ran the ping code from `34c8e2fa` in disposable Linux network namespaces
with IPv6 enabled on a real TAP, five pings, the default interval and the
direct register bus. Of 30 FIFO trials at several speeds, three lost
only ping 2 and five lost only ping 4. The two captures below used a
150 µs wall-clock sleep before each call to `Line.service` alongside two
other runs. This slows the model while Linux keeps time. It adds no
model clocks or host reads and preserves the cable gap.
The first replies took 1554 and 1574 ms.
In 30 separate runs of main with 0, 0.6 or 1.5 ms sleeps per service,
all five pings passed every time (first replies 886–2120 ms).

* **Ping 2.** The host finished reading ping 1 at 18034. Reply 1 drove
  the pins from 18102 for 3536 clocks. Ping 2 reached the decoder at
  18624, **1804 clocks before rearm**. The host got 41 of 98 bytes,
  marked bad. The next input reached the decoder at 22592.
* **Ping 4.** A neighbour solicitation followed ping 1 and absorbed
  the overlap. Ping 2 survived. Later, ping 4 was ready as ping 3 went
  onto the cable. Reply 3 started at 36430. Ping 4 reached the decoder
  at 36992, **1764 clocks before rearm**. The host got 42 of 98 bytes,
  marked bad. Ping 5 succeeded.

In both cases machine 0 was parked at PC 1. Replay shows machine 3 owned
the CRC unit and incoming bits were overwritten before rearm. The host
correctly discarded the damaged frame. Each lost ping was the **first**
arrival after the request being answered. There was no intervening unread
frame to fill a store slot and no reply on the pins for the test to miss.
In both traces IPv6 frame seven was a router solicitation after
reply 5, while the process was still waiting. It could not cause either loss.

## Frame and host clocks

These are local captures. The job logs have no per-frame clocks.
All times below are 40 MHz model clocks (25 ns each).

* **TAP** records when the line first read the kernel frame. **Queue** is
  the call to `Cable.send` after the line became free. The preamble follows
  384 clocks later. **RX** is the decoder's start event after the delimiter.
* **Read** is when `_received_bits` returned a length for FIFO readout.
  **Poll** is the completed host read. Bad results include the returned
  byte count excluding FCS. **Arm** is the return from `listen` after
  raising IRQ 5. Initial arm was 460 for FIFO and 449 for store.
* The final column gives the store replay on the same wire schedule.
  All 13 reads were intact in each replay. Reply pairs give the first
  driven TX sample (zero-based) and the line's delivery to the peer.
* MLD denotes a multicast listener report (90 bytes), NS a neighbour
  solicitation (86) and RS a router solicitation (70). ARP was padded
  from 42 to 60 bytes. Each echo was 98 bytes.

### Lost ping 2

| Frame | TAP | Queue | RX | Read | Poll | Arm | Store poll / arm |
|---|---:|---:|---:|---:|---:|---:|---:|
| MLD | 255 | 255 | 896 | 3960 | 4010 | 4011 | 4038 / 4040 |
| ARP | 575 | 3967 | 4608 | 6719 | 6755 | 7850 | 6795 / 6797 |
| MLD | 1727 | 6719 | 7360 | 10426 | 10468 bad (74) | 10469 | 10495 / 10497 |
| NS | 2047 | 10431 | 11072 | 13969 | 14017 | 14018 | 14082 / 14084 |
| Ping 1 | 9151 | 14015 | 14656 | 17980 | 18034 | 20428 | 18083 / 18085 |
| Ping 2 | 15295 | 17983 | 18624 | 21948 | 21974 bad (41) | 21975 | 22079 / 22081 |
| MLD | 16575 | 21951 | 22592 | 25673 | 25723 | 25724 | 25732 / 25734 |
| RS | 16575 | 25663 | 26304 | 28696 | 28736 | 28737 | 28834 / 28836 |
| MLD | 22335 | 28735 | 29376 | 32435 | 32485 | 32486 | 32559 / 32561 |
| Ping 3 | 28351 | 32447 | 33088 | 36382 | 36436 | 38830 | 36493 / 36495 |
| Ping 4 | 42367 | 42367 | 43008 | 46290 | 46344 | 48738 | 46452 / 46454 |
| Ping 5 | 55615 | 55615 | 56256 | 59564 | 59618 | 62012 | 59694 / 59696 |
| RS | 73919 | 73919 | 74560 | 76996 | 77036 | 77037 | 77062 / 77064 |

| Reply | FIFO TX / TAP | Store TX / TAP |
|---|---:|---:|
| ARP | 6804 / 9151 | 6842 / 9215 |
| 1 | 18102 / 21695 | 18150 / 21695 |
| 2 | — | 22146 / 25727 |
| 3 | 36504 / 40063 | 36560 / 40127 |
| 4 | 46412 / 49983 | 46520 / 50111 |
| 5 | 59686 / 63231 | 59762 / 63359 |

### Lost ping 4

| Frame | TAP | Queue | RX | Read | Poll | Arm | Store poll / arm |
|---|---:|---:|---:|---:|---:|---:|---:|
| MLD | 191 | 191 | 832 | 3894 | 3944 | 3945 | 3971 / 3973 |
| ARP | 575 | 3903 | 4544 | 6653 | 6689 | 7784 | 6728 / 6730 |
| MLD | 1279 | 6655 | 7296 | 10360 | 10402 bad (74) | 10403 | 10428 / 10430 |
| Ping 1 | 9087 | 10367 | 11008 | 14299 | 14353 | 16748 | 14429 / 14431 |
| NS | 9535 | 14335 | 14976 | 17938 | 17958 bad (30) | 17959 | 18011 / 18013 |
| Ping 2 | 12799 | 17919 | 18560 | 21855 | 21909 | 24304 | 22012 / 22014 |
| MLD | 20287 | 21887 | 22528 | 25560 | 25582 bad (34) | 25583 | 25665 / 25667 |
| RS | 20287 | 25599 | 26240 | 28687 | 28727 | 28728 | 28767 / 28769 |
| MLD | 21631 | 28671 | 29312 | 32360 | 32410 | 32411 | 32492 / 32494 |
| Ping 3 | 22847 | 32383 | 33024 | 36307 | 36361 | 38756 | 36426 / 36428 |
| Ping 4 | 32383 | 36351 | 36992 | 40276 | 40302 bad (42) | 40303 | 40422 / 40424 |
| Ping 5 | 42303 | 42303 | 42944 | 46245 | 46299 | 48694 | 46361 / 46363 |
| RS | 59839 | 59839 | 60480 | 62886 | 62926 | 62927 | 62992 / 62994 |

| Reply | FIFO TX / TAP | Store TX / TAP |
|---|---:|---:|
| ARP | 6738 / 9087 | 6776 / 9151 |
| 1 | 14422 / 17983 | 14496 / 18047 |
| 2 | 21978 / 25535 | 22080 / 25663 |
| 3 | 36430 / 39999 | 36494 / 40063 |
| 4 | — | 40490 / 44031 |
| 5 | 46368 / 49919 | 46428 / 49983 |

## Repeat without a device

The [test](../../sw/tests/test_linux_ping_loss.py) replaces just the TAP
peer with the recorded [ping 2](../../sw/tests/data/linux_ping_2.txt)
and [ping 4](../../sw/tests/data/linux_ping_4.txt) inputs. Each row holds
the TAP read clock, cable enqueue clock and original bytes. Echo 1 waits
for the ARP reply. The store delivers ARP 64 clocks later in both cases
while the cable is busy, so every enqueue clock stays the same.
The test runs past the last frame even if a reply is missing.

From the repository root with pytest installed, run the first command
for the model. The next two add the compiled Verilog check.

```sh
(cd sw && python -m pytest -q -s tests/test_linux_ping_loss.py)
make -C verif/replay
(cd sw && PYTHONPATH=../verif/replay:. python -m pytest -p recorder -q -s tests/test_linux_ping_loss.py)
```

The FIFO controls reproduced both live traces, including RX starts,
poll completion, byte counts, verdicts, rearms and transmitted bursts.
The store rearmed before each reply and answered 1–5 in order in both
cases. The test decodes the pins, checks the preamble, FCS, IP and ICMP
checksums and compares the replies with the requests. All four cases
matched Verilog on pad levels, enables and bus reads over 307,680 clocks.

## Smallest fix for a branch still using FIFO

Bring over the Ethernet changes from `db9941b`. The old loop has no
`store` argument. The driver needs the separate receive store and a
host-supplied transmit FCS so reception can keep the CRC unit. Rearm
after copying the frame and before composing the reply. Select that path
explicitly in the TAP caller. Main already does this.

I applied only the following patch in a scratch copy of `34c8e2fa`.

```sh
git diff db9941b^ db9941b -- sw/board/Makefile sw/board/programs.py \
  sw/board/eth_ping.py sw/examples/ethernet_tx_fcs.pio \
  sw/mimic/drivers/ethernet.py verif/linux/tap_ping.py
```

With `test_ping_second_reply.py` and `test_ping_store.py` from `db9941b`
plus the new test and captures, all four replay cases passed there.
A live IPv6 run with the same 150 µs slowdown answered all five (first
reply 1458 ms). No change to the Linux pass criterion or the chip is needed.

## What remains unchecked

The exact traffic and receiver state of the five historical jobs cannot
be recovered from their summaries. The captures demonstrate a mechanism
for both missing sequences. They do not establish which bits each job
lost. I did not test physical hardware, SPI or every possible arrival
schedule. A third arrival before store readout and rearm remains a
[documented limit](ping-second-reply-2026-12-17.md#receiving-during-a-reply).
