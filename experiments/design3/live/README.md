# Change the signals and run the circuit again

Download [mimic.html](../viewer/mimic.html) and open it locally.
**Round trip** starts on a saved exchange with a local UDP socket.
Type eight bytes such as `01 23 45 67 89 AB CD EF` and choose **Run
circuit**. Leave the reply empty. The peer reverses the byte order
and XORs each byte with A5. Look for `4A 68 0E 2C C2 E0 86 A4` in
the final USB DATA packet. The editable mode uses a digital peer
in the page. It opens no socket.

* Select a bad UDP checksum and run again. The network frame still
  has a correct FCS. It should produce no USB OUT transaction.
  With a missing final ACK, USB has transmitted the bytes and the
  chip cannot claim delivery.
* In **Write PIO**, change the complement in the responder to an
  ordinary MOV. Or override a single bit on the shared line.
  See the [editor](asm) and the [wire experiment](wires).
* In **Teach replies**, advance the commit pulse by one clock using
  **One clock later**. The last responder waits 395 clocks instead
  of 198. Then choose **Two-chip link** and change a bit while
  recording or during transmission. The two mistakes persist for
  [different numbers of transactions](../learn/waveforms).
* In **Page loads**, give the display a fresh warning at clock 196,
  then 197. Fair service takes 99 and 296 clocks from capture to
  release. With fixed priority the stalled machine remains blocked.
  The [induction](../fair) explains why the wait can be infinite.

* In **Capture**, one chip records the physical data lines of another
  in its own SRAM. Choose a one-clock error on TD−, run with all
  four probes, then repeat with three. The frame checks agree, but
  only the four-probe recording catches the wire error. See the
  [pin capture](../scope) for the separate SPI experiment.
* In **Write PIO**, keep the default programs and bit 0. Compare
  **MOV · E1 option off** with **MOV · enable bit 0**. The receiver
  changes from waiting indefinitely to replying with 58 in hex.
  The [parked output test](../merge/MOV.md) shows the same rule
  without a second chip.

## What is live

The embedded [image](image.json) is E1. [Yosys and Clang](build.sh)
compile the same Verilog wrapper used by the existing native replay
test. It has four state machines, the store and the physical receive
sampling edge. Each run starts in a fresh WebAssembly instance.
The test fixture can drive pins, read and write the public register
bus, and observe the output and direction pins. It cannot set the
chip's private state. Its peer responses depend on the observed pins.

This is the two-state, flip-flop simulation with zero-initialized
store memory. It tests logic. Pad delays, real memory startup, latch
transparency, analog loading and setup or hold margins are separate
questions. See the [route checks](../layout). The upload uses the
register bus directly. The live six-wire link also compiles the
receiving serial port. Its [package test](../learn/waveforms/chain.py)
sends the initial uploads through both serial ports too.

Each USB run loads 2,148 clocks of configuration, exercises 10,240
clocks with the host silent and reads status on three clocks. The
[peer](sim.js) checks line coding, order, packet lengths and checksums
before replying. Its Ethernet sender runs at +100 ppm with 4.7 ns
initial offset and no random jitter. It supplies separate samples
for the two clock edges. Only the raw Ethernet input may differ from
the jittered reference runs in this comparison. The fixed formats
and timing limits in [the workload](../loop) still apply.

## How to check a download

A binary download contains one 16-byte native replay record per
clock. The replay checks the read before the rising edge and the
pins after it. Run the executable from a [staged tree](../README.md).
For an exported CSV or PCAP, see the independent readers in
[browser.py](browser.py) and [the serial link](../learn/waveforms/browser.py).

```sh
make -C "$chip/verif/replay"
"$chip/verif/replay/obj_dir/Vreplay_top" < recording.bin
```

The PCAP contains Ethernet frames without preamble or FCS. The
timestamps are relative simulation times with nanosecond precision.
The viewer does not send the generated traffic to a real device.

## Reproduce the model

Use staged C2 and E1 trees, Python 3.11 or later, Node with
WebAssembly, Yosys from OSS CAD Suite 2026-06-01 and Clang 19 with
the WebAssembly linker. Start at the experiment checkout, using an
empty work directory. The main build and the receiver use no runtime
library and permit zero imports.

```sh
lab="$PWD/experiments/design3"
for v in c2 e1; do
    python3 -B "$lab/stage.py" --variant "$v" "$work/$v"
    make -C "$work/$v/verif/replay"
done
cd "$lab/live"
bash build.sh "$work/e1" "$work/model"
cmp image.json "$work/model/image.json"
node check.cjs "$work/e1/verif/replay/obj_dir/Vreplay_top" \
    "$work/c2/verif/replay/obj_dir/Vreplay_top" > "$work/replays.json"
cmp validation.json "$work/replays.json"
cmp stress.json "$work/model/stress.json"
PYTHONPATH="$work/e1/sw" python3 -B load_warning.py "$work/program.json"
PYTHONPATH="$work/e1/sw" python3 -B edges.py "$work/edges.json"
cmp warning.json "$work/program.json"
cmp edges.json "$work/edges.json"
```

[The emitter](words.py) reads a flattened word netlist. It packs
bits with common enables, builds expressions for each edge, copies
all next-state inputs before updating any register and reads back
the pins after the edge. The only falling-edge register is kept.
A wide variable shift extracts a window across two adjacent words.
The emitter rejects an unfamiliar cell, clock, reset or memory
configuration. It is specific to this circuit. The result has
5,634 combinational nodes and 332 register groups before C
optimization. Byte identity depends on compiler and linker versions.
Recheck the records with the native circuit for any different build.

| [Replay comparison](validation.json) | Records of runs | Clocks per circuit |
| --- | ---: | ---: |
| USB and Ethernet | 21 | 260,211 |
| Warning, polling and idle | 40 | 116,320 |
| Two PIO editors | 60 | 32,640 |
| Pin lessons | 8 | 18,168 |
| Total on C2 and separately on E1 | 129 | 427,339 |

The [second test](stress.cjs) drives every bus address, retains
address and data across idle intervals and changes pins on both half
cycles. Four seeds add [262,144 clocks on E1](stress.json). Each seed
also checks that corrupting a single read fails at the correct
clock. This tests the simulator against the staged design, including
non-program traffic. It makes no claim that arbitrary host writes
obey a peripheral's programming rules.

For an offline browser test use Python with Playwright and Chromium.

```sh
python3 -B browser.py --chromium /usr/bin/chromium \
    --sim "$work/e1/verif/replay/obj_dir/Vreplay_top" \
    --sim "$work/c2/verif/replay/obj_dir/Vreplay_top"
```
