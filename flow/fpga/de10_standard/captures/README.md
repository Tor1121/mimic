# Preparing the January evening

Use the [run sheet](../../../../docs/january-evening.md) at the bench.
Everything below concerns preparation or simulation. The evening is still OPEN.

## What carries over

| Source | Decision against main at 09896602 |
|---|---|
| #198, 8fb7fbb | Keep its gates, LS timing, concurrent test and nine standalone senders. Preserve the selected edge tables exactly. Replace its 62-case order, moving probes, hard-coded starting revision and separate loader replay. Many omitted traces duplicate modulations, require peers, pulls or jumpers, or only show a partial exchange. The selected data pulses have at least nine samples. |
| #101 | Its general UART decoder overlaps the stricter self-test. Keep the archive structure, ordered chunk checks and SHA-256 in one checker with #198's exact timing and byte checks. No extra I²C, SPI, 1-Wire, CAN or DMX fixtures tonight. |
| #102 | Separate 40 MHz single-frame store ping and diagnostic dump. Main already has store reception in eth_ping with rearming before reply. Omit duplicate code, old program images and an extra network fixture. |
| #200, 6a127e0 | Keep the optional 4 KiB keyboard project and its tests, isolated from measurement. Skip its workflow change and old checkout assumption. The chip sources at the earlier 49fe66de base of #198 and #200 match main. No dependency on that revision. |
| [December session](../../../../docs/bench-session.md) | Reuse lock, safe wiring and evidence rules. Its six-hour Linux plan, one-half store milestone and past fits do not qualify January builds. Use both banks. Leave VGA, debugger, component tests and the old keyboard and ping sequence out. |

An eight-channel digital analyzer cannot establish analog margins. At
24 MHz, full-speed USB gets two samples per bit and 10 Mbit Ethernet
gets 1.2 per half-bit. Neither is scored. Low speed gets 16 per bit.
Blind-round scores remain unchanged.

## Before the evening

Use a Pico W with headers already fitted, breadboard, short jumpers, meter,
10 kΩ resistor, data cables, board supply and USB-Blaster. For USB add a
solderless breakout, powered hub, two 33 Ω resistors and 1.5 kΩ.
For the optional demo add the [listed parts](../net_keyboard/README.md)
including a terminal-block socket, short cable and isolated 10 Mbit adapter.
Skip unavailable fixtures. Check the board manual, grounds, voltages and
analyzer ratings before connecting. Never move wires live.

Allow separate build time. Select one reviewed image directory in the run
sheet. Keep its exact source SHA, build logs, pin reports, SOFs and timing
reports together. In Quartus Prime Lite with Cyclone V support use clean
build copies of the chosen source with this board directory. Open
`de10_mimic.qpf`, ordinary revision, default 24 MHz. For 40 MHz change
only the wrapper's 24.000000 MHz CLOCK value to 40.000000 MHz in the
second build copy. Compile each and copy output_files/de10_mimic.sof
into 24/ and 40/ respectively. Optional keyboard uses net_keyboard.qpf
in its own directory and keyboard/net_keyboard.sof. Verify 50 MHz input,
derived periods 41.667, 25 and 20.833 ns respectively and positive setup
and hold slack at every corner. Missing or failed reports leave that image
OPEN. Never substitute clocks or a previous build. No chip edits.

## Repeat offline from this directory

Use Python 3.10+, sigrok-cli, Verilator, C++, make and Node with the
repository's locked rp2040js installed in verif/oracle. Use Bash.

```sh
set -eu
root=$(git rev-parse --show-toplevel)
out=$(mktemp -d)
export PYTHONPATH="$root/sw:$root/sw/board:$PWD/../net_keyboard/sim:$root/sw/tests:$PWD/../net_keyboard/pc:$PWD/../net_keyboard/pico"
for rev in main try/pico-timing; do
    dir="$out/$rev"
    mkdir -p "$dir"
    git rev-parse "origin/$rev"
    git archive "origin/$rev" src | tar -x -C "$dir"
    sh build.sh "$dir/obj" "$dir/src"
    python3 rehearse.py "$dir/obj/chip.so" "$dir/sessions"
    python3 boundaries.py "$dir/sessions"
    python3 keyboard.py "$dir/obj/chip.so"
done
python3 -m pytest -q ../net_keyboard/sim/test_files.py ../net_keyboard/sim/test_pc.py
```

The harness stages the Pico files and runs the loader through pico_fpga
with simulated machine peripherals and SPI on the unmodified TT top.
It checks the frozen RTL edges before sampling with seeded phase.
The 12-clock SPI half-period gives 1 MHz at 24 MHz and about 1.67 MHz
at 40 MHz. Preloaded queues and a common enable isolate launch timing.
The dual reference runs the same uart_tx words on rp2040js with ideal
instruction delays and a simulated launch offset. The real Pico checks
its assembler output against those words before enabling. No cross-device
phase lock is claimed. The USB peer sends one descriptor request after
setup, excluding the real host, polling loop and attachment.

A blind trace must start at the correct idle and reproduce each checked
interval within 1.5 samples plus 0.1% of the interval. The first burst
alone is compared. This tests repeatability, not protocol compliance.
USB measures the DATA0 SE0-to-J edge to ACK K, checking SYNC, PID and
line timing. It does not certify CRC, enumeration or signal quality.
Treat results within one sample of a limit as needing faster confirmation.
Each good file has a damaged counterpart. Extra cases remove transmitters,
delay the UART, truncate the self-test and test both USB boundaries.
The checker writes a first-read SHA-256 sidecar and rejects later changes.
Keep simulation outputs separate from real evidence.

The keyboard rehearsal drives the same TT pins through SPI with the
simulated laptop from #200, including damaged traffic, missing copies,
lost acknowledgment, no SPI after handoff and a reset control. Timing
uses a scaled clock. For the separate model, MicroPython and physical
header simulation procedures see the [demo notes](../net_keyboard/README.md).

## Rehearsal record, December 27

Both main (09896602) and try/pico-timing (b3fbdb42) passed identity,
self-test and all five store checks. The following are simulation verdicts
for each original and its damaged copy. The board column is reserved for
the January report.

| ID | main good / damaged | timing good / damaged | board |
|---|---|---|---|
| uart | PASS / FAIL | PASS / FAIL | OPEN |
| usb | PASS / FAIL | PASS / FAIL | OPEN |
| aud | PASS / FAIL | PASS / FAIL | OPEN |
| tdm | PASS / FAIL | PASS / FAIL | OPEN |
| flexray | PASS / FAIL | PASS / FAIL | OPEN |
| dual | PASS / FAIL | PASS / FAIL | OPEN |
| xy | PASS / FAIL | PASS / FAIL | OPEN |
| nec | PASS / FAIL | PASS / FAIL | OPEN |
| microwire | PASS / FAIL | PASS / FAIL | OPEN |
| miller | PASS / FAIL | PASS / FAIL | OPEN |
| tlc | PASS / FAIL | PASS / FAIL | OPEN |
| caliper | PASS / FAIL | PASS / FAIL | OPEN |

Each USB ACK took 50 samples (3.125 bits), stretched to 114 for rejection.
32 and 104 passed, 31 and 105 failed. Each keyboard TT run returned
`Hi 1`, answered 56 of 56 polls, collected seven reports and stopped on
reset. The scaled handoff took 94,464 clocks (23 ms reported).
The longer wrapper and complete model suites were stopped before completion.
The earlier numbers on the keyboard page describe #200. No Windows,
Quartus, Pico peripheral, analyzer or physical timing result is implied.
