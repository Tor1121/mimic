# January logic analyser session

**Rehearsed in simulation only. Not yet run on the board.** DE10-Standard,
Pico W with MicroPython, Windows, eight-channel digital analyser. Use the
[preparation steps](#preparation) before bench day.

## Run sheet

**All pin numbers, pulls and voltages — check before connecting.** Verify
the manual, pin 1, grounds, bank voltage and analyser ratings with a meter.
Power off before moving leads. Common ground at header 12/30, short 3.3 V
logic leads only. Leave analyser power disconnected. **No 5 V signal to
the FPGA.** Avoid header 11 and insulate USB VBUS. Never tie supplies.
Use only logic probes and the specified passive fixtures. No loads, live
target buses, motors, coils, sensors or transceivers.

Keep Pico GP17/18/19/16 on header 1/2/3/4 (CS/SCK/MOSI/MISO) and Pico
GND 23/28 on 12/30. Separate SCK and CS from the data wires. SW9 down
unless stated. Verify each SOF's timing and LEDR0/2. Tap KEY0 after loading
and before each new case. Remove the previous fixture first.

1. **Stop gate, 24 MHz FPGA, SPI only.** From the Pico REPL run

   ```python
   import pico_fpga, selftest, store_demo
   h = pico_fpga.connect()
   print(selftest.run(h))
   ```

   **STOP** unless eight bytes are correct and the result is True. Then
   run `print(store_demo.run(h))` on this disposable test image. This
   overwrites the entire 4 KiB store. **STOP** unless True and five
   correct lines (2,048 words twice with complementary patterns, streams,
   look-up, pages, upper half with lower half preserved). Keep the logs.
   Check the build, wiring and SPI readback before retrying either gate.

2. **External UART, same SOF.** D0 on header 17 (pad 4, weak 3.3 V
   pull-up). For every capture enable D0–D7 in order at **24 MHz** in
   PulseView, 10% pretrigger, no decimation. Arm falling D0, 4 M samples
   (167 ms), then `print(selftest.run(h))`. Save as `uart.sr`. Run
   `py check.py uart uart.sr` on the PC. Expect 750000 baud 8N1,
   `00 ff 55 aa 4d 69 6d 63` and True on Pico. Stop on a self-test failure.

3. **Blind rounds, 40 MHz FPGA.** Work through the [table](#rehearsal-table)
   excluding dual. For each row wire the indicated map with power off, load the SOF again, reset, and run
   `import january` then `go = january.load("aud")` using the row ID in
   place of aud. Arm the listed edge with **4 M samples at 24 MHz**
   then call `go()` once. Save as `aud.sr` and run
   `py check.py aud aud.sr` substituting the same ID twice. Record skips
   if a fixture or verified clock is unavailable. Keep the analyser armed
   until the capture finishes. Hold reset or power down to stop repeating outputs.

4. **Low-speed USB, 24 MHz FPGA.** Use only the [board step 3](../README.md#step-3-a-usb-device-on-a-real-computer)
   fixture, unplugged. D0 = D+ at 15, D1 = D− at 16, 33 Ω in series
   on each, 1.5 kΩ D− pull-up to verified 3.3 V (29), ground 30,
   VBUS isolated. Run `import usb_demo, pico_fpga` and
   `usb_demo.run(pico_fpga.connect())`. At “waiting for the computer”
   arm rising D0, **12 M at 24 MHz** (500 ms), then attach via a powered
   hub. Save `usb.sr`, run `py check.py usb usb.sr`. Require a complete
   SETUP exchange and ACK within 104 samples. Disconnect before rewiring.

5. **Concurrent, 40 MHz FPGA.** Follow step 3 with ID `dual`. D0–4 on
   13–17, rising D0. `go = january.load("dual")`, arm, `go()`, then
   `py check.py dual dual.sr`. Expect TLC5620 and UART 55 overlapping.

Keep originals, failures, checker output and exit code, REPL log, SOF and
source hashes, clock, sample settings, date, tool versions and wiring notes
together locally. Never put rehearsal data in board witness records.

## Preparation

Use the same checkout for both images and software. The starting revision
was `49fe66de15e1633b7c4ee00e29d21606865d1d35`. Follow
[bench session §2](../../../../docs/bench-session.md)
for the 24 and 40 MHz images. Only the second needs the wrapper CLOCK
parameter set to 40.000000 MHz in a disposable build copy. Check setup and
hold and derived periods 41.667 and 25 ns respectively. No changes to src.
The older bench session's one-half store criterion is obsolete here.

Use Python 3.10+, current mpremote, PulseView and sigrok-cli on PATH.
Test sustained eight-channel 24 MHz acquisition with the chosen driver.
Use [board step 2](../README.md#step-2-the-pico-and-the-self-test) for
MicroPython, mimic, drivers and board files including programs, selftest,
pico_fpga, usb_demo and witness. Also run `py -m mpremote cp board/store_demo.py :`
from sw. From this captures directory in PowerShell, with REPL closed,
prepare the PC-generated files and copy them to the dedicated test Pico.

```powershell
$env:PYTHONPATH = (Resolve-Path ../../../../sw).Path + ";" + (Resolve-Path ../../../../sw/board).Path
py vectors.py "$env:TEMP/jan_vectors"
py -m mpremote cp january.py :
py -m mpremote cp -r "$env:TEMP/jan_vectors" :
py -m mpremote repl
```

Check that `jan_vectors/aud.txt` exists on the Pico. Use a fresh directory
and a clean test Pico filesystem to avoid stale versions. Reimport modules
after a Pico reset. Run PC checks from this directory with edges.json
alongside check.py. PulseView must save a native single-device .sr, one
byte per sample. Do not rename, reorder or omit channels. Preserve the
pretrigger idle. If a run is clipped, retry with more samples. A driver
without pretrigger needs a different acquisition setup. The [internal
recorder](../../../../docs/logic-analyser.md) has only 1,216 one-pin samples
and is separate from these external sessions.

### Probe maps and fixtures

**Check before connecting** applies to every row. The table gives physical
header pins in D0 upward order. For 13–20 subtract 13 for the chip pad,
or 3 for GPIO index. For 33–36 subtract 21 for the output pad, or 5 for
GPIO index. Pin 11 of the chip has no output here (MISO occupies it).
A dash means the input is unused. Leave unused signal leads off. All probes
are inputs. A rising or falling arrow gives the first trigger edge.

- **Up** means released lines need verified weak 3.3 V pull-ups.
  **Down** means weak pull-downs. Confirm the actual resistor values and
  loaded edge times before using these fixtures. The simulation assumes
  ideal pulls. No external device should respond.
- **AM** requires an open-drain jumper from 13 to 14 with a pull-up.
  **IEC** needs 13–17, 14–18, 15–19 and 16–20 jumpers, one pull-up per
  pair. Check that both programs only sink or release before fitting links.
  Remove these links before any other program. If unavailable skip the row.
- **Digit** uses SW9 up and SW0–4 down for BCD zero. The board input
  selector and PCB routing were read from de10_mimic.v. Verify on hardware.
- A clock or envelope alone cannot certify an external protocol. Entries
  marked partial exercise only the stated outputs. For each ID use the
  same two commands from step 3. For example `go = january.load("xmp")`,
  arm, `go()`, then `py check.py xmp xmp.sr`.

## Rehearsal table

All rows below use a 40 MHz chip clock. The shortest completed pulse on
any **observed individual line** in the selected vector is given in chip
ticks and nominal analyser samples (ticks × 0.6). Eight samples require
333.33 ns or at least 14 ticks. A static output has no pulse to rate.
The numbers are for these settings, not every data pattern. Each row
reports the saved good / damaged session verdicts. The window is the
approximate RTL simulation span after enabling in microseconds. Use the
longer common bench capture length in the run sheet.


| ID | Program and signals | Header | Fixture | Trigger | µs | Ticks | Samples ≥8? | Good / damaged |
|---|---|---|---|---|---:|---:|---|---|
| `am230x` | am230x_host + am230x_sensor, data | 13 | AM | D0↓ | 6500 | 1080 | 648 yes | PASS / FAIL |
| `aud` | aud_tx, data 0–3/CK/SYNC, 1 MHz | 13,14,15,16,17,18 | - | D4↓ | 24 | 20 | 12 yes | PASS / FAIL |
| `monitor` | aud_mon, data 0–3/CK/SYNC, partial write (no Ready peer) | 13,14,15,16,17,18 | Up | D0↓ | 100 | 60 | 36 yes | PASS / FAIL |
| `em4100` | em4100_tag, Manchester | 13 | - | D0↑ | 33300 | 10240 | 6144 yes | PASS / FAIL |
| `biphase` | em4100_biphase, load | 13 | - | D0↑ | 33300 | 10240 | 6144 yes | PASS / FAIL |
| `psk` | em4100_psk, load | 13 | - | D0↑ | 8300 | 320 | 192 yes | PASS / FAIL |
| `field` | em4100_tag_field + em4100_field, load/125 kHz field | 13,14 | - | D1↑ | 33500 | 160 | 96 yes | PASS / FAIL |
| `nec` | ir_pdist, NEC envelope | 13 | - | D0↓ | 73000 | 22400 | 13440 yes | PASS / FAIL |
| `sircs` | ir_pwidth + ir_carrier, SIRCS envelope/carrier | 13,14 | - | D0↓ | 24000 | 263 | 157.8 yes | PASS / FAIL |
| `rc5` | ir_biphase, RC5 envelope | 13 | - | D0↓ | 29000 | 35560 | 21336 yes | PASS / FAIL |
| `speaker` | ir_pdwidth, speaker envelope | 13 | - | D0↓ | 23000 | 16900 | 10140 yes | PASS / FAIL |
| `ir6` | ir_rc6, RC6 envelope | 13 | - | D0↓ | 28000 | 17760 | 10656 yes | PASS / FAIL |
| `lpc` | lpc_host, LAD0–3/CLK/FRAME, partial write at 1 MHz | 13,14,15,16,17,18 | Up | D4↓ | 90 | 20 | 12 yes | PASS / FAIL |
| `mcs` | mcs48_cpu, ALE/PSEN only, three fetches | 33,34 | - | D0↑ | 25 | 28 | 16.8 yes | PASS / FAIL |
| `tdm` | tdm_tx, SDATA/SCLK/FSYNC at 1 MHz | 13,14,15 | - | D2↑ | 60 | 20 | 12 yes | PASS / FAIL |
| `wide` | tdm_tx_wide, same with 16-bit frame sync | 13,14,15 | - | D2↑ | 60 | 20 | 12 yes | PASS / FAIL |
| `xy` | xy2_100_tx, CLK/SYNC/X/Y, 1 MHz | 13,14,15,16 | - | D0↑ | 55 | 20 | 12 yes | PASS / FAIL |
| `xy_pair` | xy2_100_tx_lead + xy2_100_tx_follow, CLK/SYNC/X/Y, 1 MHz | 13,14,15,16 | - | D0↑ | 55 | 20 | 12 yes | PASS / FAIL |
| `pdi` | avr_pdi, DATA/CLK, STS at 1 MHz | 13,14 | Up | D1↓ | 110 | 20 | 12 yes | PASS / FAIL |
| `dcf77` | dcf77, single zero mark only | 13 | - | D0↑ | 105000 | 4000000 | 2.4e+06 yes | PASS / FAIL |
| `flexray` | flexray_tx, TxD/TxEN at 2.5 Mbit/s | 13,14 | - | D0↓ | 110 | 16 | 9.6 yes | PASS / FAIL |
| `gpib` | gpib_source, DIO1–8 only, 5A then release (no DAV handshake) | 13,14,15,16,17,18,19,20 | Up | D1↓ | 1500 | 24000 | 14400 yes | PASS / FAIL |
| `maple` | maple_tx, A/B at 400 ns per phase | 13,14 | Up | D0↓ | 100 | 32 | 19.2 yes | PASS / FAIL |
| `sda2506` | sda2506, D/PHI/CE, read request only | 13,14,15 | Up | D0↓ | 600 | 100 | 60 yes | PASS / FAIL |
| `t55xx` | t55xx + t55xx_carrier, envelope/field | 13,14 | - | D1↑ | 9000 | 160 | 96 yes | PASS / FAIL |
| `fast` | t55xx_fast, envelope | 13 | - | D0↓ | 9000 | 3200 | 1920 yes | PASS / FAIL |
| `z80` | z80_cpu + z80_release, MREQ/IORQ/RD/WR only, divider 20 | 33,34,35,36 | - | D0↓ | 25 | 40 | 24 yes | PASS / FAIL |
| `caliper` | caliper, DATA/CLK | 13,14 | - | D0↑ | 2000 | 222 | 133.2 yes | PASS / FAIL |
| `cec` | cec_tx, broadcast header only | 13 | Up | D0↓ | 45000 | 24000 | 14400 yes | PASS / FAIL |
| `cjtag` | cjtag, TCKC/TMSC, short connect only, divider 20 | 13,14 | Up | D0↑ | 100 | 100 | 60 yes | PASS / FAIL |
| `dsi` | dsi_tx, level 90 | 13 | - | D0↑ | 27000 | 33333 | 19999.8 yes | PASS / FAIL |
| `em4305` | em4305_reader, field during read command | 13 | - | D0↑ | 9500 | 160 | 96 yes | PASS / FAIL |
| `rc6` | rc6_tx + rc6_carrier, envelope/carrier | 13,14 | - | D0↑ | 30000 | 277 | 166.2 yes | PASS / FAIL |
| `sirc` | ir_sirc_tx, carrier/envelope | 13,14 | - | D0↑ | 25000 | 250 | 150 yes | PASS / FAIL |
| `microwire` | microwire, DI/SK/CS, 9-bit request only | 13,14,15 | - | D2↑ | 60 | 80 | 48 yes | PASS / FAIL |
| `miller` | miller_tx, 1 Mbit/s | 13 | - | D0↓ | 60 | 40 | 24 yes | PASS / FAIL |
| `morse` | morse_tx, accelerated start and SOS | 13 | - | D0↑ | 500 | 256 | 153.6 yes | PASS / FAIL |
| `pjdl` | pjdl_tx, one byte, no response | 13 | Down | D0↑ | 1500 | 1040 | 624 yes | PASS / FAIL |
| `qi` | qi_load, load modulation | 13 | - | D0↑ | 26000 | 10000 | 6000 yes | PASS / FAIL |
| `fsk` | qi_fsk, ACK carrier | 13 | - | D0↑ | 32000 | 120 | 72 yes | PASS / FAIL |
| `rc` | rc_encode, PT2262 DOUT | 13 | - | D0↑ | 45000 | 3200 | 1920 yes | PASS / FAIL |
| `vpw` | vpw_tx, active-high logic TX | 13 | - | D0↑ | 5000 | 2560 | 1536 yes | PASS / FAIL |
| `sdq` | sdq_host, one write byte | 13 | Up | D0↓ | 1200 | 240 | 144 yes | PASS / FAIL |
| `digit` | seven_segment, a–g/DP, zero | 13,14,15,16,17,18,19,20 | Digit | D0↑ | 100 | – | static | PASS / FAIL |
| `sle` | sle_ifd, CLK/RST only, reset with header 16 pulled high | –,14,15 | Up | D2↑ | 900 | 400 | 240 yes | PASS / FAIL |
| `step` | stepper_motor, STEP/DIR/MODE0–2 | 13,14,15,16,17 | - | D1↑ | 120 | 80 | 48 yes | PASS / FAIL |
| `swim` | swim_entry, entry pulses only (no target or reset line) | 13 | Up | D0↓ | 6500 | 640 | 384 yes | PASS / FAIL |
| `linkreset` | swim_reset, link reset pulse only | 13 | Up | D0↓ | 60 | 640 | 384 yes | PASS / FAIL |
| `tlc` | tlc5620, DATA/CLK/LOAD/LDAC | 13,14,15,16 | - | D0↑ | 25 | 15 | 9 yes | PASS / FAIL |
| `pd` | pd_encode + pd_bmc_tx, CC logic only | 13 | Up | D0↓ | 700 | 66 | 39.6 yes | PASS / FAIL |
| `epson` | epson + carrier, first envelope/carrier | 33,34 | - | D0↑ | 60000 | 163 | 97.8 yes | PASS / FAIL |
| `humax` | humax_tx + humax_clock + humax_gate, first envelope/carrier | 33,34 | - | D0↑ | 40000 | 14 | 8.4 yes | PASS / FAIL |
| `xiaomi` | xiaomi_tx + xiaomi_carrier, first envelope/carrier | 33,34 | - | D0↑ | 30000 | 381 | 228.6 yes | PASS / FAIL |
| `xmp` | xmp_tx, first carrier/envelope | 33,34 | - | D0↑ | 59000 | 520 | 312 yes | PASS / FAIL |
| `fsi` | request + response, DATA/CLK, FSI master only, divider 10 | 13,14 | Up | D0↓ | 150 | 20 | 12 yes | PASS / FAIL |
| `iec` | controller + listener, DATA/CLK/ATN | 13,14,15 | IEC | D1↓ | 4700 | 800 | 480 yes | PASS / FAIL |
| `rffe` | rffe_master, SCLK/SDATA, divider 2 | 13,14 | Down | D1↑ | 60 | 20 | 12 yes | PASS / FAIL |
| `scale` | scale24, CLK/DATA (second/caliper) | 13,14 | - | D1↑ | 2000 | 222 | 133.2 yes | PASS / FAIL |
| `pxx1` | pxx1, model 55 pulse train (second4/pxx1) | 13 | - | D0↑ | 5000 | 320 | 192 yes | PASS / FAIL |
| `dual` | tlc5620 + uart_tx, DATA/CLK/LOAD/LDAC/TX | 13,14,15,16,17 | - | D0↑ | 200 | 15 | 9 yes | PASS / FAIL |

| 24 MHz chip | Shortest bit | Good | Damaged |
|---|---|---|---|
| UART self-test | 32 samples | PASS, 00 FF 55 AA 4D 69 6D 63 | FAIL, timing glitch |
| LS USB | 16 samples | PASS, 50 samples (3.125 bits) | FAIL, 114 samples (7.125 bits) |

## Coverage and speed exceptions

Inventory scope is the submitted PIO under
[verif/heldout](../../../../verif/heldout), runs through runs4b. Each ID
selects a deterministic short example in vectors.py. Different payloads,
clocks and roles can change the minimum width. No blind test or scoring
decision is reproduced. In particular the original PXX1 directory contains
no transmitter. The extra PXX1 row uses the second attempt's published
model 55 test vector (including its expected CRC). Scale is another
non-blind extra. Other second attempts are outside the blind inventory.

### Where the original speed is too fast

For a symmetric clock use 12 divided by MHz, for a full bit use 24 divided
by Mbit/s. Check any shorter control pulse too. Reduced rates in the table
are diagnostic only. The driver settings or explicit SM dividers change
in the new loader, leaving the submissions alone.

| Submitted case | Samples on a short pulse at the indicated rate | Decision |
|---|---|---|
| AUD trace, LPC, TDM and AVR PDI at 20 MHz | 0.6 per half clock (PDI at 10 MHz gives 1.2) | No. Use 1 MHz. TDM slave requires external SCLK and FSYNC. |
| AUD RAM monitor at 2.5 MHz | 4.8 per nominal half, shorter around turnaround | No. Use 250 kHz, probe request only. |
| MCS48 at divider 2 | 7 ticks of PSEN give 8.4 but four ticks driving BUS give 4.8 | Partial. Use divider 4 and observe strobes. Full address and data exceed eight probes and pad 11 is unavailable. |
| XY2-100, nominal 2 MHz | 6 per half | No. Use 1 MHz for both transmitter modes. |
| FlexRay 10 and 5 Mbit/s | 2.4 and 4.8 per bit | No. Use the 2.5 Mbit/s mode. |
| Maple at 150 ns per phase | 7.2 for two phases on one wire | No. Use 400 ns phases. |
| Z80 at divider 2 | 1.2 per half T state | Insufficient to resolve arbitrary half states. Use divider 20 for four strobes. /M1 conflicts with MISO. |
| AC97 bit_clock, frame_sync, duplex, command, status_reply and adc | 0.977 per half of 12.288 MHz | No synchronous transaction. Needs a faster analyser and a verified 24.576 MHz chip clock. |
| cJTAG at 4 MHz, Microwire at 5 MHz | 3 and 2.4 per half | No. Use divider 20. |
| LFAST lfast_tx, lfast_reply, lfast_refclk | 4.8 per 5 Mbit/s bit and 0.6 per 20 MHz half clock | No. The specified low speed already exceeds the limit. lfast_listen needs an incoming frame. |
| Miller at 10 Mbit/s | 2.4 per bit | No. Use the driver's 1 Mbit/s setting. |
| SWIM swim and swim_answer | two ticks at 8 or 10 MHz give 6 or 4.8 | No for short data pulses. Exercise entry and reset separately. |
| FSI request and response at 10 MHz | 1.2 per half | No. Slow both machines tenfold. No peripheral ACK expected. |
| MIPI RFFE at 2 MHz | 6 per half | No. Use divider 2 for 1 MHz. |

### Other roles

The following are conditional transmitters or helpers, not additional
free-running sources. Timing estimates apply to the named driving phase
only. Unknown handshakes cannot be given a guaranteed eight samples.

| Role | Sampling and reason for omission |
|---|---|
| aud_cmp, aud_dup, aud_ram_in, aud_ram_out, lpc_target, mcs48_mem | Compare/duplicate are internal. RAM and target replies need a peer and turnaround. No at the fast AUD/LPC clocks above, MCS48 memory needs the missing address line and more probes. |
| tdm_tx_slave, xy2_100_head_status | Slave clock dependent. Yes at 1 MHz (12 samples per half) but need external frame clocks or a simulated head. xy2_100_status and xy2_100_head_rx listen. |
| pdi_device, sda2506_mem_read/prog, z80_rom | Require a controller. PDI data at 1 MHz gives 24 per bit, SDA read slots at 2.5 µs give 60. Program handling is internal. Z80 reply timing depends on handoff and the separate address inputs. |
| gpib_acceptor, gpib_device, gpib_ppoll | Peer-controlled strobes, no fixed minimum proven. Need a handshake partner, bus drivers, more probes and separate input routes. The source test checks only DIO during a lines-only operation. |
| cec_start, cec_rx, cjtag_target, dsi_feedback | CEC follower ACK fits (100 µs tick gives 2,400 samples). cJTAG reply needs a clock and keeper. DSI feedback needs a request and reverse-channel fixture, with no minimum if withdrawn. |
| em4305_tag, microwire_target, pjdl_busy, pjdl_reply | Triggered by carrier/request or select. Yes for 125 kHz field halves (96), slowed SK halves (48) and PJDL microseconds (24 each). No target fixtures or scripted response windows in these rows. |
| sdq_command, sdq_address, sdq_select, sdq_reply, sdq_check, sdq_buffer, sle_card, sle_read, sle_update, sle_compare, sle_busy | Card and SDQ pages need a valid request and memory state. Yes at the nominal 1 µs SDQ tick (24) and 50 kHz card half-clock (240). The contact reader row covers reset only. |
| swim_listen, swim_route, FSI listen/acknowledge | Listen/route require an initiator. SWIM has the limit above. FSI at 2.5 MHz has only 4.8 samples per half. |
| rffe_slave, z80_sample, t55xx_gapdet, detect, measure and dedicated RX/readers | Input capture or internal signalling only. No extra external transmit waveform. |

## Repeat the rehearsal

From this directory on Linux with Python 3.10+, Verilator, a C++ compiler,
make and sigrok-cli (tested with Python 3.12, Verilator 5.049 development
build and sigrok-cli 0.7.2), use an empty temporary directory.

```sh
set -eu
out=$(mktemp -d)
export PYTHONPATH="$PWD/../../../../sw:$PWD/../../../../sw/board"
sh build.sh "$out/obj"
python3 rehearse.py "$out/obj/chip.so" "$out/sessions"
python3 boundaries.py "$out/sessions"
```

The two prerequisites run through mode-0 SPI on the Verilated TT top.
A false result stops the script. The PC uses the model to collect driver
writes, preloads short queues, then releases machines together with a
divider restart. For PD, SM0 encodes the store before transmission.
The Pico helper sends the same writes through pico_fpga. The bench uses
12 chip clocks per half SCK, so only the 24 MHz image has exactly 1 MHz
simulated SPI. The final enable isolates waveform timing from loader pauses.
The board wrapper, PLL, analogue levels, timing closure and Windows USB
stack are outside this test. Verify them separately.

The trace comes from Verilog outputs with ideal digital pull and jumper
resolution. The analyser samples held levels with a seeded random starting
phase (seed 193, 24,000 phase steps per sample). At equal clock rates the
phase cannot change a stable ideal level between edges. No noise, drift or
metastability is injected. Short simulation buffers include the trigger,
the specified window and tail guards. They omit the long operator waits.

The checker adapts the single-device and packing checks from
`origin/board/capture-check` at `4b665530a7b7e0157929e90c5805e39cb5ba377c`.
It validates metadata and reads the saved session with
`sigrok-cli -i FILE.sr -O binary`. PASS exits 0 and FAIL exits 1.
For a blind vector, edges.json freezes the full-rate RTL observation as
mask, idle, then per-channel [repeat count, tick interval] pairs. The
first interval starts at the earliest observed edge across all channels.
Each interval must match within 1.5 samples plus 0.1% for clock error.
Later repetitions are outside the comparison. This checks reproduction
of the waveform and relative timing, not protocol correctness against
an independent specification. The dual test also decodes UART at 500 kbaud.

The USB check identifies low-speed SYNC and NRZI PIDs on D+/D−. It times
a host SETUP followed by DATA0 and the device ACK from the SE0-to-J edge
ending DATA0 to the first K of ACK. It checks the 2 to 6.5 bit interval
(32–104 samples inclusive, one sample ≈41.7 ns). At the boundary, report
quantisation uncertainty and confirm with faster equipment. This check
does not cover every USB transaction, CRC, enumeration or signal quality.
Simulation drives one descriptor request from peers_usb into usb_demo's
configured device. The Pico poll loop and attach sequence are excluded.

For every case the harness saves two valid .sr sessions and invokes the
same checker twice. It flips three samples near the first edge, or extends
USB idle by 64 samples. A missing verdict or unexpected exit fails the
rehearsal. The additional boundary tests accept 32/104, reject 31/105
and missing ACK, remove each concurrent source, delay UART relative to
the DAC, and truncate the self-test. Keep generated files out of Git.
