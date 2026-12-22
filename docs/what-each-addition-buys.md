# What each addition buys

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
PYTHONPATH=../verif/replay:. python3 -m pytest -q -p recorder tests/test_additions.py
```

For combinations of drivers, see [what runs together](running-together.md).
