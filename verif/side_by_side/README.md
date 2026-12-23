# One program on two chips

> **[E1 rehearsal](../../docs/adopting-e1.md) · Do not merge.** Examples assume reset settings unless stated otherwise. Earlier build and board results belong to their recorded revisions. [E1 physical record](../../docs/adopting-e1.md#physical-record).

**Rehearsed in simulation. No board result yet.** One Pico is the host,
first chip under test and recorder. Leave all jumpers in place. The
DE10-Standard runs the unmodified 24 MHz image. Allow 45–75 minutes for
one operator with the tools installed, including wiring and compilation.
Allow another 20–45 minutes for first-time tool downloads and setup.
These are estimates.

The [inventory](#paired-programs) covers the 34 and 22 incoming programs
separately. All 56 have a runnable, bounded exercise. Two video tests
observe a reduced bus. Two tests have only FIFO evidence. The final 89
lines are [local programs](#local-programs) on Mimic against the model.
A line describes exactly one vector, never an entire protocol.

## Prepare before wiring

Use a checkout with LF line endings, PowerShell from the repository root,
an x86-64 Linux environment in WSL with the [build prerequisites](../../tools/setup_env.sh),
Python 3 with pytest there, and Python on Windows. The Linux steps need
the two pinned source trees and the official assembler. The setup script
fetches them outside the checkout. If already set up, start with the
second WSL command. Keep the Windows working directory on a drive
visible to WSL. Stop at any nonzero exit code.

```powershell
wsl bash -lc 'bash tools/setup_env.sh'
wsl bash -lc 'source ~/mimic-tools/env.sh && make -C verif/replay && PYTHONPATH=verif/replay:sw python3 -m pytest -q -p recorder verif/side_by_side'
wsl bash -lc 'source ~/mimic-tools/env.sh && python3 verif/side_by_side/prepare.py ../pico-load'
py -m pip install mpremote
```

Expect a Verilog replay count and a passing test summary, then
`56 paired + 89 library` and a byte count. The negative test changes the
FPGA copy of the fast square wave's SET high to SET low. It passes only
when the runner reports the first bad tick and fails the batch. Its
required output is shown [below](#run). The executable data are generated
locally. No assembler, source trees or reference model go on the Pico.

[prepare.py](prepare.py) checks every instruction against `pioasm`, as
well as origin, wrap points and side-set metadata. It rejects missing or
additional programs. [vectors.py](vectors.py) supplies pin groups, shifts,
entry PC, initial registers, TX words, IRQs, optional helpers and duration.
One JSON line carries the words, settings and expected result. SM0 loads
at zero, including jump tables. Neither loader relocates a JMP or patches
the words. [compare.py](compare.py) programs both chips through the same
host calls. [bench.py](bench.py) writes PIO0 directly on the Pico and
uses [the SPI host](../../sw/board/pico_fpga.py) at 1 MHz on the second pass.
While stopped, the FPGA reads every loaded word back via the program
counter. A readback failure stops the run before recording. After a CRC
case SM0 also clears the virtual CRC control pins. They can otherwise
change the next frame or a later program that reads the pin vector.

### Check space

The staged directory is about 215 KiB including the five driver modules.
The generator rejects over 512 KiB. Use a clean RP2040 Pico with recent
MicroPython supporting `rp2.DMA` and no startup code using either PIO.
The file system must have at least 512 KiB free. The script streams one
row at a time. The largest recording is 1,900 bytes. With Unix MicroPython
on the build machine, repeat the separate allocation check from PowerShell.

```powershell
wsl bash -lc 'check=$PWD/verif/side_by_side/fit.py && cd ../pico-load && micropython -X heapsize=160K "$check"'
```

[fit.py](fit.py) imports the staged files, builds the configurations and
allocates both captures on a 160 KiB heap with hardware stubs. It prints
free space at checkpoints. The firmware, DMA and actual heap fragmentation
on a Pico may differ.

## Wire once

Power both boards off. Disconnect other experiments. Use a 63-row board.
Point the Pico USB socket toward row 1. Put physical pin 1 in C1 and
pin 40 in H1 across the trench. Check that C20 is pin 20 and H20 pin 21.
A–E share a row, F–J share the other half. Use the
[header identification checks](../../flow/fpga/de10_standard/README.md#the-header)
before connecting. Numbers below are physical header positions, not FPGA
package pins. **Avoid header 11 (5 V) and 29 (3.3 V). Never join supplies.**

| Breadboard hole | Pico | Header | Signal |
| --- | --- | --- | --- |
| J19 | GP17, pin 22 | 1 | CS, GPIO[0] |
| J17 | GP18, pin 24 | 2 | SCK, GPIO[1] |
| J16 | GP19, pin 25 | 3 | MOSI, GPIO[2] |
| J20 | GP16, pin 21 | 4 | MISO, GPIO[3] |
| J18 | GND, pin 23 | 12 | short return next to SCK |
| A3 | GND, pin 3 | 30 | second return |

Keep SCK short and away from data. Connect J5 (Pico pin 36, 3V3 OUT)
to a local positive rail. Use two 2.2 kΩ resistors from that rail to B1
and B2. These pull GP0 and GP1 high when released. The Pico pulls the
other six inputs down internally. Add **one 330 Ω series resistor across
E–F in each row 25 through 32**. Each row below connects a Pico jumper
on the left to a DE10 jumper on the right through that resistor.

| Pico | Jumper from Pico to left | Right to header | Chip pad |
| --- | --- | --- | --- |
| GP0 | A1 to A25 | J25 to 13 | 0, GPIO[10] |
| GP1 | A2 to A26 | J26 to 14 | 1, GPIO[11] |
| GP2 | A4 to A27 | J27 to 15 | 2, GPIO[12] |
| GP3 | A5 to A28 | J28 to 16 | 3, GPIO[13] |
| GP4 | A6 to A29 | J29 to 17 | 4, GPIO[14] |
| GP5 | A7 to A30 | J30 to 18 | 5, GPIO[15] |
| GP6 | A9 to A31 | J31 to 19 | 6, GPIO[16] |
| GP7 | A10 to A32 | J32 to 20 | 7, GPIO[17], start marker |

Set SW9 **up**, SW0–4 down, to hold inputs 11–15 at zero. During
capture the SPI inputs 8–10 are idle (CS high, clock and last data bit
low). The simulator includes that high CS in full pin reads. Keep both
boards powered during the run. Before driving the Pico pads the script
checks that the FPGA released them. On the return path it puts all Pico
pins back in input mode before loading the FPGA. The resistors limit
current in case of a mistake. Never use the wires to power either board.

## Run

Use the FPGA tools' command shell environment in PowerShell. Budget
10–20 minutes for compile and programming, 15–25 minutes for wiring,
5–10 minutes for copying and 1–3 minutes for the run, plus time to
review results. For the board's programming cable, use the programmer's
Auto Detect and select the Cyclone V FPGA device. See the
[programming instructions](../../flow/fpga/de10_standard/README.md#step-1-build-and-load-the-fpga).

```powershell
Push-Location flow/fpga/de10_standard
quartus_sh --flow compile de10_mimic -c de10_mimic
Pop-Location
```

Check 41.667 ns, positive setup and hold slack and no missing clocks.
Load `output_files/de10_mimic.sof` from that build with Program/Configure.
Check LEDR0 and LEDR2 on and LEDR1 blinking. Tap KEY0 to reset the
chip before starting. Check the serial port and change COM9 as needed.

```powershell
py -m mpremote connect list
$port = 'COM9'
py -m mpremote connect $port exec "import os,rp2; v=os.statvfs('/'); print(v[0]*v[3],rp2.DMA); assert v[0]*v[3]>=524288"
Push-Location ../pico-load
py -m mpremote connect $port cp -r mimic :
py -m mpremote connect $port cp bench.py compare.py pico_fpga.py cases.jsonl :
Pop-Location
py -m mpremote connect $port exec 'import bench; bench.main()' | Tee-Object -FilePath ../side-by-side.txt
```

Expect one line per program, then the total. For example, a clean run
would include these lines in order, with others between them.

```text
addition same
squarewave_fast same
library/wiegand_rx same
145 programs, 0 different
```

The deliberately bad run in simulation must contain this line.

```text
squarewave_fast Pico/FPGA tick 1 pins 03 vs 02 (xor 01)
```

A difference is a failure, even if familiar. The runner continues through
comparisons, then raises on any difference. The left and right values
follow the printed labels. XOR bit 0 here means GP0. An SPI ID error,
sync already high, lost sync, timeout, incomplete total or traceback is
never a pass. Check grounds and header orientation, the selected 24 MHz
image, SPI wires and GP7 first. After interruption reset both boards
before retrying. Keep the log and the exact generated batch together.

## What the recorder resolves

Both machines use **the same integer divider, 1,200**, and run their
helpers in sync. Pico system clock 120 MHz gives a 10 µs tick. Mimic at
24 MHz gives a 50 µs tick. The ratio of each stimulus interval to the
tested machine's tick is identical. These are slowed logic tests.
Preload the same TX list, pin latches, directions, X/Y and IRQ conditions
before starting. A helper can shift one or two stimulus bits at a time
from a preloaded FIFO. A single CTRL write enables all participants and
restarts their dividers. SM1 marks tick zero on GP7, independently of
the first data edge. For the 32-word encoder it repeats the existing
MOV at address 8 with a side-set and inverted marker output.

PIO1 waits for the marker at eight times the tick rate. It delays two
cycles, then samples all eight levels every eight cycles. Thus there is
**one sample per tick**, nominally 3/8 to 4/8 of a tick after its start,
plus input synchronization, propagation and independent oscillator drift.
DMA packs four samples per word, earliest byte first. The comparison
requires the same level on **every recorded tick**, with zero ticks of
tolerance. This tests edge order, simultaneous changes, durations and
both ends of the window. No alignment to a convenient data edge,
stretching, or trimming. Every sample must retain sync. Compare all
SM0 RX words and the indicated IRQ bits after stopping too. Equal paired
runs must also agree with the stored model result.

The trigger hides absolute launch latency. There is no measurement of
sub-tick edge placement, between-sample glitches, voltage, rise time,
drive versus high impedance at the same level, other pins or behaviour
outside the window. FIFO and IRQ checks cover final values, not arrival
times. Stopping takes extra host time. Vectors use settled results or
full FIFOs. The rehearsal lets execution continue 400 more ticks before
stopping. No claim about the maximum rate, real partners, internal state
equivalence or electrical compliance follows from a match.

## Paired programs

Each **yes** applies to the exercise shown. Inputs generated by a helper
are recorded too. GP numbers are the same on both passes. Where a program
only receives, check its result as well as the incoming wire. The last
column gives the reason for narrowing a run where applicable.

### First 34

| Program | Runs | Evidence and limits |
| --- | --- | --- |
| `addition` | Yes, FIFO only | No data output. Two sums, 26 and 15 |
| `apa102_mini` | Yes | GP0 data and GP1 clock for two words |
| `apa102_rgb555` | Yes | Preload Y, clock a pixel pair on GP1 with data on GP0 |
| `blink` | Yes | GP0, count 9 |
| `clocked_input` | Yes | GP0 data, GP1 clock, two RX words |
| `differential_manchester_rx` | Yes | GP0 generated transitions and an RX byte |
| `differential_manchester_tx` | Yes | GP0 phase changes for one word |
| `hello` | Yes | Four FIFO levels on GP0 |
| `hub75_data_rgb888` | Yes | Six data pins and clock. Original bit plane, no patch |
| `hub75_row` | Yes | Five address bits, latch and enable on GP5–6 |
| `i2c` | Yes | GP0–1, inverted enables and pull-ups, one byte with no acknowledging target |
| `set_scl_sda` | Yes | Run the four state words in sequence on GP0–1 |
| `manchester_rx` | Yes | Generated GP0 half bits and RX bytes |
| `manchester_tx` | Yes | GP0 transitions from one FIFO word |
| `nec_carrier_burst` | Yes | Force IRQ7, record one burst on GP0 |
| `nec_carrier_control` | Yes | GP6 helper pulses when it consumes IRQ7. Closely spaced events can coalesce |
| `nec_receive` | Yes | Synthetic demodulated GP0 pulses, eight-bit RX threshold |
| `onewire` | Yes | GP0 pulled high, eight write slots and RX. No presence partner |
| `pwm` | Yes | GP0, period register 20, level 5 |
| `quadrature_encoder` | Yes | Generated Gray steps on GP0–1, first four FIFO counts |
| `quadrature_encoder_substep` | Yes, FIFO only | All memory occupied. Static GP0–1 high, first time and position pair, no moving encoder |
| `spi_cpha0` | Yes | GP0 data loopback, GP1 clock and RX |
| `spi_cpha1` | Yes | Same wires with second phase and RX |
| `spi_cpha0_cs` | Yes | GP0–2 include select, preload counters, check RX |
| `spi_cpha1_cs` | Yes | Second phase with select and RX |
| `squarewave` | Yes | GP0 explicit branch |
| `squarewave_fast` | Yes | GP0 every tick |
| `squarewave_wrap` | Yes | GP0 wrap and delays |
| `st7789_lcd` | Yes | GP0–1, two bytes without display |
| `uart_rx` | Yes | Generated GP0 byte 96 hex and RX with stop check |
| `uart_rx_mini` | Yes | Same byte, automatic push |
| `uart_tx` | Yes | GP0 start, data and stop for two bytes |
| `ws2812` | Yes | GP0 pulse widths for 24 bits |
| `ws2812_parallel` | Yes | Three parallel outputs and four bit planes |

### Additional 22

| Program | Runs | Evidence and limits |
| --- | --- | --- |
| `audio_i2s` | Yes | GP0 data, GP1–2 bit and channel clocks |
| `audio_i2s_swapped` | Yes | Same pins, swapped channels |
| `audio_spdif` | Yes | GP0 transitions on one input word |
| `autobaud` | Yes | Generated GP0 pulses, RX interval counts |
| `probe` | Yes | Write command on GP0, clock on GP1. No read target |
| `probe_oen` | Yes | Second program also named probe, with enable and clock on GP1–2 |
| `pwm_one_bit_dither` | Yes | GP0 pulse lengths from packed parameters |
| `pwm_two_bit_dither` | Yes | GP0 with the second dithering loop |
| `sd_clk` | Yes | GP0 clock, no card |
| `sd_cmd_or_dat` | Yes | Send path, GP0 and executable control words. No card reply |
| `usb_edge_detector` | Yes | GP0–1 post-inversion levels, IRQ4 via GP6, IRQ2–3 read back |
| `usb_edge_detector_debug` | Yes | Same plus GP2 debug output |
| `usb_nrzi_decoder` | Yes | GP0–1 pattern and periodic IRQ4 partner, RX bytes |
| `usb_nrzi_decoder_debug` | Yes | Same plus GP2 debug output |
| `usb_tx_dpdm` | Yes | GP0–1 state sequence and end IRQ |
| `usb_tx_pre_dpdm` | Yes | GP0–1 preamble variant and IRQ |
| `usb_tx_dmdp` | Yes | Reversed output mapping and IRQ |
| `usb_tx_pre_dmdp` | Yes | Reversed preamble and IRQ |
| `video_24mhz_composable_default` | Yes, reduced | IRQ4 starts a colour run and a 32-bit raw transfer. Seven of 16 colour bits fit beside sync |
| `video_24mhz_composable_raw1p_2cycle` | Yes, reduced | Same seven-bit limit, two-cycle raw transfer at address 14 |
| `video_htiming` | Yes | GP0–2 states, GP3 clock and two commands |
| `video_htiming_states` | Yes | IRQ0–1 read back, IRQ4 consumer on GP6 |

The USB exercises use logic patterns only. The full-speed edge detector
would need a 96 MHz machine and the sender 48 MHz, beyond this image.
The video runs omit full-width pixels and display timing. Keep USB,
storage, radio and display devices disconnected.

## Local programs

All 89 programs in [the example files](../../sw/examples) fit separately
within 32 instructions each. The `library/` prefix distinguishes reused
names. Each runs on the FPGA against its own precomputed reference. The
[case definitions](vectors.py) specify every preload and helper. The
generator rejects a case with neither output activity beyond the stimulus
nor an RX or selected IRQ result. These are isolated instruction exercises.

* Transmitters get short preloaded bursts. Receivers get scripted edges,
  sometimes on a separate input from their response pin. The DHT11
  case takes the missing-reply watchdog path. The long sensor and infrared
  transmissions show a prefix.
* The seven-segment case shows seven bits. The RAM case maps its strobe
  to GP4 by wrapping the input group, supplies the reply in TX and checks
  the request in RX. The packer and relay have only FIFO results.
* Multi-machine designs run one member at a time. Flags, a decoder trigger,
  register seeds or FIFO data replace partners. Ethernet receivers take
  decoded bits and a valid line. CRC cases use fixed test polynomials.
  These runs do not validate the store, a physical receiver, a complete
  packet, arbitration with a live node or a complete multi-machine stack.

## Differences and simulation scope

Keep these [documented differences](../../docs/isa.md#differences-from-the-rp2040)
visible when interpreting a result. The comparison makes no exceptions.

* RP2040 shares 32 words among four machines. Mimic has 32 per machine.
  RP2040 has 30 GPIOs. Mimic has eight bidirectional pads, eight split
  input/output pins and virtual IRQ, CRC, match, pair and store functions.
* Forced instructions run immediately on RP2040 and on the following
  clock on Mimic. This setup executes them while stopped. The comparison keeps E1 sticky output,
  inline enable and bit selection disabled.
* Mimic adds MOV to PINDIRS, WAIT on JMP_PIN, watchdogs, divider tracking,
  line coding, CRC, FIFO links, peek, store and register inspection.
  The paired programs do not require those extensions. There is no
  adjacent PIO block on Mimic. Words for previous or next IRQ select
  local flags and indexed FIFO MOV words act as no-ops.
* Reserved MOV operation 3 inverts and reverses on measured RP2040
  silicon. Mimic copies unchanged. Reserved IN and MOV source 4 read
  zero on both. Neither the reserved MOV difference nor the previously
  corrected full-RX autopush stall rule is grounds to discard an edge.
  The RGB555 header interpretation differs from the observed instruction
  sequence in the [catalogue](../../docs/protocols.md). Compare the words.
* The [separate instruction checks](../../docs/verification.md) discuss
  emulator disagreements about conditional FIFO operations, autopull,
  32-bit shifts, stalled OUT, side-set priority, EXEC, high pins and
  version-specific opcodes. Those are distinct from silicon measurements.

[test_bench.py](test_bench.py) executes the board entry point. It models
both targets with the reference core, translating Pico register accesses
and modelling SPI transactions. It runs the sampler instructions on a
third model and drains its RX words into the simulated DMA buffer.
The build reference uses six system clocks per tick, rehearsal eight,
retaining equal helper dividers and time for the two synchronizer stages.
Host gaps are compressed. The replay plugin checks the core's pad levels,
directions and bus replies in RTL on every simulated clock. It does not
exercise the physical Pico, DMA engine, SPI bit timing, FPGA wrapper,
PLL, placement or wiring. Agreement between two instances of the model
alone cannot establish silicon compatibility.
