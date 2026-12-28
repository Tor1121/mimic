# How much work reaches the processor?

**Mimic answers full-speed USB at 48 MHz without a processor in the loop. At
the same clock a Pico has to give a whole core to that job.** Every version
that used interrupts answered too late, 10,000 times out of 10,000. The best
of them took 0.729 µs and the limit is 0.625 µs. With its second core doing
nothing else the Pico took at most 0.521 µs. Mimic takes 0.396 µs.

**At 125 MHz the Pico meets every deadline here**, full-speed USB included,
for about 284 processor clocks per message. It also needs almost no processor
time for the other jobs, has more room to record and can send from its own
RAM. The Pico figures are one run on one Pico W
([log](../verif/pico_dma/readings-2026-12-28.txt), December 28, 70 cases,
no data error). Mimic's figures come from its Verilog, not from a board.

For UART, Mimic's host can cut 40,080 SPI clocks to 2,008 (V) if it can
pace the bytes for the entire transmission. The Pico can send from its
own RAM by DMA. A Pico is a whole computer with 264 KB of RAM and costs
a few dollars. Mimic needs a host to load it over SPI.

**P** means measured on a Pico W. **V** means checked on Mimic's Verilog,
including conversions from clock counts at the stated rates. **E** means estimated, including nominal
settings, static counts and the protocol limits used here. Unless marked
P or V, numbers below are E. A processor clock and an SPI clock measure
different things. Host DMA can shift data while the host CPU does other work.

Read the arrow as ordinary driver → **fewest tested SCK clocks**. The Pico
columns give the run at 48 MHz and then at 125 MHz. Its clocks are the
processor time lost while the message is on the wire, without a competing
interrupt. Preparing a message is not in them, nor in Mimic's column. For
USB they come from the best version at each clock (the `BEST_AT` lines of
[results.py](../verif/pico_dma/results.py)), and the reply is the worst of
20,000, half of them with a competing interrupt.

| Job | Pico processor clocks/message (P) | Mimic host SCK/message (V) | Worst Pico reply (P) | Worst Mimic reply (V) | Limit (E) | Who does better? |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| UART, 1,000 bytes | 1 / 248 | 40,080 → **2,008** | — | — | No reply | Pico DMA needs no external feed |
| SPI, 1,000 bytes | 251 / 499 | 40,160 → **2,120** | — | — | No reply | Pico DMA needs no external feed |
| Record 16 pins, 1,000 samples | 3 / 0 | 41,000 → **33,008** | — | — | No reply | Pico already has the result in RAM |
| Record 16 pins until full | 3 / 0 | 41,960 → **33,776** | — | — | No reply | Pico: 99,130 samples (P) against 1,024 (V) |
| Ethernet, 1,000 bytes plus CRC-32 | 131 / 2 | 20,360 → **2,176** | — | — | No reply | Pico avoids SPI staging. Both generate CRC in hardware |
| I²C pointer and four-byte read | 5 / 5 | 0 → **0** | 0.229 / 0.088 µs | 0.0625 µs | ≤3.45 µs | Even: both answer on their own |
| Fixed Ethernet ping | 58 / 34 | 0 → **0** | 10.313 / 10.280 µs | 11.475 µs | ≥9.6 µs gap, no echo maximum | Mimic repeats. This Pico program rearms between pings |
| CAN, eight data bytes | 57 / 54 | 360 → **40** | 2.188 / 2.200 µs | 2.167 µs | 2 to 3.5 µs in this test | Even: both answer on their own |
| USB low speed, SETUP + DATA0 | 280 / 280 | 480 → **232** | 2.396 / 2.280 µs | 2 µs | 1.333…–4.333… µs | Both in time. Mimic checks CRC in hardware |
| USB full speed, SETUP + DATA0 | 2,358 with a whole core / 284 | 480 → **232** | 0.521 / 0.312 µs | 0.396 µs | 0.166…–0.625 µs | Mimic at 48 MHz. At 125 MHz both in time |

## Full-speed USB, version by version

The Pico checks the CRC-16 of the packet in software and has 0.625 µs for
the answer. The tick marks of the board's timer are two clocks apart. All
figures are the slowest of 10,000 answers (P), quiet and then with a
competing interrupt.

| Version | 48 MHz | 125 MHz |
| --- | --- | --- |
| Interrupt, below the competing one, 32 bits at a time | 0.729 / 3.729 µs, **all late** | 0.312 / 0.536 µs |
| The same, 16 bits at a time | 2.854 / 5.771 µs, **all late** | 0.312 / 0.376 µs |
| Interrupt with the highest priority, 32 bits | 0.729 / 0.729 µs, **all late** | 0.312 / 0.312 µs |
| The same, 16 bits | 2.854 / 2.854 µs, **all late** | 0.312 / 0.312 µs |
| Core 1 does nothing else, 32 bits | 0.479 / 0.521 µs | 0.312 / 0.312 µs |
| The same, 16 bits | 1.563 / 1.563 µs, **all late** | 0.312 / 0.312 µs |

Three things follow. The best interrupt version misses at 48 MHz by five
clocks, so a cleverer program might still make it: this shows what these six
versions do, not what no Pico program can do. Smaller steps made it worse
at 48 MHz, because the extra work per step does not fit between two pushes.
And a Pico normally runs at 125 MHz, where all six are in time.

## What goes over SPI?

These are **transactions / bytes / SCK clocks** (V), setup first and then
per message. Each transaction holds chip select low once. Count both
directions together. The [port test](../verif/pico_dma/test_port.py)
clocks the actual [SpiBus](../sw/mimic/spi.py) encodings through
`mimic_spi` and `mimic_core`. It checks returned data, output waveforms
and FIFO errors. An extra diagnostic read after each test is outside the
job. The bench exposes all 16 inputs separately, as on the replay bench.
On a board with shared host pins the capture needs a separate pin mapping.

The ordinary path sends a command per word. The stream path combines
consecutive words with `write_stream` or `read_stream`. Each program
upload and each contiguous store block gets one data transaction. Pointers
are separate. Each instruction still takes two data bytes and each store
access four, even for a 16-bit sample. Four-line mode speeds up FIFO data
only. Every command still takes eight clocks.

- **UART.** Ordinary **26 / 122 / 976** then **1,002 / 5,010 / 40,080**.
  Stream **23 / 119 / 952** then **3 / 4,011 / 32,088**. Direct on one
  line uses the same stream setup then **1 / 1,001 / 8,008**. Four lines
  take **24 / 124 / 992** then **1 / 1,001 / 2,008**.
- **SPI.** Ordinary **31 / 137 / 1,096** then **1,004 / 5,020 / 40,160**.
  Stream **23 / 129 / 1,032** then **5 / 4,021 / 32,168**. Direct on one
  line uses that setup then **5 / 1,018 / 8,144**. Four lines take
  **24 / 134 / 1,072** then **5 / 1,018 / 2,120**. The 999 count needs
  a wide write. Switch to eight bits, send the payload in one transaction,
  read the completion token and restore the width.
- **Recording.** Ordinary upload **17 / 53 / 424** then
  **1,025 / 5,125 / 41,000** or **1,049 / 5,245 / 41,960** at capacity.
  Stream upload **2 / 38 / 304** then **26 / 4,126 / 33,008** or
  **26 / 4,222 / 33,776**. Both include arming and stopping. The recorder
  writes the store. A live FIFO drain would need 16 Mbit/s, beyond even
  four lines at the 5 MHz core's maximum read SCK of 625 kHz.
- **Ethernet transmit.** Ordinary **91 / 393 / 3,144** then
  **509 / 2,545 / 20,360**. Stream **64 / 366 / 2,928** then
  **4 / 2,040 / 16,320**. Both use 506 halfwords, a pointer, a stream
  start and a go signal. Direct on four lines takes **65 / 371 / 2,968**
  then **6 / 1,034 / 2,176**. Set the existing transmitter to pull after
  eight bits. Send the two counts in separate words in one transaction, switch
  width, queue eight preamble and delimiter bytes, signal go, feed the
  1,000 bytes in one transaction and restore the width. One line tops out
  at 5 Mbit/s even with the SPI filter off at a 20 MHz core clock.
- **I²C and ping.** I²C setup falls from **410 / 1,880 / 15,040** to
  **74 / 1,544 / 12,352**. Ping falls from **421 / 1,975 / 15,800** to
  **72 / 1,626 / 13,008**. Its nine store blocks have separate pointers.
  Both use **0 / 0 / 0** per request. There is no payload to feed.
- **CAN.** Ordinary **59 / 235 / 1,880** then **9 / 45 / 360**.
  Stream upload **30 / 206 / 1,648** with the same drain. Reading all
  four words in one transaction takes **1 / 17 / 136** on one line.
  Four lines take **31 / 211 / 1,688** then **1 / 17 / 40**.
- **USB.** Ordinary low-speed setup **179 / 703 / 5,624** and full-speed
  setup **186 / 726 / 5,808**. Stream uploads **87 / 611 / 4,888** and
  **88 / 628 / 5,024** respectively. Both paths use **12 / 60 / 480**
  per request. A single-line burst read of the three words brings the
  total to **6 / 38 / 304**. Four-line setups **88 / 616 / 4,928** and
  **89 / 633 / 5,064** give **6 / 38 / 232** at either speed.

CAN and USB have no outgoing host payload. The faster reads assume one
known-length good message waiting after ACK. They keep 32-bit words.
USB still checks status and clears flags. Use the ordinary driver's
polls for uncertain arrivals and lengths. An ACK itself takes no host
approval. An undrained receive queue will eventually fill.

### What the host must do during a send

With the store the host can leave after starting the job. Direct FIFO
writes use an eight-bit host width. Hold chip select low, send one command,
then supply exactly one byte per interval. Use a timer or paced DMA, or
spend host time waiting. There is no fresh status byte between words.
Feeding too fast loses data. Feeding too slowly can add idle time or
break an Ethernet frame. These SCK savings alone cannot tell us host CPU
time.

The [schedules](../verif/pico_dma/traffic.py) use eight core clocks per
SCK. At 48 MHz, UART takes one byte every 480 clocks and SPI every 432.
Subtract 64 clocks on one line or 16 on four for the byte itself. Wait
the remainder with SCK low. Ethernet uses all 16 available clocks per
byte at 20 MHz on four lines. It has no margin for an ongoing slowdown.

UART from first start through final stop took **480,000 clocks or
10.000 ms (V)** from the store and with exact pacing. The more forgiving
496-clock spacing gave **495,984 clocks or 10.333 ms (V)** on either
width. The extra 16 clocks occur in 999 gaps. These times exclude setup
and staging. A test that removes all four-line pauses detects FIFO overflow.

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
  99,130 in the remaining contiguous main RAM (P). Mimic's [StoreAnalyser](../sw/mimic/drivers/logic_analyser.py)
  takes five clocks per sample at 5 MHz and holds **1,024 (V)** in its
  selected bank. Switching banks during recording would be a different job.
- **Ethernet.** For transmit, chained channels supply preamble and delimiter,
  sniff only the frame, copy the reversed and inverted accumulator, and
  append its four bytes. The peer checks both Manchester halves. For ping,
  both accept the [same fixed echo](no-host.md#an-address-answer-and-a-fixed-ping).
  Pico compares one level per bit including FCS against a separately built
  template, then sends a stored answer. This Pico program handles one shot per arm. Mimic can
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
  including CRC5 and the DATA0 prefix. The Pico combines table entries
  for eight received bytes to predict the encoded CRC-16/USB. PIO
  compares that prediction and emits the ACK. The two requests are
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
The Pico trials instead fold groups of received levels.

### Which USB result counts?

At each speed and each system clock, run each configuration quiet and
loaded. The competing interrupt always runs on core 0.

- `normal` gives the competing interrupt priority over the RAM packet handler.
- `high` gives the packet handler highest priority. The competing interrupt
  can now be delayed or interrupted.
- `poll` leaves core 0 free for the competing interrupt. Core 1 polls the
  receive FIFO and calculates the CRC from RAM with interrupts disabled.
  It occupies **one whole core** throughout the test window, even when
  waiting. The low-speed window alone costs 6,720 clocks at 48 MHz or
  17,500 at 125 MHz (E). Full speed costs 1,536 or 4,000 (E). The log
  includes the extra start and stop time. Elsewhere core 1 sleeps.

Each configuration tries two 32-bit pushes and four 16-bit pushes. The
last 16 levels index a 128 KiB table in the RAM previously used for CAN.
The last short push costs one lookup instead of three. It also doubles
the number of packet interrupts from two to four in the interrupt versions.
Polling needs zero packet interrupts. Both sizes stay in the image for
the test. On the board the shorter one never came out ahead: it was slower
at 48 MHz and cost more processor time at 125 MHz.

The [log checker](../verif/pico_dma/results.py) ranks a quiet and loaded
pair together by total deadline misses, then worst reply, then worse
median. Keep 16 bits only if it improves that ordering within the same
mode and clock. Break remaining ties between modes or clocks by the
larger of the two combined processor costs, preferring fewer clocks.
`BEST_AT` gives the choice per clock. `BEST` chooses across clocks.
Report misses even if every version misses. A wire or instrumentation
error invalidates the run.

### Counting work

Each trial starts armed. The processor still does work between trials.
`arm/msg` reports elapsed clocks for resetting and loading **both** ends,
including peer preparation. It includes the program load, unlike the
in-flight cost. One-time table construction, decoding the captured wave,
sorting and printing are outside both. This is a burst experiment.
Do not infer a sustained zero-CPU message rate.

Core 0 runs the same counted RAM loop three times. SysTick counts system
clocks. Holding the amount of idle work fixed makes the extra elapsed
clocks the idle capacity lost. The idle calibration checks four clocks
per iteration plus fixed overhead. During the window only the two
test sources can interrupt core 0.

- `gross` is (job clocks − idle clocks) / trials.
- `control` is (DMA control clocks − idle clocks) / trials. It includes bus
  waiting and, in a loaded run, the competing interrupt. The USB control
  preloads the correct check and ACK without running the packet handler.
  The autonomous jobs repeat unchanged as their own control.
- `net0` is gross minus control. Keep signed noise. Compare gross too,
  especially where the two active runs do the same thing.
- `core1` charges the entire polling interval per message, timed on core
  1 from just before it signals ready until released after the window.
  It is zero in the controls and both interrupt modes. `combined` is
  net0 plus core1. This counts the opportunity cost of dedicating a core.
- `IRQ/msg` counts only job interrupts. `handler_max` is the longest timed
  section inside the USB handler. It excludes exception entry, prologue,
  final bookkeeping and return. A planning **estimate** for either handler
  is 320 clocks per complete interrupt without bus waits. The larger
  compiled routine fits in 128 halfwords including constants and both
  branches. Allow two clocks per halfword plus 64 for stacking, multiple
  register transfers and return. In normal mode add up to 160 estimated
  clocks for one competing interrupt under the same assumptions. These
  are planning estimates. There is no verified worst-case bound on bus waits.
- For each timed case the board runs 10,000 requests per clock and load
  setting. The second interrupt runs 96 NOPs near the request end.
  `busy_min..max` measures its body in clocks, including flag clearance
  and any preemption in high mode. Divide by MHz for µs. PIO1 marks the
  request boundary and looks for the reply every two system clocks. The reported delay
  is one plus twice the number of misses, with up to one clock of rounding
  plus pad and synchronizer uncertainty. The median averages the two
  middle readings. A near-boundary result needs an external check.

## Run in Windows Command Prompt

The [Pico W UF2](../verif/pico_dma/pico_dma.uf2) was built with Arm GCC
14.2.1 20241119 and Pico SDK 2.1.1 in Release mode. Its SHA-256 is
`1277492d897e7ed88514e256c28bc8caa4903b8821097ab744f6aab2f516e908`.

Allow about **8–12 minutes (E)**. The 70 cases include 48 USB cases.
The timed windows alone take about 264 seconds for 600,000 requests
with a control and idle pass each. Budget another 175–415 seconds for
1.2 million preparations and checks at roughly 10,000–24,000 clocks
each, plus the untimed cases and output. The saver times out at 15
minutes. The run of December 28 finished within that.

1. Back up MicroPython files and disconnect all wires. Hold BOOTSEL while
   connecting USB. From the checkout root use the drive letter for
   **RPI-RP2** in place of `E:`. Compare the digest before copying.

   ```bat
   certutil -hashfile verif\pico_dma\pico_dma.uf2 SHA256
   copy /b verif\pico_dma\pico_dma.uf2 E:\
   py -m pip install pyserial
   py -m serial.tools.list_ports
   ```

2. Substitute the actual COM port. Use a new filename each time.

   ```bat
   py verif\pico_dma\save.py COM7 pico.txt
   py verif\pico_dma\results.py pico.txt
   ```

   The board waits for the serial connection. Leave it open through
   `END PICO-DMA PASS` or `END PICO-DMA FAIL`. The saver preserves the
   log even on failure and runs the checker. The second command checks
   it again. A deadline miss yields a failing exit status but still
   appears in the comparison. Replug to repeat.
3. Download the [Pico W MicroPython UF2](https://micropython.org/download/RPI_PICO_W/).
   Enter BOOTSEL again and copy it to **RPI-RP2**. For a download saved
   as `micropython.uf2` use `copy /b "%USERPROFILE%\Downloads\micropython.uf2" E:\`.
   Restore your files as needed.

## Rebuild and prepare January

Use Pico SDK 2.1.1 with TinyUSB, Arm GCC, CMake, picotool and Python 3
with pytest. Set `PICO_SDK_PATH` to the SDK directory. From the repository
root on Linux, with Verilator and the native C and C++ compilers on PATH,

```sh
cmake -S verif/pico_dma -B ../pico-build -DCMAKE_BUILD_TYPE=Release
cmake --build ../pico-build
make -C verif/replay
make -C verif/pico_dma
PYTHONPATH=sw:verif/replay python3 -m pytest -q -s -p recorder verif/pico_dma/test_mimic.py
PYTHONPATH=sw python3 -m pytest -q -s verif/pico_dma/test_port.py
PYTHONPATH=sw python3 -m pytest -q verif/pico_dma/test_pio.py verif/pico_dma/test_results.py
python3 verif/pico_dma/january.py ../january
```

The first test checks driver accesses and pad values clock by clock
against Verilog. It bypasses SPI transport delays. The second drives the
SPI wires through Verilog. The last uses the instruction model with ideal
FIFO service, native C arithmetic and planted logs. These tests provide
no RP2040 measurements.

**January FPGA work is pending.** The [exporter](../verif/pico_dma/january.py)
writes one JSON plan per configuration and the peer vectors. Reset between jobs.
Check the board clock and pad mapping before connecting anything. The
recording needs a 5 MHz core clock and all 16 inputs. Each JSON pair gives
MOSI hex and expected register data on reads, excluding the status byte.
Use one select per pair. Load setup once, then count the message exchanges.
The `alternatives` field gives setup then message lists for `stream` and
the available FIFO widths in lines (`1`, `4`). Each exchange adds the
number of data lines and extra core clocks between data bytes. Use the
same eight core clocks per SCK as the port test. That bench allows 16
extra core clocks per exchange for chip select and starts the recording
counter at arm release.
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
