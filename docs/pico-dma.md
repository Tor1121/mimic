# How much work reaches the processor?

**The Pico has the capacity advantage. Mimic meets all five reply windows
in Verilog for the requests below. We have no Pico timings yet.** The Pico
design uses no job interrupt during a transfer except for USB. Even CAN
uses a hardware lookup for every CRC step. That makes the deadline under
load worth testing before declaring a winner.

A Pico is a whole computer with 264 KB of RAM and costs a few dollars.
Mimic needs a host to load it over SPI. A processor clock and an SPI clock
buy different things. For example, the host can start a DMA transfer and
go back to work while SCK keeps ticking.

**P** means measured on a Pico W. Its cells are empty pending a saved run.
**V** means checked against Mimic's Verilog, including times converted from
replayed clock counts. **E** means estimated, including driver traffic,
nominal settings, static counts and limits used to judge the experiment.
Protocol limits are design inputs. Unless marked V or P, numbers below
are E. The reply column gives the worst **Mimic** result in this set.
The Pico column awaits both frequencies, quiet and busy where applicable.

| Job | Pico processor clocks/message (P) | Mimic host SCK/message (E) | Worst reply time (V) | Limit (E) | Who does better so far? |
| --- | ---: | ---: | ---: | --- | --- |
| UART, 1,000 bytes | | 40,080 | — | No reply | Pico avoids SPI staging |
| SPI, 1,000 bytes | | 40,160 | — | No reply | Pico avoids SPI staging |
| Record 16 pins, 1,000 samples | | 41,000 | — | No reply | Pico already has the result in RAM |
| Record 16 pins until full | | 41,960 | — | No reply | Pico on capacity, estimated |
| Ethernet, 1,000 bytes plus CRC-32 | | 20,360 | — | No reply | Pico avoids SPI staging. Both generate CRC in hardware |
| I²C pointer and four-byte read | | 0 | 0.0625 µs | ≤3.45 µs | Both designed for autonomous reads |
| Fixed Ethernet ping | | 0 | 11.475 µs | ≥9.6 µs gap, no echo maximum | Mimic repeats without rearming |
| CAN, eight data bytes | | 360 | 2.167 µs | 2 to 3.5 µs in this test | Both designed for autonomous ACK |
| USB low speed, SETUP + DATA0 | | 480 | 2 µs | 1.333…–4.333… µs | Mimic avoids the two job interrupts |
| USB full speed, SETUP + DATA0 | | 480 | 0.396 µs | 0.166…–0.625 µs | Mimic avoids the two job interrupts |

## What goes over SPI?

Each pair below gives **transactions / bytes / SCK clocks**, first at setup,
then per message (E). The [replay bench](../verif/pico_dma/test_mimic.py)
counts the actual [SpiBus](../sw/mimic/spi.py) encodings. One transaction
takes one chip select. Count simultaneous input and output once, include the
command byte and multiply by eight for single-line SPI. Instruction words
use two data bytes, ordinary registers four. Actual host CPU time, gaps
between transactions and extra status polls depend on the host.

- UART uses **26 / 122 / 976** then **1,002 / 5,010 / 40,080**.
- SPI uses **31 / 137 / 1,096** then **1,004 / 5,020 / 40,160**.
- Both captures use **17 / 53 / 424** for the reusable program. Arming,
  stopping and reading cost **1,025 / 5,125 / 41,000** for the shorter
  capture and **1,049 / 5,245 / 41,960** for the full one.
- Ethernet transmit uses **91 / 393 / 3,144** then **509 / 2,545 / 20,360**.
- I²C uses **410 / 1,880 / 15,040** then **0 / 0 / 0**.
- Ping uses **421 / 1,975 / 15,800** then **0 / 0 / 0**.
- CAN uses **59 / 235 / 1,880** then **9 / 45 / 360**.
- Low-speed USB uses **179 / 703 / 5,624** and full speed uses
  **186 / 726 / 5,808**. Both then use **12 / 60 / 480**.

Sending includes loading fresh data. For example, Ethernet uses a pointer,
506 halfword writes, one stream start and one go signal. The board driver
normally queues short packets. Here the existing `frame_words` and
`EthernetTx` program use the store's wide stream into the first relay.
SPI uses `SPIWriter` setup, a count, the store and one completion read.
CAN and USB include draining one accepted message **after** the ACK.
Neither asks the host for permission to ACK. A host that only wants an
ACK can stay quiet until the finite receive queue fills.

## What the two ends do

The [C firmware](../verif/pico_dma/main.c) runs on a bare RP2040 Pico W.
PIO0 runs the job. PIO1 drives and samples real GPIO pads, with
[independent peer vectors](../verif/pico_dma/vectors.py) generated on the
build machine. The [PIO programs](../verif/pico_dma/bench.pio) share the
system clock. Requests and replies use separate pads to avoid two outputs
fighting. This tests digital timing, without transceivers, a cable,
oscillator drift or a USB host connected to the test pins. The native USB
controller carries only the log.

- **Sending.** The three senders use the same 1,000 bytes, starting with
  the destination address. UART is 8N1 at 1 Mbaud. Mode 0 SPI runs at
  1 MHz with one select and one extra bit time between bytes. A DMA ring
  wraps partway through the data. The peer samples UART data and stop bits
  and reads SPI on rising edges.
- **Recording.** A descending counter drives all 16 pads at one million
  samples/s. Each Pico DMA word packs two samples. Its absolute RAM ceiling
  is 135,168 samples before any software. This build has room for about
  97,600 in the remaining contiguous main RAM (E). Read `units` for the
  actual tested capacity. Mimic's [StoreAnalyser](../sw/mimic/drivers/logic_analyser.py)
  takes five clocks per sample at 5 MHz and holds **1,024 (V)** in its
  selected bank. Switching banks during recording would be a different job.
- **Ethernet.** For transmit, chained channels supply preamble and delimiter,
  sniff only the frame, copy the reversed and inverted accumulator, and
  append its four bytes. The peer checks both Manchester halves. For ping,
  both accept the [same fixed echo](no-host.md#an-address-answer-and-a-fixed-ping).
  Pico compares one level per bit including FCS against a separately built
  template, then sends a stored answer. This is a single shot. Mimic can
  repeat and also handles the fixed ARP request. Neither result describes
  a ping with changing sequence numbers. The gap runs from the end of FCS
  to the first preamble bit, **459 clocks at 40 MHz (V)**. Enabling the
  outputs happens earlier. Ethernet requires 96 bit times of quiet.
- **I²C.** Write pointer 16 or 17 to address 0x50, repeat START and read
  four bytes at 100 kHz. Byte i is i XOR 0xB5. PIO sends a word address
  to DMA, which writes another channel's read-address trigger. One table
  entry supplies four bytes. Mimic uses [I2CMemory](../sw/mimic/drivers/i2c_memory.py),
  which also supports writes. Measure from SCL falling after the read-address
  ACK to the first data level. It is high so the release is visible.
  Mimic took **3 clocks at 48 MHz (V)**. The Standard-mode limit is
  data-valid delay in [UM10204, table 11](https://www.nxp.com/docs/en/user-guide/UM10204.pdf).
- **CAN.** Identifier 0x123 at 500 kbit/s. One machine counts runs and
  skips stuff bits. The other forms a RAM address from the previous
  CRC-15 and the new bit. DMA saves that address, triggers a lookup and
  returns the next state. The 128 KiB table trades memory for CPU time.
  Count from the end of the stuffed CRC field. The delimiter takes 2 µs.
  Require a dominant ACK in the next slot by the sender's chosen 75%
  sample point. Mimic's [CanRx](../sw/mimic/drivers/can.py) took
  **104 clocks at 48 MHz (V)**. Pico expects this frame length and a
  well-formed delimiter. This does not test arbitration or error recovery.
- **USB.** The endpoint checks the encoded address-zero SETUP token
  including CRC5 and the DATA0 prefix. Two RAM interrupts combine the
  contributions of eight received bytes to predict the encoded CRC-16/USB.
  PIO compares that prediction and emits the ACK. The two requests are
  GET_DESCRIPTOR and SET_ADDRESS. Neither needs a stuffed bit. The Pico
  routine assumes this layout. Mimic's [UsbDevice](../sw/mimic/drivers/usb_device.py)
  also handles stuffing. Timing starts at the return to J after both
  lines were low. Mimic took **96 and 92 clocks at low speed and 19 each
  at full speed (V)** at 48 MHz. The tests apply the repository's
  [low-speed](../sw/tests/test_usb_device.py) 2–6.5 and
  [full-speed](../sw/tests/test_usb_full_speed.py) 2–7.5 bit windows.
  Check USB 2.0 §7.1.18 for the applicable connection and timing budget.

**Rate precision matters.** Targets are 10 Mbit/s Ethernet and 1.5 and
12 Mbit/s USB. Four PIO ticks per bit give the nearest available divider
in steps of 1/256. Ethernet at 48 MHz uses 307/256, about 10.0065 Mbit/s.
At 125 MHz the USB dividers are 5,333/256 and 667/256. The nominal
Mimic clocks above describe the exact-rate cases. For each fractional
case use the same average bit rate on both sides. Multiply the Pico MHz
by 64, divide by the divider numerator, then multiply by the Mimic
clocks per bit. The [January plans](../verif/pico_dma/january.py)
give the exact fractions.

For example, pair the 48 MHz Pico ping with Mimic at 12,288/307 MHz.
The 459-clock reply then takes 11.468 µs (E). Pair the 125 MHz Pico
low-speed run with the 16-clock-per-bit Mimic program (`ls24`), which
took **48 clocks for both requests (V)**. This keeps Mimic below 48 MHz.
At full speed use four clocks per bit. Replay verifies whole clock
counts. Scaling the clock period is an estimate. If a board cannot
generate the requested rate, record the difference and keep that run
separate. The two sides need not have the same jitter.

## How to interpret a run

The [RP2040 datasheet](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf)
§2.5 describes DMA, including chaining, address rings, register aliases
and the sniffer. See `SNIFF_CTRL.CALC` in that section and §3.4 for PIO
instructions. CRC-32 is available. The CRC-16 choice is CCITT, whose
polynomial differs from USB's. Neither CAN CRC-15 nor USB CRC5 is a mode.
A PIO program has no general XOR instruction. That rules out the direct
sniffer solution for USB. It does **not** prove a CPU is essential.
The CAN lookup uses an address and return trip per bit. At full-speed
USB there are only four 48 MHz clocks per bit and a full next-state
table indexed by 16 state bits and one input bit would take 256 KiB.
The two-interrupt version instead folds 32 levels at a time.

Each trial starts armed. The processor still does work between trials.
`arm/msg` reports elapsed clocks for resetting and loading **both** ends,
including peer preparation. It includes the program load, unlike the
in-flight cost. One-time table construction, decoding the captured wave,
sorting and printing are outside both. This is a burst experiment.
Do not infer a sustained zero-CPU message rate.

Core 0 runs the same counted RAM loop three times. SysTick counts system
clocks. Holding the amount of idle work fixed makes the extra elapsed
clocks the idle capacity lost. The idle calibration checks four clocks
per iteration plus fixed overhead. Core 1 stays parked. The only enabled
interrupts during a trial are the two test sources.

- `gross` is (job clocks − idle clocks) / trials.
- `control` is (DMA control clocks − idle clocks) / trials. It includes bus
  waiting and, in a loaded run, the competing interrupt. The USB control
  preloads the correct check and ACK without running the packet handler.
  The autonomous jobs repeat unchanged as their own control.
- `net` is gross minus control. Keep signed noise. Compare gross too,
  especially where the two active runs do the same thing.
- `IRQ/msg` counts only job interrupts. `handler_max` is the longest timed
  section inside the USB handler. It excludes exception entry, prologue,
  final bookkeeping and return. The longer path reads four table entries,
  combines the partial result and writes three FIFO words. A conservative
  **estimate** is 200 clocks per complete interrupt without bus waits
  (under 80 instructions on either path, allow two clocks each plus 40
  for stacking, branches and return). Add up to 160 estimated clocks for
  one higher-priority interruption under the same assumptions. These
  are planning estimates. There is no verified worst-case bound on bus waits.
- For each timed case the board runs 10,000 requests per clock and load
  setting. The second interrupt runs 96 NOPs at higher priority near
  the request end. `busy_min..max` measures its body in clocks, including
  flag clearance. Divide by MHz for µs. PIO1 marks the request boundary
  and looks for the reply every two system clocks. The reported delay
  is one plus twice the number of misses, with up to one clock of rounding
  plus pad and synchronizer uncertainty. The median averages the two
  middle readings. A near-boundary result needs an external check.

## Run on Windows

1. Back up any MicroPython files. Unplug all wires. Hold BOOTSEL while
   connecting the Pico W with a USB data cable. Copy
   [pico_dma.uf2](../verif/pico_dma/pico_dma.uf2) to **RPI-RP2**.
2. From the checkout in PowerShell, find the COM port and open it once.
   Substitute the actual port and use a new log filename on each run.

   ```powershell
   py -m pip install pyserial
   py -m serial.tools.list_ports
   py verif/pico_dma/save.py COM7 pico.txt
   ```

   The board waits for a serial connection. Leave it open through
   `END PICO-DMA PASS` or `END PICO-DMA FAIL`. A deadline miss is a
   result. A nonzero `errors` field invalidates the comparison. The saver
   keeps the raw lines even on failure. To check again, run
   `py verif/pico_dma/results.py pico.txt`. Replug to repeat.
3. To restore MicroPython, enter BOOTSEL the same way and copy the
   [Pico W MicroPython UF2](https://micropython.org/download/RPI_PICO_W/)
   to **RPI-RP2**. Restore your files as needed.

## Rebuild and prepare January

Use Pico SDK 2.1.1 with TinyUSB, Arm GCC, CMake, picotool and Python 3
with pytest. Set `PICO_SDK_PATH` to the SDK directory. From the repository
root on Linux, with Verilator and the native C and C++ compilers on PATH,

```sh
cmake -S verif/pico_dma -B ../pico-build -DCMAKE_BUILD_TYPE=Release
cmake --build ../pico-build
make -C verif/replay
PYTHONPATH=sw:verif/replay python3 -m pytest -q -s -p recorder verif/pico_dma/test_mimic.py
PYTHONPATH=sw python3 -m pytest -q verif/pico_dma/test_pio.py verif/pico_dma/test_results.py
python3 verif/pico_dma/january.py ../january
```

The first test checks driver accesses and pad values clock by clock
against Verilog. It bypasses SPI transport delays. The second uses the
instruction model with ideal FIFO service and native C arithmetic tests.
Neither measures RP2040 hardware.

**January FPGA work is pending.** The [exporter](../verif/pico_dma/january.py)
writes one JSON plan per configuration and the peer vectors. Reset between jobs.
Check the board clock and pad mapping before connecting anything. The
recording needs a 5 MHz core clock and all 16 inputs. Each JSON pair gives
MOSI hex and expected register data on reads, excluding the status byte.
Use one select per pair. Load setup once, then count the message exchanges.
For recording, arm with the first 17 message exchanges, drive the counter,
then read. The first sample is 0xFFFF. Keep input 15 low until ready.
Align to the trigger if the board kept extra history. For SPI wait for the burst before the final read. For receivers
send the challenge after setup, wait for the reply, then drain. The I²C
and ping cases have no drain. Save CS, SCK and both signal directions
together. Compare actual counts, decoded bytes, first reply edges and
misses before adding any board claim. See the [FPGA bench](bench-session.md)
and [fixed ping wiring](no-host.md) for existing hardware procedures.

The UART output is pad 0. SPI uses pads 0–2 for data, clock and select.
The common 1,000 bytes start at offset 8 of `ether.bin`. Ethernet
transmits on 4–5 and ping receives on 6. I²C data and clock use 0–1.
CAN transmits on 0 and receives on 1. USB uses 0–1, with pad 0 low at
idle for either speed. USB vectors store the pair as one byte per bit
time, CAN stores one level per byte, Ethernet stores bytes in wire order.
Use only a digital peer with suitable pin directions and voltage levels.

## Where the processor claims appeared

- [ISA](isa.md#differences-from-the-rp2040) omitted the sniffer and gave
  only a CPU loop for queue transfers. Both entries now include DMA.
- [Architecture](architecture.md) and [Start here](start-here.md) attributed
  checksums, queue moves and coding to the CPU. The USB example now refers
  to a particular implementation. Software can watch stalls if configured.
- [Demo](demo.md) said machines could only hand data to the processor.
  One DMA pacing signal can suffice when the other queue keeps up.
- [Project introduction](../README.md), [datasheet introduction](info.md)
  and [tour](tour.md) now distinguish the nearby processor from DMA.
  [What each addition buys](what-each-addition-buys.md) already scopes
  its comparison to Mimic. Earlier host-composed pings describe that
  particular driver.
