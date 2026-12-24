# Receiving PXX1 on a second E1 chip

This is a follow-up to the [03:45 UTC plan](../../../../docs/codex-experiment-3.md).
It uses the wire definition and the extra CRC table reference in
[the log](attempts.md). It leaves the earlier round's score unchanged.
The input is digital, one pad sampled at 48 MHz. No radio hardware was used.

## What runs on the chip

Call [`arm(host)`](pulse_rx.py) on a fresh chip during high idle.
It loads [the programs](receive.pio). The input goes to pad 0.
No other pad carries data between machines. From the first low through
the last pulse the host makes no transfer.

| Machine | Words | Task |
|---|---:|---|
| 0 | 22 | Measure the low interval and look for the next falling edge |
| 1 | 32 | Check the two 0x7E flags, remove stuffed zeros and store the bytes |
| 2 | 28 | Compute the CRC and compare the received check |
| 3 | 0 | Free |

Setup injects six further instructions while machine 1 is stopped. It
holds 143 in OSR for the countdown over 144 data and CRC bits. Its
joined RX FIFO holds four 32-bit data words and a fifth word with the
16-bit check in the low half. The table occupies 256 of the store's
1,024 halfwords. This design also occupies the CRC unit and all eight
IRQ flags.

Machine 0 sets IRQ0 to the data bit before raising IRQ1. Machine 1
consumes the strobe, tests the framing rules and raises IRQ5 for each
bit of the body or check. Machine 2 samples IRQ0 once per IRQ5. The
two 0x7E bytes bypass stuffing. A run of five ones **ending in the
last bit of the CRC** needs a zero before the leading zero of the
closing flag. Machine 1 consumes both.

After the closing flag, `read(host)` uses only SPI-accessible registers.
The transport is complete when all machines have parked, both checks
are done, there are five expected words and no unexpected debug flags.
A blocking PULL can stall on machine 2 while it awaits the lookup.
CRC failure still permits reading the rejected bytes for diagnosis.

| IRQ mask | Meaning |
|---:|---|
| 0x18 | Flags and CRC accepted |
| 0x1C | Flags accepted, CRC mismatch |
| 0x40 | Flag or stuffing error bit |
| 0x80 | Pulse width or edge timeout bit |

Check the complete status and the CRC before using the payload.
`rearm(host)` after a complete read reuses the PIO and SRAM contents.
It disables the three machines, clears IRQ and debug flags, injects
JMP 0 in each and enables all three together. A malformed frame can
leave a partial FIFO and a machine waiting. Use a fresh setup in that
case. Idle before the first low can last indefinitely.

## CRC calculation

Write the previous 16-bit state as high byte H and low byte L. With
D the next input byte, the required update is

```text
new = (L << 8) XOR table[H XOR D]
```

An entry starts at its byte index. Shift it right eight times,
XORing 0x8408 after each shift whose outgoing bit was one. The
[control calculation](stimulus.py) uses the opposite shift direction,
bit reversal and 0x1021, and checks a fixed digest of the 256 entries.

The hardware uses a 16-bit CRC with polynomial 1. Each single-bit
OUT in receive mode rotates the state left and XORs its low bit with
the input. After D, the register contains L followed by H XOR D.
Eight more zero bits rotate the latter byte to the top. In send mode
eight IN and OUT pairs read that byte and shift zeros in. The
register now holds L followed by zero. PUSH and PULL fetch the table
entry by its index. Sixteen more single-bit OUTs in receive mode XOR
the entry into the register. Finally, sixteen OUTs of the received
check XOR it against the state. The zero comparator on virtual pin 24
decides success. No host calculation participates in this verdict.

## Sampling bounds

The nominal quantum is 384 chip clocks or 8 µs. A short pulse stays
low for one quantum and a long pulse for two. Both return high for
one quantum. Machine 0 runs once per 16 clocks. Tick 0 observes the
falling edge. A six-tick watchdog bounds each subsequent wait.

| Pulse | Required low samples | Required high samples | Next falling edge window |
|---|---|---|---|
| 0 | 21 | 27, 44 | 46 through 51 |
| 1 | 21, 27, 45 | 51, 68 | 70 through 75 |

The last pulse has no next-edge requirement. For a clean digital
source, let *d* range from 0 to 15 clocks between a synchronized
falling edge and tick 0. An edge *w* clocks after that falling edge
will be observed at tick `ceil((w - d)/16)`. For either bit and
every such phase, 374 through 400 clocks per quantum suffice for the
low, high and next-edge tests. That bound ensures each following
edge is also observed on its first sampling tick. The arithmetic test
checks all 864 combinations. These are sufficient bounds. The sparse
sampler may accept other intervals or miss short glitches.

## Observed on the model and Verilog

All 22 tests passed. The [replay log](evidence/core.tsv) covers
20 simulated receivers and 2,628,213 identical clocks including
setup and readout. Two arithmetic checks run without a simulated
chip. The [readbacks](evidence/core.json) include the SHA-256 of
each complete input trace.

| Input | Frames accepted | CRC rejected | Incomplete | Replay clocks |
|---|---:|---:|---:|---:|
| Unedited transmitter recordings | 3 | 3 | 0 | 1,349,538 |
| Generated controls | 4 | 2 | 8 | 1,278,675 |

| Intended model | Received CRC | Clean residue | Altered residue |
|---|---:|---:|---:|
| 55 | BCA9 | 0000 | E44C |
| 22 | 2578 | 0000 | 7D9D |
| 62 | BDDF | 0000 | E53A |

All eight channels read 1024 on each intended frame. The altered
body is `fedcba9876543210` twice with the original check. Both ID 62
recordings include a stuffed zero after the last CRC bit. Removing
that zero from a generated ID 62 control causes a framing error with
the residue still zero.

The other controls cover high idle, both flags, an internal stuff
bit, a 12 µs low, a 16 µs high, a truncated frame, errors in either
CRC byte, the two timing endpoints and channels from 1 to 2046.

## Package readback

The [driver](package.cpp) supplies clock, reset, SPI and a digital
recording on pad 0. Each run starts a fresh receiver package and
uses 97,820 clocks after reset release for startup, including the
initial SRAM clear. The [controller](package.py) then plays the input
continuously. It receives no timing information from the decoded
bytes.

For the 9 ms runs, chip select stays high for the first 240,000
clocks of every 432,000-clock interval. The host then reads 12
register words at 6 MHz, including the five FIFO words. Seven
8 MHz writes rearm the machines. This takes **5,796 clocks** or
120.75 µs. The other 426,204 clocks are free of SPI transfers.
The shorter pilot reads after 192,000 clocks of each 224,048-clock
input. The original samples continue through the reads and writes.

| SPI capture | Accepted | Rejected | Clocks from reset release | Minimum clocks from pulse end to SPI |
|---|---:|---:|---:|---:|
| [ID 55 pilot](evidence/pilot.json.gz) | 1 | 1 | 545,916 | 32,704 |
| [IDs 55, 22, 62](evidence/clean.json.gz) | 3 | 0 | 1,393,820 | 98,734 |
| [Altered payloads](evidence/changed.json.gz) | 0 | 3 | 1,393,820 | 78,382 |
| [IDs 1 through 63](evidence/series.json.gz) | 63 | 0 | 27,313,820 | 70,318 |

The two runs with three frames used identical MOSI bytes, transfer
rates and start clocks on all 468 SPI requests. Exactly six replies
per frame changed, covering IRQ, CRC state and the four payload words.

The 63-frame run consumed 27,216,000 consecutive input clocks,
10,165 pulses and 85 inserted zeros in a single boot. IDs 28 and
63 needed a stuffed zero immediately after their respective checks
0x269F and 0xE79F. Both passed. The first 38 receipts also match
an [interrupted run](evidence/series-partial.log.gz) byte for byte.

The [channel check](channels.py) uses the SPI transaction list alone.
It reverses the SPI byte order of each FIFO word and takes the first
byte of each channel pair intact. The middle byte holds the upper
four bits of the first channel and the lower four bits of the second.
The third byte holds the remaining eight bits. All **504 channel
values** match the requested sequence. Exchanging the nibbles of the
first byte would change 233 values across all 63 frames.

The [audit](audit.py) recomputes each received check, reconstructs the
complete expected pulse sequence and verifies every byte of each
recording. It decodes the SPI readbacks and rearm writes from the
captured transactions, independently of the host's frame reader.

## Reproduce

For a quick check of the 63-frame capture, run
`python3 channels.py evidence/series.json.gz` from this directory.
It uses only the standard library.

Use the frozen E1 tree for `E1`, the directory containing its
compiled package library for `PAIR`, an empty results directory for
`OUT` and the original recordings directory for `INPUTS`. Start in
this directory. The package run also uses the existing cold-start
helper to initialize the SRAM on a fresh chip.

```sh
export PYTHONPATH="$E1/sw:$E1/verif/replay:../../../design2/startup"
export PULSE_RX_INPUTS="$INPUTS" PULSE_RX_RESULTS="$OUT"
export REPLAY_LOG="$OUT/replay.tsv"
python3 -m pytest -p recorder -v -s check_receive.py

bash build.sh "$PAIR" "$OUT/build"
for name in pilot clean changed series
do
    python3 package.py "$OUT/build/Vpackage" "$INPUTS" "$name" "$OUT/$name.json"
    python3 audit.py "$OUT/$name.json" "$INPUTS" >"$OUT/$name-summary.json"
    gzip -dc "evidence/$name.json.gz" | python3 audit.py /dev/stdin "$INPUTS"
done
```

The core checks step the model and use the existing replay plugin to
compare external behavior against the Verilog. With no input directory
the six transmission checks are skipped. The package driver links a
read-only copy of the existing library. It checks I/O direction every
clock, reads each input byte once including during SPI, and refuses
to drive chip select low over an input pulse. The audit compares the
whole recorded line with the expected bits and timing and checks the
SPI readback and rearm commands directly.

These are simulations. They do not test RF, analog thresholds, physical
clock drift, metastability, or interoperability with a physical module.
The receiver accepts a single 16-byte transport format and does not
interpret optional operating modes or reject arbitrary application
field values. It cannot queue a second frame without host service.
