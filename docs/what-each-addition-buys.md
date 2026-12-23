# What each addition buys

> **[E1 rehearsal](adopting-e1.md) · Do not merge.** E1 can recognize two independent pad patterns in parallel. The original address experiment uses only the first. Earlier build and board results belong to their recorded revisions. [E1 physical record](adopting-e1.md#physical-record).

| Addition | Same job on Mimic | With it | Without it |
| --- | --- | --- | --- |
| FIFO links | Send 144 Ethernet bytes without the store | 0 host writes after launch | 30 host writes after launch |
| Store | Send 1,514 Ethernet bytes | 1 machine, 0 writes after launch | 4 machines, 343 writes after launch |
| CRC unit | Send 6 bytes over HDLC | 2 queue writes | 3 queue writes |
| Line coder | Send 30 bytes that need stuffing | 9 queue writes | 10 queue writes |
| Pin comparator | Answer a bus address | 4 instructions, 5 clocks | 32 instructions, 4 clocks |
| Stall watchdog | Recover after a keyboard stops mid-frame | 6 instructions | 8 instructions |
| Ethernet receiver | Receive 1,518 bytes with a faster sender | 761 store reads after the frame | 1,526 raw reads starting during the frame |

These are comparisons of programs on this chip. They do not measure a real
RP2040 with its CPU. Both versions ran on the model and in Verilog replay.
The replay checked driven pins, output enables and host reads every clock.
The host had direct register access. We count queue transfers separately
from setup and status polling. A working alternative shows what we tried,
without proving a lower bound.

## Reply deadlines

**Both jobs still worked with either unit switched off.** Every good
frame got an acknowledgement (ACK) on time. The smallest margin is
the number of clocks the latest reply could have slipped and still
met its deadline. A free machine can run another program, subject to
the other [shared resources](running-together.md).

| Reply | Program | Earliest–latest ACK start (clocks) | Smallest margin (clocks) | Machines free |
| --- | --- | ---: | ---: | ---: |
| Low-speed USB | Full device driver | 91–98 | 110 | 0 |
| Low-speed USB | Both units | 71–74 | 134 | 3 |
| Low-speed USB | CRC off | 75–78 | 130 | 2 |
| Low-speed USB | Line coder off | 82–85 | 123 | 3 |
| CAN | Both units | 1–7 | 28 | 3 |
| CAN | CRC off | 1–7 | 28 | 2 |
| CAN | Line coder off | 2–3 | 32 | 3 |

At 48 MHz we moved the start a clock at a time through a whole bit,
covering 32 USB starts and 48 CAN starts. At every start we tried two
messages, including one with long runs of ones. We checked the bytes
the chip received and the ACK it drove on the wires. Flipping the last
check bit silenced the reply. The chip's host stayed idle throughout.

**USB.** The [device](../sw/examples/usb_device.pio) received a SETUP
token and 8 bytes of data. From the return to idle at the end of the
data packet, the first ACK edge must come 64 to 208 clocks later.
We tried a descriptor request and an all-ones payload to force bit
stuffing. The full driver handles other transactions too. The remaining
USB rows use programs written just for this exchange.

Without the CRC unit a second machine calculated the check as the bits
arrived. Without the coder we compared the token's wire levels, decoded
changes in level, skipped inserted bits and sent a pre-encoded ACK.
Both alternatives loaded 2 program pages from the store. Without the
coder, that let one machine recognize the token, read the data and send
the reply in turn.

**CAN.** The [receiver](../sw/examples/can.pio) took a frame carrying
2 bytes. Count from the start of the ACK slot. The sender samples at
clock 36 using the previous clock's bus level, so the receiver must
pull the bus low by clock 35 and hold it through that sample.

Without the CRC unit a second machine used all 1,024 store words as a
table to update the check on each bit. Without the coder a loop counted
equal bits and skipped each inserted bit. It sampled earlier and left
more time for the reply, but needed the payload length in advance.

These [trials](../sw/tests/test_deadlines.py) use clean signals at the
nominal rates. The replacements handle a single exchange after arming.
They do not establish tolerance to clock drift, jitter or back-to-back
traffic.

## FIFO links

[The Ethernet sender](../sw/examples/ethernet_tx.pio) needs 39 queue words
including the counts and preamble. A FIFO sends the oldest word first.
With the links on, three other machines pass words along and the whole
frame fits before launch. With the links off, we joined the sender’s
queues and filled its shift register too. That held
9 words. The host supplied the remaining 30 as space opened. Both bursts
decoded correctly, including the frame check. If the store is free to use,
streaming 78 store words also avoids all mid-frame writes without links.

## Store

For the long frame, [the same sender](../sw/examples/ethernet_tx.pio) streamed
763 store words straight to its queue. Without the store we used every
machine, all the links and full-width transfers. Of 382 queue words,
39 fit up front. The host wrote 343 more in time to keep the wire running.
We could also use the sender alone if the host supplied 373 more words
after launch.

[The memory device](../sw/mimic/drivers/sda2506.py) also uses the store to
switch programs. A page holds the instructions for one part of the job.
We read a byte, programmed it, read it back and read a different
address. The device switched pages twice and needed 0 host transfers.
Our single resident program passed whole commands to a host holding the
image. It needed 4 command reads and 3 reply writes. Both returned the same
bytes. We shortened the programming pause and left erase out of this trial.

## CRC unit

A CRC is a check value calculated from the data. [The HDLC sender](../sw/examples/hdlc.pio)
appended it while sending. Without the unit, the host calculated the
check and packed it with the data. We shortened the sender’s length
header to 16 bits in both versions so data could share the first word.
For 8 bytes both took 3 writes. For 6 bytes the check pushed the host
version into a third word. The original sender also took 3 writes.
Packing the header and using the unit together brought that down to
2 writes. All versions sent identical bits.

## Line coder

HDLC inserts a zero after a run of ones so data cannot imitate a frame
boundary. We kept the check calculation on the host in both versions to
isolate stuffing. With all-zero data, both needed 9 writes. Changing
every data bit to one grew the body from 256 to 304 bits. We
packed those bits across word boundaries. That still took 10 writes,
against 9 when the coder inserted the zeros. The unmodified sender gave
the same wire bits.

## Pin comparator

[The address decoder](../sw/examples/address_match.pio) checks address and
strobe together. We tried all 32 input patterns. A table indexed by the
pins sets the answer while reading the next sample. It wins on speed at
4 clocks but fills all 32 slots. A smaller program took a single snapshot,
masked it and compared registers in 7 instructions. Its answer took
9 clocks at this phase. The hardware version took 4 instructions and
answered on clock 5. We held each pattern steady for 12 clocks.

## Stall watchdog

The watchdog can end a wait when an expected signal never comes.
[The DALI receiver](../sw/examples/dali_rx.pio) used it to find the ends
of messages of 8, 16 and 24 bits. Counting polls in a spare register
worked just as well. Both programs took 17 instructions at the tested rate.

[The keyboard receiver](../sw/examples/ps2_rx.pio) lost both following
bytes when we switched off the watchdog and cut a frame short after
5 bits. The original 8 instructions recovered both bytes with the
watchdog on. We then let the start bit shift in with the data and had
the host ignore it. Counting polls while the clock stayed high took
8 instructions. With the watchdog this shorter design needed only
6 instructions. Each design recovered both bytes. We assumed the clock
returns high when the sender stops.

## Ethernet receiver

[The receiver](../sw/examples/ethernet_store_rx.pio) follows the transition
in the middle of each bit. We gave a simpler sampler the frame length and
started it on the first rising edge. With matching clocks, 2 of 4 sampling
positions recovered the frame. With the sender 100 parts per million
faster, 0 did. The sample point drifts across the bit as the frame goes on.

The hardware delivered all 1,518 bytes including the check at both rates.
The host could wait until the end to read 761 store words of 16 bits,
including status. We also recovered both frames without the receiver by
recording every clock and following the transitions in software. The
host drained 1,526 words of 32 bits in batches during and just after
reception. This assumes a clean digital signal and a host fast enough
for that schedule.

---

[Run the comparisons](../sw/tests/test_additions.py) from the repository root.

```sh
make -C verif/replay
cd sw
PYTHONPATH=../verif/replay:. python3 -m pytest -q -p recorder tests/test_additions.py tests/test_deadlines.py
```

For combinations of drivers, see [what runs together](running-together.md).
