# SAE J1850 VPW

**Claim — Speaks it.** At a 40 MHz chip clock the pinned sigrok decoder
read all three seeded messages at both 10.4 and **41.6 kbit/s** (nominal
1× and 4×). The comparison includes the entire header, data, CRC byte
and frame boundaries. Reversing one branch in the transmitter failed
that comparison. I also received the frames and answered in a new frame.
This claim covers ordinary VPW messages with no optional in-frame response.

## From AN1731 to the pads

I used [AN1731](https://www.nxp.com/docs/en/application-note/AN1731.pdf),
pp. 5–11 and 15. Pin 14 out requests active high or releases the bus
when low. Pin 14 in senses the resulting level. These are separate
logic pads on one transceiver. A real bus needs an external VPW
transceiver for the voltages, dominant active state and edge shaping.

| At 40 MHz | TX divider | RX divider | Active SOF | Short | Long | Minimum idle checked by test |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1× | 160 | 80 | 200 µs | 64 µs | 128 µs | 300 µs |
| 4× | 40 | 20 | 50 µs | 16 µs | 32 µs | 75 µs |

Table 3 gives 1× timings. I interpret 4× on p. 15 as dividing all
durations by four. Rates are nominal because pulse lengths depend on
the bits. The BDLC itself only receives at 4× (p. 11). Mimic also
transmits at that rate. The host selects the rate before a frame.

* **TX** uses 32 instructions on SM0. The host preloads a pair count
  minus one and up to four big-endian words in the joined TX FIFO.
  After 26 three-tick idle checks, side-set drives SOF for 50 ticks.
  Each pair starts passive. A zero takes 16 ticks passive or 32 active,
  a one takes 32 passive or 16 active (Fig. 2). One-bit OUTs to Y both
  feed the CRC and determine pulse width. After the body, the same loop
  takes four pairs from CRC_SEND. The last active pulse falls into
  uninterrupted passive EOD, EOF and IFS. IRQ 0 signals transmission
  after checking the release. Even an immediate resend must qualify idle.
* **RX** uses 32 instructions, also on SM0 when loaded instead of TX.
  It qualifies SOF, times both polarities from their edges and shifts
  bits in MSB first. It separates short and long near 96 µs at 1×.
  A passive interval beyond data length ends the frame. Autopush gives
  the host each byte, then a word with bit 8 set and CRC_OK in bit 0.
  The host drains the eight-word FIFO periodically and removes the CRC.
* Both programs use CRC set A, pins 24–26. AN1731 p. 9 gives polynomial
  `0x11d` and residue `0xc4`. I assumed an all-ones initial register
  because the note does not give the starting value. Sending the
  complemented remainder gives the specified residue. The test computes
  the expected CRC independently and checks the residue. The residue
  alone cannot establish the starting value.
* Only one machine and one CRC calculation are needed at a time.
  No store, lookup, addressed store write, `PIN_MATCH` or four-line
  transfers. The seeded transmissions use the ordinary SPI port in
  `Sim(spi=True)`. No host writes are needed during a frame.

## Evidence

The test passes the entire output pad recording, one sample per chip
clock, to `sw/tests/sigrok.py`. It also checks every pulse in clocks
and replays the recording into a fresh `Sim` running RX. Seed `0x1850`
selects the data for one one-byte header and two three-byte headers.
The decoder printed the following annotations, joined by spaces per
frame (`sof:byte:ifs:warn`).

```text
1x SOF 55 43 94 42 7c f9 EOF
1x SOF 6c 55 01 11 38 EOF
1x SOF 6c 01 55 39 92 87 a4 a3 9c d0 b0 73 EOF
4x SOF 55 43 94 42 7c f9 EOF
4x SOF 6c 55 01 11 38 EOF
4x SOF 6c 01 55 39 92 87 a4 a3 9c d0 b0 73 EOF
```

**Negative control.** Changing `jmp !y active` to `jmp y-- active`
reverses the passive decision. Sigrok still framed the result, printing
`4x SOF ff e9 3e e8 d6 53 EOF`. Every byte differs from the first
message by XOR `aa`. The exact comparison rejects it and Mimic RX
reports a bad CRC. No CRC diagnosis by sigrok is assumed.

**Arbitration.** Two tests start with an occupied bus. After idle,
a simulated competing zero either shortens our first passive one or
extends our first active one. TX samples the bus during release, stops
driving, reports IRQ 1 and successfully retries on a new host command.
These are aligned, directed conflicts. Skewed starts, arbitrary bus
faults and receiving the winner while losing were outside this test.

**Answering.** VPW is masterless. A simulated peer sends `6c 55 01 11`
plus CRC at 4× with pulse widths at the transmit limits. After RX
reports a good frame the host reloads SM0 and echoes the data with
the addresses exchanged. Sigrok printed `4x SOF 6c 01 55 11 35 EOF`.
The echo is a test policy. AN1731 identifies optional IFRs but leaves
their detailed timing and encoding to another manual. I did not
implement IFR, automatic speed changes or full error recovery. RX is
for valid transmit timings and does not enforce every symbol limit.
No change to the frozen chip was needed for the demonstrated work.
Both programs fill their memories, so extra behavior would require
reworking them or using another machine. I found no proof of a hardware
limit for the omitted features.

## Reproduce

From the repository root, with Python, pytest and sigrok-cli available,
point sigrok at an unmodified libsigrokdecode checkout. I used the
decoder as a black box.

```sh
git clone https://github.com/sigrokproject/libsigrokdecode.git /tmp/vpw-judge
git -C /tmp/vpw-judge checkout 71f451443029322d57376214c330b518efd84f88
export SIGROKDECODE_DIR=/tmp/vpw-judge/decoders
python -m pytest -q -s verif/heldout/runs3/sae_j1850_vpw/test_sae_j1850_vpw.py
```

In this cloud environment I used the bundled tools with these settings
before the commands above.

```sh
export PATH=/workspace/mimic-tools/board/sigrok/usr/bin:/workspace/mimic-tools/venv/bin:$PATH
export LD_LIBRARY_PATH=/workspace/mimic-tools/board/sigrok/usr/lib/x86_64-linux-gnu
```

I checked that the Pico SDK's `pioasm` and Mimic's assembler produced
the same 64 instruction words. Elapsed time was about 10 minutes from
checkout through testing and reporting, plus about 3 minutes waiting
for the environment to start.
