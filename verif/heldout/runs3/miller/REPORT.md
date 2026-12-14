# Miller delay modulation

**Claim — Speaks it.** At 40 MHz, one machine transmitted raw bytes at
**10 Mbit/s**. The pinned sigrok decoder recovered all three seeded
payloads from the reference model's output pad. A one-instruction fault
changed the first decoded payload from `8915485d` to `9b55495d`.

## From the diagram to the pin

The source is [SNLA028, May 2004](https://www.ti.com/lit/an/snla028/snla028.pdf#page=22),
section 8.3 on page 22 and the delay modulation trace of Figure 20 on
page 23. A one changes the level halfway through the bit. A zero changes
it at the end only if the next bit is zero. Equivalently, compare the
current bit with the previous one at each boundary and change the level
only for `00`. This works across byte boundaries too.

`miller_tx` uses **16 of 32 instructions on SM0** and drives pad 12.
Four paths remember the previous bit and the resulting line level. Each
path takes four ticks. At the midpoint, `out x, 1` fetches the next bit
and side-set finishes the current one. A conditional jump tests X.
A jump with one delay tick drives the boundary if needed and chooses
the next path. Even the final stalled OUT applies its side-set, so the
last one gets its edge. The pad then holds its level. With divider 1,
each tick is 25 ns and each bit is 100 ns. The note specifies no fixed
bit rate.

The host preloads one byte per 16-bit store word, in the upper half.
`STREAM_TX` feeds the FIFO, with left shift and autopull every eight bits.
The host sends no levels or edge times. The driver supports 1 to 1,023
bytes per burst. Equal start and end addresses would disable a stream.
The tests use ordinary one-line SPI for setup and readback of each seeded
case, with the host silent during transmission. No store lookups,
addressed writes by a machine, page swaps, `PIN_MATCH`, four-line SPI or
hardware line coder are used.

## What was checked

The note defines a line code, with no request, reply or framing.
For the captures I chose high idle, MSB first, the figure's `00101101`
as a prefix, then the payload and eight zeros. The first falling edge
marks the boundary between the two leading zeros. The trailer supplies
a final boundary even when the payload ends in a one. Both are ordinary
data sent through the same encoder.

The bench uses `Sim(spi=True)` and passes pad 12 directly to sigrok at
one sample per chip clock, excluding only reset low. With
`miller:data=0:baudrate=10000000:edge=either`, the first reported bit
starts at the first edge. The test requires exactly one bitstring equal
to the last seven prefix bits, the entire payload and all eight trailer
bits, ignoring spaces only. The first prefix zero has no earlier edge to
start it. A separate check compares every transition against section 8.3,
and another compares all 16 half-bit levels of the figure directly.

In order, `random.Random(808).randbytes(n)` for 4, 8 and 12 bytes gave
`8915485d`, `4ee8e97366f963a6` and `a8c7c448ed9781b8d2ce2621`.
Sigrok printed these bitstrings, one per capture.

```text
0101 1011 0001 0010 0010 1010 1001 0000 1011 1010 0000 000
0101 1010 1001 1101 1101 0001 1101 0010 1110 0110 1100 1101 1111 0010 1100 0111 0100 1100 0000 000
0101 1011 0101 0001 1000 1111 1000 1000 1001 0001 1101 1011 0010 1111 0000 0011 0111 0001 1010 0101 1001 1100 0100 1100 0100 0010 0000 000
```

The negative test replaces the instruction at `rise` with
`jmp after_one_high [1]`. Instead of rising between two zeros it rises
half a bit late, encoding a one. The prefix survives, the payload fails
and the independent timing check rejects the waveform. Sigrok printed

```text
0101 1011 0011 0110 1010 1010 1001 0010 1011 1010 1001 0010
```

## Receiving and limits

There is no answering role. I also tried reception on **SM1, 18 of 32
instructions**. The bench wires pad 12 to input 13. After the first
fall, the receiver compares the quarter and three-quarter levels of
each bit. A difference means one. It pushes each byte to `STREAM_RX`
starting at word 512, leaving the first half of the store for TX.
All three bursts came back byte for byte, including the prefix and
trailer. A further run on the direct model bus sent the prefix and
all 256 byte values in order, ending on a one. It passed both the
edge and receive checks.

This receiver assumes two leading zeros, a known length and matched
clocks. It does not track drift or validate illegal transitions.
An application with independent clocks would need to realign sampling
to the edges. I did not establish whether that would need extra
hardware at this speed. The demonstrated bursts required no chip changes.
These are digital model results. I did not test an analogue line or
physical hardware.

## Reproduction

I used sigrok-cli 0.7.2 with libsigrokdecode 0.5.3 and the unmodified
`miller` decoder from commit `71f451443029322d57376214c330b518efd84f88`.
Set `SIGROKDECODE_DIR` to that revision's `decoders` directory. The
packaged decoder here differed. The pinned `miller/pd.py` SHA-256 was
`65f619eb225e202209882f5029dac922b1d3bea8365aeb79f2e2f8af333dd5c4`.
From the repository root with sigrok-cli on PATH, run

```sh
python3 -m pytest -q -s verif/heldout/runs3/miller/test_miller.py sw/tests/test_heldout_3.py
```

Six run tests and ten registration tests passed. Both assemblers
(`mimic.asm` and Pico SDK `pioasm`) produced the same 34 instruction words.
Elapsed time was about six minutes from checkout through verification
and reporting, plus about two and a half minutes for environment startup.
