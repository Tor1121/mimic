# LPC · non-blind second attempt

**Speaks part of it**. At 5 MHz the decoder recognizes both I/O and memory read cycles. It still labels write data as turnaround. Generating 33 MHz LCLK needs at least a 66 MHz chip clock.

The [first target](../../runs/lpc/REPORT.md) answered only I/O.
With that result known, this target follows LPC 1.1, 251289-001,
sections 4.2 and 5. One machine (14 instructions) selects four or
eight address nibbles from LAD2, takes them most significant first
and signals the end of the address. The other (32 instructions)
takes direction from LAD1, drives ready and handles the two data
nibbles least significant first. The host supplies the next read
byte in advance and drains the type, address and any written byte.
There is no store lookup or address filtering. Use only as the sole
target for these four cycle types.

For the three original draws at 5 MHz the decoder matched every
read annotation, including both turnarounds, for 13 I/O and 23 memory
cycles. In the corresponding writes it reported type and address,
then called the two data nibbles `TAR`. The original host bench,
extended with memory cycles, and the target agreed on every byte
without contention. Alternating writes and reads also worked at
8, 12, 16 and 40 chip clocks per LCLK period. Suppressing data broke
the read comparison. Omitting the driven turnaround reproduced the
round's `expected 1111` warning.

The host role ran again through the unchanged tests. Its two ticks
per LCLK period cap it at 20 MHz. This externally clocked target
also needs time to see an edge and change the bus. Neither reaches
the 33 MHz in table 1. The target still assumes the bench's frame
timing and prequeued data. I did not test this target with waits,
aborts, DMA, firmware or bus-master cycles.
