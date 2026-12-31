# Protocols: what runs on the chip, and how far each was tested

**The chip speaks 212 protocols and devices in simulation. [The whole list](everything.md) has each one with its proof.**
All 40 [protocols invented to test the chip](invented.md) and all 31 real devices of
[the last blind round](held-out-5.md) are among them. This page is about the 103 that we chose.

We have pin checks for **64 wire families**. Sigrok reads **24** of them.
On those buses, sigrok also reads **39** [device protocols](#device-trials-on-december-18).
We count each family or device once across roles. We chose these devices
and the [latest wire trials](#wire-trials-on-december-19) here, unlike the held-out rounds.

Nothing here has run on silicon. "Tested" means in simulation, at the
levels named below, with one addition: on December 8 the FPGA version of
the chip ran UART, SPI (controller and target), DMX512 (both ways), DALI
(controller and lamp) and the logic analyser on a real board, each against
the chip's own other end through its loopback; and the USB device against
a real computer, a Windows laptop, which found it and through it read the
board's switches and set its lights. On December 11 UART and I2C met the
Pico's own UART and I2C controller, and on December 13 Ethernet met the
laptop's network adapter over a real cable. The host composed the `ping`
replies and the chip transmitted them. On December 21 it was a full-speed USB
keyboard on that laptop, and a trial version answered 300 of 300 pings at 48 MHz
([the board page](../flow/fpga/de10_standard/README.md), "On the board").

*New here? [start-here.md](start-here.md) explains what a program for this
chip is.*

**Set the board clock for the protocol.** The original examples use **40 MHz for 10 Mbit Ethernet reception** and **48 MHz for
full-speed USB**. The receiver can
also run at 48 MHz, see [MRX_CLOCK](registers.md#line-coder), so both fit one
clock. The two together have run in simulation. On the board each has run by itself at 48 MHz,
on earlier versions of the chip. An Ethernet bit takes 100 ns. At 40 MHz the receiver
samples both edges of four clocks, giving eight samples per bit. The
full-speed USB program uses four clocks per bit at 12 Mbit/s.
The [USB tests](../sw/tests/test_usb_full_speed.py) check digital
signals, and an [FPGA version](../flow/fpga/de10_standard/README.md#december-21-2026)
worked as a keyboard on a laptop. Neither establishes whether the pads
meet USB electrical limits.

## How to read the evidence columns

| Column | What it means |
| --- | --- |
| **Model** | The program runs on the software model of the chip, and a checker that knows the *protocol* (not the program) looks at the pins: a decoder, or a model of the device at the other end |
| **Emulator** | The same program, on random settings, is compared instruction by instruction with rp2040js, an emulator of the real RP2040 written by other people |
| **Chip** | A whole-chip test through the pins and the SPI port, on the Verilog and on the gate-level circuit (`test/test.py`) |
| **Board** | The script a Pico runs next to the FPGA board, unchanged, against the FPGA wrapper in simulation (`flow/fpga/de10_standard/sim`). "Real board" in this column means the script has also run on the DE10-Standard itself |

The Verilog is also compared with the model on every clock under random
programs ([verification.md](verification.md), "Lockstep"), so a "Model"
entry says more about the chip than its name suggests.

## Wire trials on December 19

We selected 15 of the 25 wire candidates in the [second pool](../flow/reports/protocol-candidates-2026-12-19.md).
All 15 passed, leaving **10 untried wire candidates**. This batch adds
no device protocols. Each [program](../sw/mimic/drivers/wire_links.py)
runs on one machine. Each [checker](../sw/tests/test_wire_links.py)
reads the pads using the rules from the linked specification or reference
driver. For inputs it also checks what the host received. Each checker
rejected a separate damaged copy of its capture. The [Verilog replay](../verif/replay/wires-2026-12-19.tsv)
matched the model for **11,928 clocks** across the 15 original runs.

| Wire family | Chip role and pin evidence | Deliberate damage | Outside decoder |
| --- | --- | --- | --- |
| EasyScale | TPS61165 already in digital mode, send address 72 hex and brightness 21 with no ACK request | Change the low to high ratio of an address bit | No |
| EasySet | TLC5973, measure bit time from two edges, send command 3AA hex and grayscale 29, 1050, 4093, then latch gap | Remove a command pulse | No |
| HDQ | Break, recovery and open-drain write of 65 hex to bq27000 register 02, LSB first | Shorten a zero into a legal one | No |
| Ultrasonic trigger and echo | Trigger an HC-SR04 peer and measure a 580 µs echo for 10 cm | Shorten trigger below 10 µs | No |
| CC25xx debug | Issue GET_CHIP_ID in debug mode, release DD and read a ready peer's synthetic A524 hex | Clear a command bit | No |
| Asynchronous parallel FIFO | Load 9, 4, D hex into an SN74ALS232B, waiting for space twice | Change second nibble | No |
| Multiplexed parallel ADC | Latch ADC0808 channel 5, start conversion, wait for EOC and read 9B hex with OE asserted | Change channel during address latch | No |
| IEEE 1284 compatibility | Send M and line feed with BUSY and fault delays, 1 µs setup, strobe and hold | Shorten first strobe | No |
| HDB3 | Encode 8610 hex at 2048 kbit/s with both 000V and B00V substitutions | Reverse first violation polarity | No |
| 64 kbit/s codirectional | Encode 5D A2 hex in four units per bit with a polarity violation at each octet end | Remove first octet marker | No |
| TI-8x link | Send 59 hex LSB first, wait for the other conductor to go low and release on every bit | Remove first ring request | No |
| Genesis pad | Answer a three-button poll with Right, A and C pressed on two select banks | Release A | No |
| GamePad Cobra | Toggle one of two wires per bit, 36 transitions for Up, Right, Start and A | Toggle the wrong wire at sync | No |
| Gravis GrIP | GamePad Pro, 24 falling edges with framing, Up, Right, Start and A | Clear a framing bit | No |
| InterAct digital | HammerHead/FX, three lanes on 32 rising edges after trigger, ID 6202 hex, four axes and buttons | Flip an ID bit | No |

HDQ uses a break followed directly by a register command. The held-out
SDQ trial used reset, presence and ROM selection. The two G.703 codes
use different symbol and framing rules. We check finite streams on
positive and negative logic outputs before a line driver. The three
gameport examples share a connector but use different signalling on its
pins. The Linux and MAME sources define just the transfers above.
These simulations do not test physical gameports, real sensors, line
voltages, jitter tolerance or repeated operation.

To repeat from the repository root with Verilator and pytest installed,
run the following commands. The recorder appends to its log, so use a
fresh file.

```bash
(
set -e
make -C verif/replay
cd sw
log=$(mktemp)
PYTHONPATH=../verif/replay:. REPLAY_LOG="$log" python3 -m pytest -q -p recorder tests/test_wire_links.py
diff -u ../verif/replay/wires-2026-12-19.tsv "$log"
)
```

## Device trials on December 18

We screened the last 24 names in the [plan](../flow/reports/protocol-reserves-2026-12-18.md).
Five extend the [December 17 tables](#further-device-trials). In all five
the chip answers an outside controller. The last column shows what the
pinned device decoder read before and after we damaged the reply.

| Protocol | Bus | Chip side | Pinned decoder | Operation and changed reading |
| --- | --- | --- | --- | --- |
| MXC6225XU | I2C | Device | `mxc6225xu` | Select register 00, read X = 37 and Y = 54. Y changes to 55 |
| XFP | I2C | Device | `xfp` | Write 02 at 01, read from 00. XFP identifier then signal conditioner control 02, changed to 03 |
| PAN1321 | UART | Device | `pan1321` | Accept AT+JAAC=1. The module's OK becomes an unknown OJ reply |
| Amulet ASCII | UART | Device | `amulet_ascii` | Write string Z43 to 9F, acknowledge and fetch 9F. The display returns Z43, changed to Z42 |
| CFP | MDIO | Device | `cfp` | Clause 45, port 0, device 1. Write 2032 to A010 and read it back. The ID at 8000 changes from CFP to CXP (TBD) |

The [I2C](../sw/tests/reserve_i2c_pins.py), [serial and MDIO](../sw/tests/reserve_serial_pins.py)
and [SPI](../sw/tests/reserve_spi_pins.py) checks reconstruct transactions
from the pins. They check which side drives the reply and reject a damaged
capture even when the bus framing survives. The [decoder tests](../sw/tests/test_reserve_devices.py)
also require the changed device field. For Amulet the decoder sees just
the display wire. For CFP it judges the ID while the pin checker compares
the control write and read. Clause 45 stays in the MDIO family.

The [I2C](../sw/mimic/drivers/reserve_i2c.py), [serial](../sw/mimic/drivers/reserve_serial.py)
and [SPI](../sw/mimic/drivers/reserve_spi.py) drivers use the store for
registers, strings and synthetic samples. Reads follow writes to the same
locations where the interface permits. The host separately checks
the stored words. PAN1321 and DAC7571 return only
acknowledgements for these commands. DAC8562 has no serial reply,
so the chip sends the command.

## Device candidates left out of the counts

**19 candidates remain unqualified**. The first three rows show why a
decoder name alone is insufficient. The other sixteen have no device
decoder in the [pinned inventory](../verif/heldout/decoders-71f4514.tsv).
A dash in this table means no such decoder. Register addresses and data
below are hexadecimal unless units are shown.

| Candidate | Bus | Chip side | Decoder tried | Pin trial and limitation |
| --- | --- | --- | --- | --- |
| MLX90614 | I2C | Device | `mlx90614` | SMBus read 07 returns D2 3A with PEC 30. Decoder waits for writes and returns nothing |
| AD7908 | SPI | Device | `ad79x0` | Select channel 3, receive C3 next frame. AD7910/20 decoder includes channel bits and reports 5.643956 V with a 1.5 V reference |
| LTC2420 | SPI | Device | `ltc242x` | No accessible LTC2420 sheet. Only a related LTC2422 channel-zero diagnostic ran. The decoder covers LTC2421/22 |
| ADS1115 | I2C | Device | – | Write and read low threshold E800 at 02 |
| PCA9685 | I2C | Device | – | Write and read LED0 off count low byte B4 at 08 |
| MFRC522 | SPI | Device | – | Write and read WaterLevel 27 at 0B |
| DAC8562 | SPI | Controller | – | Write and update B with A37E, LDAC low |
| INA219 | I2C | Device | – | Write and read calibration 1002 at 05 |
| TMP117 | I2C | Device | – | Write and read high limit 41.5 °C at 02 |
| ADS7846 | SPI | Device | – | Return synthetic 12-bit X sample A53 after D0 |
| PCA9548A | I2C | Device | – | Latch switch mask 42 at STOP and read it back |
| LIS3DH | SPI | Device | – | Write and read CTRL_REG1 value 57 at 20 |
| LPS22HB | I2C | Device | – | Write and read threshold bytes 6C 01 at 0C and 0D |
| TMP107 | UART | Device | – | Single shared line, address 1. Write and read limit 25.5 °C at 02 |
| HDC1080 | I2C | Device | – | Write and read configuration 0500 at 02 |
| DAC7571 | I2C | Device | – | Accept code A35, damage the final ACK |
| LP5012 | I2C | Device | – | Write and read bank A color 96 at 04 |
| LSM6DSL | SPI | Device | – | Write and read CTRL1_XL value 48 at 10 |
| ADS1299 | SPI | Device | – | Continuous output disabled. Write and read CH1SET value 50 at 05 |

The [replay](../verif/replay/reserves-2026-12-18.tsv) matched for
**256,710 clocks** including diagnostics and repeated captures for
sigrok. That leaves **0 unscreened device candidates**. LTC2420 still
lacks a part-specific trial. Two [wire candidates](#wire-trials-on-december-17)
remain deferred. These trials assume a host polling the register bus in
time. They do not establish board timing, electrical compliance, sensor
accuracy, optical or radio operation, or retention after power loss.

## Wire trials on December 17

We chose these trials here, unlike the held-out rounds. We used the
[specifications in the review](../flow/reports/protocol-wire-review-2026-12-17.md)
and the December 15 standard. The [pin checks](../sw/tests/test_wire_trials.py)
read the pad levels and, for receivers, compare the received word too.
Each rejects a separate damaged capture. The [Verilog replay](../verif/replay/wires-2026-12-17.tsv)
matched for **33,500 clocks**. None was read by an outside decoder.

| Wire family | Chip role and pin evidence | Deliberate damage | Outside decoder |
| --- | --- | --- | --- |
| DShot | DShot300 transmitter, throttle 1046 with telemetry request, pulse widths and nibble checksum | Invert one checksum bit using a legal width | No |
| NMRA DCC | Logic output before the track bridge, preamble, address 55, forward step 6 of 28, XOR and end bit | Lengthen a preamble half-cycle | No |
| TLC5940 | Send 16 grayscale values, latch while blanked, count 4096 grayscale clocks | Drop last clock | No |
| PDM microphone | Drive 2 MHz clock, receive 32 bits from a running MP34DT06J model on the high phase | Shorten a high phase | No |
| Parallel load shift chain | Drive load, inhibit and clock for an SN74HC165, read 9D before successive shifts | Assert inhibit during shifting | No |
| I3C SDR | Pure bus controller, broadcast 7E write header, release for ACK, drive RSTDAA with odd parity, STOP | Clear parity bit | No |
| BiSS C | Encoder at 1 MHz, ACK, start, 18-bit position 29631 hex, status, inverted CRC6 and timeout | Invert a CRC bit | No |

Two wire candidates remain deferred. We could not reach the **MIPI D-PHY
specification** for MIPI DSI D-PHY. The chip also lacks its high-speed
differential interface. For PSRAM HyperBus, the S27KL0641 interface needs
eight bidirectional data lines plus RWDS. The chip has only eight
bidirectional pads. Neither contributes to the count.

## Further device trials

The [same review](../flow/reports/protocol-wire-review-2026-12-17.md)
lists the data sheets and independent implementations used to check the
fields. These rows extend the [earlier device table](#device-roles-and-replies).
Each adds one protocol on an existing bus. Device means the chip answers
an outside controller. The three controller rows have input-only command
interfaces with no decoded data reply.

| Protocol | Bus | Chip side | Pinned decoder | Operation checked at the pins |
| --- | --- | --- | --- | --- |
| DS28EA00 | 1-Wire | Device | `ds28ea00` | Write alarms 34 F6 and configuration 7F, read scratchpad with CRC8 EF |
| DS2408 | 1-Wire | Device | `ds2408` | Write conditional search mask and polarity at 008B, read 43 21 back as PIO registers |
| DS2433 | 1-Wire | Device | `ds243x` | Write eight scratchpad bytes at 0118, read address, ending offset 1F and all eight bytes |
| ADE7758 | SPI | Device | `ade77xx` | Write SAGLVL at 1E and read back 65 |
| ADNS-5020 | SPI | Device | `adns5020` | Write Mouse_Control at 0D and read 01 on the same SDIO line after turnaround |
| X2444 | SPI | Device | `x2444m` | Active-high select, WREN, RAM write and read at word 5, wire bytes 65 93 |
| RFM12 | SPI | Device | `rfm12` | Two FIFO reads return successive bytes 43 and 9E |
| NES pad | SPI | Device | `nes_gamepad` | Latch and eight active-low buttons, A, Start and Right pressed |
| Nunchuk | I2C | Device | `nunchuk` | Poll an initialized device, read six bytes, stick 85/179, acceleration 541/401/458, Z pressed |
| ATSHA204A | I2C | Device | `atsha204a` | Awake device, DevRev response 00 02 00 08 with CRC16 bytes 63 A8 |
| STM32 JTAG-DP | JTAG | Device | `jtag_stm32` | Boundary TAP in BYPASS, debug port IDCODE 3BA00477 |
| EJTAG | JTAG | Device | `jtag_ejtag` | Set PROBEN in CONTROL, read it back while clearing it, then verify cleared |
| ADF4351 | SPI | Controller | `adf435x` | Update register zero on an initialized synthesizer, INT 237 and FRAC 21 |
| AD5626 | SPI | Controller | `ad5626` | Shift 12-bit code B75 and pulse LDAC |
| LTC2607 | I2C | Controller | `ltc26x7` | Write and update DAC B with code 9999 |

The [tests](../sw/tests/test_peripheral_trials.py) change a bit driven by
the chip. The pin checker must reject it and the pinned upper decoder
must change its reading of that field. This distinguishes a readback
from the controller's original write. The [replay](../verif/replay/peripherals-2026-12-17.tsv)
matched for **619,354 clocks** across both runs per row.
The Nunchuk decoder treats every write as initialization and warns that
the one-byte poll is short. We check that diagnostic and the decoded
report. The EJTAG decoder reports a scan at the next register update,
so the third scan lets it judge the second reply.

The [1-Wire targets](../sw/mimic/drivers/onewire_memory.py) retain writes
in the store across reset and a second Match ROM. The [serial targets](../sw/mimic/drivers/peripheral_frames.py)
use it for registers, FIFO contents and synthetic reports. The
[scan targets](../sw/mimic/drivers/scan_registers.py) use it for the
ID and control bit. The host services the model's register bus between
bytes, during command pauses or on each TCK. Replay checks this schedule.
We have no measurement of whether a physical host could keep up.

Only the listed digital operations were exercised. We did not test
nonvolatile programming, sensor conversion, analog or radio behavior,
processor access, physical line drivers or board timing.
On December 17 the tables covered **34** device protocols and left
**24 untried device candidates** for the [next review](#device-trials-on-december-18).

## Device roles and replies

### Through the second batch

Wire protocols span **42 protocol families**. Each has a pin check.
Of these, 29 use programs written for this project and 13 use existing
Pico programs. Three more families have only been compared with a Pico
emulator, so they are outside the 42. A family counts once even when
we test both ends of the wire.

The first two batches cover **19 distinct device protocols**
over I2C and SPI. We chose them here, unlike the held-out rounds.

The first batch covered **15 device protocols**. In the [follow-up](../flow/reports/protocol-targets-2026-12-17.md)
the chip answers an outside controller in 15 trials. These cover 11 existing
protocols and 4 new ones. The new rows are PCF8563, EDID, AVR ISP and
MRF24J40.
Count each row below once. **Both** means we have evidence for controller
and device. For LM75A the chip runs both ends at once. See the
[first batch](#device-protocols-on-existing-buses) for controller details.

| Protocol | Bus | Chip side | Pinned decoder | Reply or controller-only operation |
| --- | --- | --- | --- | --- |
| M24C02 | I2C | Both | `eeprom24xx` | Sequential random read at AD, bytes 65 00 C3 through the end of the page |
| DS1307 | I2C | Both | `ds1307` | From 00, Thursday 17 December 2026 at 21:58:37 |
| PCF8563 | I2C | Device | `rtc8564` | From 02, 17.12.26 at 21:58:37 |
| TCA6408A | I2C | Both | `tca6408a` | Output latch 59 |
| MCP23017 | I2C | Both | `mcp230xx` | OLATA 35, OLATB A6 |
| EDID | I2C | Device | `edid` | Base block 1.4, product 1234, 1600 × 1200 at 162 MHz, valid checksum |
| LM75A | I2C | Both | `lm75` | 23.5 °C in the first batch |
| PCA9571 | I2C | Controller | `pca9571` | Set outputs to A6 |
| W25Q80DV | SPI | Both | `spiflash` | Read 63 00 C5 at 0000AD after write enable and page program |
| AVR ISP | SPI | Device | `avr_isp` | Program memory word 12 on page zero, low 6D then high A3 |
| MRF24J40 | SPI | Device | `mrf24j40` | Short registers PANIDL 6B and PANIDH 92 |
| ADXL345 | SPI | Both | `adxl345` | DATA_FORMAT, full resolution and ±16 g |
| CC1101 | SPI | Both | `cc1101` | PKTLEN 2B |
| nRF24L01+ | SPI | Both | `nrf24l01` | RF_CH 47, or 2471 MHz |
| nRF905 | SPI | Both | `nrf905` | TX_PW 17 bytes decimal |
| ENC28J60 | SPI | Both | `enc28j60` | EWRPTL 7B after selecting bank zero |
| ST25R3916 | SPI | Both | `st25r39xx_spi` | MSKRXTIM 65 |
| MAX7219 | SPI | Controller | `max72xx` | Display three digits |
| WS2801 | SPI | Controller | `rgb_led_spi` | Send two RGB words |

Register and memory bytes and addresses are hexadecimal. The new
[device drivers](../sw/mimic/drivers/register_targets.py) use the store.
For 14 writable targets, an [outside controller](../sw/tests/target_pins.py)
writes data, then asks for the same location in a separate operation.
EDID supplies a read-only example. The controller writes the offset
and reads all 128 bytes. The PCF8563 uses a different register map
from the DS1307, with the day before the weekday, a voltage flag and
a century bit. The RTC-8564 decoder reads those compatible fields.

* At 8 MHz the [I2C memory program](../sw/mimic/drivers/i2c_memory.py)
  handles a nominal 100 kHz controller without host service. The controller
  waits 5 ms after the EEPROM page write and uses repeated START for reads.
* One SPI machine shifts the bits. The host reads its FIFO, interprets
  commands and accesses the store through the model's timed 1 MHz SPI
  port. The outside controller gives it 300 µs between bytes, with 6 µs
  half-cycles within each byte. The flash test allows 4 ms after programming.
  A separate check programs two locations around a third. A write to
  the middle location without a fresh write enable leaves it erased.
  AVR ISP holds RESET low across six instructions, with a 20 ms initial
  wait and 4.5 ms after the page write.

The [tests](../sw/tests/test_register_targets.py) check bus timing, pad
ownership, addresses and the returned fields. Flipping one bit of the
reply keeps the request and framing intact. The field check rejects it
and the pinned decoder loses the expected reading even if the earlier
write printed the same value. The [replay log](../verif/replay/targets-2026-12-17.tsv)
records 2,590,474 clocks across both runs of each trial.

On the ENC28J60 the decoder warns about the unknown bank on the first
write to ECON1, which exists in every bank. It then identifies EWRPTL
on both the write and the read. Status bytes use fixed ready or idle
values. The radio FIFOs do not run.

These are digital transactions in simulation. The tests cover selected
registers and page zero for the two SPI memories. They do not establish
nonvolatile retention, busy behaviour, clock progression, RF or sensing,
protection against writes outside the windows, shared-bus turnaround
limits or real host service latency. The SPI port model accounts for
transfer time. Replay compares the core, store, host accesses and pads.

## Device protocols on existing buses

We chose these protocols here for the [December 17 plan](../flow/reports/protocol-candidates-2026-12-17.md),
unlike the [held-out rounds](held-out-3.md). All 15 selected candidates passed.
Each row counts one device command set on an existing bus. It adds no
wire protocol. We retain the original wire catalogue's family boundaries,
including its earlier entries for serial formats such as MIDI and S.BUS.
We count neither those entries nor the held-out results again here.

The [host operations](../sw/mimic/drivers/devices.py) supply fields to
the unmodified Pico I2C controller or the [SPI writer](../sw/examples/spi_write.pio).
The chip clocks the bits and frames each transfer. For LM75A it also
drives the reply with the [I2C target](../sw/examples/i2c_target.pio).
The test clock is 8 MHz. SPI runs at 1 MHz within each byte.
The [bus checks](../sw/tests/device_pins.py) read the pad captures,
including I2C acknowledgements and SPI select boundaries. For each row
the [device test](../sw/tests/test_device_protocols.py) checks the fields
and requires the named decoder to read the chip's output. It flips one
payload bit on a copy of the capture, confirms the bus still carries
a valid transfer with just that bit changed, then requires the device
check to reject it. The replay compares pad levels, enables and host reads
with Verilog every clock. The [replay record](../verif/replay/devices-2026-12-17.tsv)
covers 96,676 clocks across the two runs per row. Register values and
payloads below are hexadecimal unless labelled otherwise.

| Device | Bus | Chip side and operation checked at the pins | Pinned decoder | Independent reading |
| --- | --- | --- | --- | --- |
| DS1307 | I2C | **Controller** · Clock running, 24-hour mode, BCD time and date from register 0 | `ds1307` | Thursday 17 December 2026 at 19:42:53 |
| LM75A | I2C | **Both** · Temperature register after reset, MSB first, nine signed bits and seven zeros | `lm75` | 23.5 °C from the chip as target |
| M24C02 | I2C | **Controller** · Page write ending at the last byte of a 16-byte page | `eeprom24xx` | 13 00 BA at addresses 9D to 9F in hex |
| PCA9571 | I2C | **Controller** · Direct output without a register pointer, pins 1, 2, 5 and 7 high | `pca9571` | Output A6 |
| TCA6408A | I2C | **Controller** · Load the output latch before enabling P0 through P5 | `tca6408a` | Output 25, configuration C0 |
| MCP23017 | I2C | **Controller** · Sequential writes to ports A and B with BANK clear | `mcp230xx` | OLATA/B 03 A5, IODIRA/B F0 00 |
| MAX7219 | SPI | **Controller** · Latch 16 bits at a time, Code B, scan three digits, leave shutdown | `max72xx` | Digits 7, 4, 2 in register order, intensity 9 |
| ADXL345 | SPI | **Controller** · Mode 3, full resolution and range before enabling measurement | `adxl345` | DATA_FORMAT ±16 g and POWER_CTL measurement mode |
| CC1101 | SPI | **Controller** · Burst from SYNC1 through the packet length register | `cc1101` | SYNC1 burst AB 35 30 |
| nRF24L01+ | SPI | **Controller** · 2476 MHz channel and five retries with a 1 ms delay | `nrf24l01` | RF_CH 4C and SETUP_RETR 35 |
| nRF905 | SPI | **Controller** · Set payload width, then load address and payload | `nrf905` | Width 3, address E7 91 52 24 and data 53 FE 10 |
| ENC28J60 | SPI | **Controller** · Clear bank bits, set the buffer write pointer, load three bytes | `enc28j60` | EWRPTL 7C, EWRPTH 12, buffer 00 A5 5A |
| ST25R3916 | SPI | **Controller** · Mode 1, load two bytes into an empty FIFO | `st25r39xx_spi` | FIFO write 93 20 |
| W25Q80DV | SPI | **Controller** · Separate write enable and page program with a 24-bit address | `spiflash` | WREN, then 00 51 FE at 0x0789AB |
| WS2801 | SPI | **Controller** · Two 24-bit RGB words between clock-low gaps over 500 µs | `rgb_led_spi` | Colours #123456 and #ab00ff |

These are **simulation results for the transactions shown**. I2C write
targets supply ACKs. SPI input stays low, including the ready level for
an active CC1101. For ENC28J60 the decoder warns that the initial bank
is unknown. The first command clears the bank bits in ECON1, common to
all banks. The decoder then names both pointer registers and reads the
buffer data. For WS2801 the project checks the latch gap and sigrok
checks the colours. No real peripherals, electrical limits, radio links,
flash completion, full device emulation or whole-chip SPI tests here.

### Repeat the device tests

Use the [software prerequisites](check-it-yourself.md) with `PIO_EXAMPLES`
set and Verilator installed. The packaged libsigrokdecode 0.5.3 lacks
the logic-output API needed by the PCA9571 and TCA6408A decoders.
[Build the pinned library and compatible CLI](../tools/setup_device_decoders.sh)
in a new directory. The replay job uses the same setup. On Ubuntu install
`autoconf automake libtool pkg-config libglib2.0-dev libsigrok-dev python3-dev`
alongside the compiler and Git. Run this from the repository root.
The subshell stops on a failed build and leaves you at the root.

```bash
(
set -e
autoreconf --version
make -C verif/replay
unset SIGROKDECODE_DIR
prefix="$(mktemp -d)/judge"
tools/setup_device_decoders.sh "$prefix"
cd sw
PATH="$prefix/bin:$PATH" LD_LIBRARY_PATH="$prefix/lib:${LD_LIBRARY_PATH:-}" \
  MIMIC_DECODERS="$prefix/libsigrokdecode/decoders" PYTHONPATH=../verif/replay:. \
  python3 -m pytest -q -rs -p recorder tests/test_device_protocols.py tests/test_register_targets.py \
  tests/test_peripheral_trials.py tests/test_wire_trials.py tests/test_reserve_devices.py
)
```

Require a successful exit, zero failures and zero skips. A replay clock count alone can accompany failed tests. Without `MIMIC_DECODERS` the independent checks skip.
The [first batch](../flow/reports/protocol-candidates-2026-12-17.md)
leaves 9 wire and 43 device candidates. The
[wire review](../flow/reports/protocol-targets-2026-12-17.md) explains
each deferral. None has a dedicated decoder at the pinned revision.
At the end of the second batch, **39 device candidates remain untried** and
**9 wire candidates are deferred**. The [next review](#wire-trials-on-december-17) uses the December 15 wire criteria.

## Seven families added on December 15

All seven meet the same standard as the earlier families. A checker reads
the signals from the pins and compares them with the protocol rules.
It also rejects a deliberately damaged transmission for each family.
The numbers beside the program names give their sizes in instructions.
These are model tests with Verilog replay. The last two columns are
empty because these tests do not run through the whole chip over SPI
or on a board.

| Protocol | Role | Program (size) | What the program and driver do | Model | Chip | Board |
| --- | --- | --- | --- | --- | --- | --- |
| S.BUS | send and receive | `sbus_tx` (5), `sbus_rx` (6) | sends or samples inverted serial characters for a 25-byte frame. The host sets the frame rate | [Checks](../sw/tests/test_sbus.py) parity, stop bits, 16 channels of 11 bits each, flags and a zero footer | | |
| Servo PPM sum | send and receive | `pulse_pair` (7), `fall_period` (9) | marks eight channel intervals on one wire and measures the time between falling edges | [Checks](../sw/tests/test_chosen_pulses.py) the eight intervals, 400 µs low pulses and the gap between frames | | |
| SENT | send and receive | `pulse_pair` (7), `fall_period` (9) | generates and measures pulses for a header, one data byte and a checksum | [Checks](../sw/tests/test_chosen_pulses.py) the calibration pulse, each four-bit value and the CRC by polynomial division | | |
| ISO 7816 T=0 | card and terminal | `t0` (16) | exchanges bytes on one wire for reset and a four-byte GET CHALLENGE reply. No speed negotiation or parity retries | [Checks](../sw/tests/test_t0.py) the reset response, command, data, status, parity and time between characters | | |
| ADB | controller and device | `adb_controller` (27), `adb_device` (28) | requests register 0 from address 2 and returns two bytes on the same wire | [Checks](../sw/tests/test_chosen_buses.py) the attention pulse, command, delay before the reply, data and release of the wire | | |
| N64 Joybus | console and controller | `joybus` (32) | polls the controller and sends a preloaded 32-bit reply | [Checks](../sw/tests/test_chosen_buses.py) pulse widths, bit order, command, reply and which end drives the wire | | |
| HD44780 | display controller and status reply | `lcd_host` (14), `lcd_status` (9) | starts a display, writes bytes four bits at a time and reads status. A second program can return status | [Checks](../sw/tests/test_hd44780.py) the startup sequence, data, delays, status and pin direction at each strobe | | |

The S.BUS and T=0 tests also use sigrok's UART decoder to read the
bytes. The project tests check the meaning of each frame. The count
of wire families read by a protocol decoder in sigrok stays at 24.

## The first 35 families through December 14

> **In short.** 35 protocol families have a test that checks the protocol
> itself: 22 of them with programs written for this project, the rest with
> programs written by Raspberry Pi and others for the Pico, running here
> unchanged. Three more families run as other people's programs and are
> compared, instruction by instruction, with an emulator of the real Pico.
> For 24 of the families the waveforms were also given to **sigrok**, the
> open-source logic analyser software, whose decoders nobody here wrote:
> it reads what was sent ([below](#read-by-a-decoder-nobody-here-wrote)).

[Family counts](../sw/tests/test_protocol_count.py) group directions and
related devices. [Batch totals](../sw/tests/test_protocol_totals.py) include
the later additions. A checked field in a row does not imply full error recovery.

## Written for this project

Programs are in `sw/examples/`; "size" is in instructions (a machine holds
32).

Follow the tests behind the Model column by group.

- [UART and SPI](../sw/tests/test_model_programs.py), [SPI target](../sw/tests/test_spi_target.py),
  [I2C target](../sw/tests/test_i2c_target.py) and [capture and replay](../sw/tests/test_i2c_clone.py).
- [PS/2 and JTAG](../sw/tests/test_own_protocols.py), [JTAG target](../sw/tests/test_jtag_target.py),
  [1-Wire device](../sw/tests/test_onewire_device.py), [DHT11](../sw/tests/test_dht11.py),
  [HX711](../sw/tests/test_hx711.py) and [ST7920](../sw/tests/test_st7920.py).
- [MIDI, Wiegand, PS/2, LIN, Modbus and DALI](../sw/tests/test_more_protocols.py),
  [HDLC](../sw/tests/test_hdlc.py), [lighting bridge](../sw/tests/test_dmx.py),
  [CRC](../sw/tests/test_crc.py), [queue links](../sw/tests/test_fifo_link.py)
  and [recorder](../sw/tests/test_logic_analyser.py).
- [USB](../sw/tests/test_usb_device.py), [Ethernet send](../sw/tests/test_ethernet.py)
  and [receive](../sw/tests/test_ethernet_rx.py), [CAN](../sw/tests/test_can.py),
  [mixed identifiers](../sw/tests/test_can_mixed.py) and [errors](../sw/tests/test_can_errors.py).

| Protocol | Role | Program (size) | What the program and driver do | Model | Chip | Board |
| --- | --- | --- | --- | --- | --- | --- |
| UART | send | `uart_tx` (4) | start bit, eight bits, stop bit | yes | yes | yes |
| UART | receive | `uart_rx` (9) | finds the start bit, samples mid-bit, checks the stop bit | yes | yes | yes |
| SPI, mode 0 | controller | `spi_mode0` (2) | clock and data both ways | yes | | |
| SPI, mode 0 | target | `spi_target` (19) | answers on MISO while taking MOSI. [Buffered mode](program-limits.md#buffering-a-transaction) exchanged 512 bytes each way at 16 clocks per bit without host service. The default queues four replies and sends FF when empty. The target lets MISO go when not selected; the watchdog notices a transfer that was cut short, so the next one starts on a byte | yes: against a modelled controller with pauses and against the chip's own controller through the loopback (a sixteenth). [Proved MISO timing](../flow/reports/spi-target-deadline.md) with arbitrary pauses needs 12 clocks per bit inside a byte and 14 across bytes | yes | |
| I2C | single controller at 40 or 48 MHz | `i2c_48` (19) or `i2c_std48` (21), with `i2c_48_states` (4) | [I2C40 and I2C48](program-limits.md) clock data and ACK at 400 or 100 kbit/s, drive only low from reset and need pull-ups. At 48 MHz Standard mode has 250 ns of high time to spare after a 1 µs rise. Fast mode at 40 MHz has no spare low time. A final write NACK returns −1. The last read still ends with a NACK. Host waits can extend low time | [Writes, reads, repeated START and timing](../sw/tests/test_lift_limits.py) with delayed rises | | |
| I2C | target | `i2c_watch` (8), `i2c_target` (28), `i2c_answer` (13), on three machines | START and STOP seen at any moment; its address acknowledged in the ninth clock; bytes taken and acknowledged; bytes sent; a repeated START | yes: the controller is Raspberry Pi's own `i2c` program on the fourth machine, and a decoder checks the wires | yes | |
| I2C | a listener, and then a stand-in for a device it heard | `i2c_listen` (10) with `i2c_watch`; then `i2c_answer_wait` (13) with `i2c_watch` and `i2c_target` | listening: every byte on the wires with its acknowledgement, whoever sent it, while driving nothing; the chip notes if the host fetched too slowly. Standing in: the device's address acknowledged, and for each byte read from it the clock held low until the host has given that byte, so no answer is late. Optional register mode starts from one-byte keys and applies writes to a volatile image | yes: a modelled controller and a modelled device; the chip's report equals a decoder's reading of the wires at 100 and 400 kHz; with the device removed the controller gets the same bytes and the wires carry the same START, bytes, acknowledgements and STOP | | |
| MIDI | send and receive | `uart_tx`, `uart_rx` at 31,250 baud | a MIDI stream is UART bytes | yes: note and controller messages sent, read by sigrok's MIDI decoder, and received | | |
| Modbus RTU (industrial controllers) | send | `modbus_tx` (15) | UART bytes with the frame's CRC-16 appended by the CRC unit; the host never computes it | yes: the CRC against the published example and a calculation; read by sigrok's Modbus decoder ("CRC correct") | | |
| Infrared remote control (RC5, Philips) | send and receive | `rc5_tx` (18), `rc5_rx` (16) | sending: carrier and code from one machine, 32 pulses of 36 kHz to a burst, every bit 256 ticks to the tick; receiving behind an IR receiver module: follows the change in the middle of every bit, the stall watchdog gives up on what is not a command | yes: every pulse of the carrier, the code against the definition, the toggle bit; a remote control from 18% fast to 25% slow, a flash of light, a command cut short, a command beginning at any moment of the watchdog's round, the chip's own sender; read by sigrok's RC5 decoder | | |
| HDLC on a clocked line (router serial ports, SDLC) | send and receive | `hdlc_tx` (22), `hdlc_rx` (22) | sending: the line coder stuffs a 0 after five ones and the CRC unit makes the 16-bit frame check, while the flags go round the coder; receiving: the program finds flags and takes stuffed bits out, and the CRC unit judges the frame. A late host stretches the clock and loses nothing | yes: every bit against the definition for frames full of ones and of flag bytes, thirty random frames, a damaged frame, frames that share a flag, flags filling the time, line clocks from a twentieth to a 600th of the chip's clock, the chip's own sender | | |
| Modbus RTU | receive, and answer as a device | `modbus_rx` (14), with `modbus_tx` | each bit goes through the CRC unit as it arrives, and the unit's verdict ends the frame; the stall watchdog finds the three and a half bytes of quiet that end a frame. The device reads holding registers (3), writes one (6) or several (16), and masks one (22). Arrange RS-485 direction separately | yes: frames of 1 to 40 bytes, a damaged byte anywhere, pauses inside a frame, the sender's clock 3% off, the chip's own transmitter; a device's answer read by sigrok ("CRC correct") | | |
| LIN (car body bus) | master | `lin_tx` (9) | the break of fourteen bit times that starts a frame, and the bytes | yes: break length and bytes; identifier, data and checksum read by sigrok's LIN decoder | | |
| LIN | listen, and answer a header as a node | `lin_rx` (14), with `uart_tx` | a break is found by its stop bit, the end of a frame by the stall watchdog; the node answers the identifiers it owns, on one wire with the master | yes: frames back to back, wrong checksum, wrong parity, the master's clock 3% off, the chip's own master; header from the master and answer from the node on one wire read by sigrok | | |
| DALI (building lighting) | sending a frame | `dali_tx` (14) | a frame in Manchester code at 1,200 bits a second. The word from the host says how long the frame is (a command of 16 bits, of 24 in DALI-2, a lamp's answer of 8) and how long the line rests before it, so the time before an answer is kept by the program, not by the host | yes: every half bit, to the clock, for each length; commands and an answer read by sigrok's DALI decoder | | |
| DALI | receiving; a lamp; a controller | `dali_rx` (17), with `dali_tx` | follows the change of level in the middle of every bit; the stall watchdog ends the frame when the next change does not come, so one program receives commands and answers and tells the host how many bits there were. The lamp obeys and answers queries on one wire with the controller; the controller asks and reads the answer. Optional host commissioning searches a 24-bit random address and verifies a short address in RAM | yes: frames of 8, 16 and 24 bits; the least rest the protocol allows; the sender's clock from 19% fast to 44% slow (DALI allows 10); a frame cut short; a line stuck low; something endless, which is one word; a frame beginning at any moment of the watchdog's round. The lamp's answer begins 6.5 to 7 ms after the command plus the host's delay (the rule: 5.5 to 10.5 ms); question and answer on one wire read by sigrok; a controller and a lamp on one chip | | |
| MDIO (IEEE 802.3 Clause 22) | station controller | `mdio` (25) | Clause 22 and [Clause 45](../sw/mimic/drivers/mdio.py) register accesses at 1 MHz. Clause 45 uses an address frame before each read or write. Optional open drain needs a pull-up. No PHY role or read increment | yes, clock and data timing against the LAN8720A limits, a modelled PHY with up to 300 ns output delay, and a missing PHY | | |
| AM2302 (DHT22) | temperature and humidity sensor | `am2302` (32) | waits for a controller's start pulse, then answers on the same wire with a queued reading and checksum | yes, a modelled controller, a short start, every pulse width, positive and negative temperatures and the datasheet example | | |
| EM4100 | tag, Manchester modulation control | `em4100` (18) | repeats a 64-bit frame without host refills, at 32 or 64 field periods per bit | yes, every half bit across two frames, row and column parity, 100 to 150 kHz nominal field rates. No RF front end | | |
| Wiegand (card readers) | reader and controller | `wiegand_tx` (9), `wiegand_rx` (11) | one low pulse per bit, including consecutive 32-bit messages. Raw lengths are 1–32 or 34 bits. Select 26 bits or a [34-bit card](../sw/mimic/drivers/wiegand.py) with 16-bit facility and card fields. The controller checks both parity bits. No length detection. [Open-drain mode](program-limits.md) releases both wires between pulses and needs pull-ups. The default drives high | yes: pulse widths, and reader to controller on one chip; cards read by sigrok's Wiegand decoder | | |
| JTAG | controller | `jtag` (2) | TCK, TMS, TDI out and TDO in; a driver walks the TAP | yes, against a TAP model | yes | |
| JTAG | target | `tap` (32), `tap_route` (31), `tap_registers` (32) | walks the TAP, selects IDCODE on reset, shifts a two-bit instruction register, a 32-bit user register and one-bit BYPASS, releases TDO outside Shift | yes, every state transition against an IEEE 1149.1 controller model and scans by `jtag` on machine 3 | | |
| PS/2 | receive (the computer's side) | `ps2_rx` (8) | a frame on the keyboard's clock; the watchdog drops a half frame | yes | | |
| PS/2 | send (the keyboard's side) | `ps2_tx` (5) | makes the clock and the eleven-bit frame on two open-drain lines | yes: keyboard on one machine, `ps2_rx` on another, two modelled wires | | |
| 1-Wire | device: a serial-number chip (DS2401, iButton) | `onewire_cmd` (18), `onewire_rom` (19), on two machines | finds a reset by its length, with the stall watchdog, and answers with the presence pulse; takes the command; for READ ROM pulls the wire low in each read slot of a 0 bit within 4 microseconds, where the limit is 15; a reset in the middle ends it. The host does nothing after set-up | yes: the master is Raspberry Pi's own `onewire` program on a third machine, on one modelled wire; every timing limit found with a scripted master and pinned to the clock; read by sigrok's 1-Wire decoders | | |
| DHT11 (humidity and temperature) | host | `dht11` (22) | pulls the line low to start a reading, releases it and samples 40 pulse widths. The watchdog ends an incomplete reply | yes, against a modelled sensor at the timing limits, including the published good and bad checksums and a reply cut short | | |
| HX711 (load cell converter) | host | `hx711` (12) | waits for data ready, clocks in 24 bits and selects the next channel and gain with the last pulses | yes, a modelled converter checks clock timing and all three pulse counts, with delayed data and signed extremes | | |
| ST7920 (four-bit parallel LCD) | write-only controller | `st7920` (12) | holds reset, strobes each byte high nibble first and waits for the display to finish each operation | yes, a display model checks setup, hold, enable and busy times, initialization, clear and addressed writes to display RAM | | |
| DMX512 (stage lighting) | send | `dmx_tx` (8) | break, mark, 513 slots | yes | yes | |
| DMX512 | receive | `dmx_rx` (21) | finds the break, checks the start code, passes the levels on | yes | yes | |
| DMX512 to WS2812 bridge | both | `dmx_rx` + `leds` (4) | lighting data in, LED-strip signal out, no host accesses after loading | yes | yes | |
| USB, low speed | device | `usb_device.pio` (91 instructions in the source, split 17, 26, 32, 16). The driver changes the token loop and loads 31 receiver instructions (96 loaded total) | The SPI host supplies data. The chip meets the response deadline in the tested exchanges with tokens, data with CRC16, handshakes, bit stuffing, NRZI | yes: a modelled computer enumerates it, also on a line as bad as the standard allows; asks what Windows asks about its driver; reads switches and sets lights through two requests of the device's own | yes: one request | yes: enumeration, then switches read and lights set. Real board: the same with a Windows laptop as the computer |
| USB, our device at full speed | device | the same `usb_device.pio` with other clock and coder settings, four clocks per bit at 48 MHz | As at low speed, at 12 Mbit/s: address, CRC, handshakes and bit stuffing on the chip, data from the host | [yes](../sw/tests/test_usb_full_speed.py): a modelled computer enumerates it with its clock up to 0.25% off either way, early edges, damaged packets and packets for another device | yes: one request | Real board, an earlier version of the chip: [a USB keyboard on a Windows laptop](../flow/fpga/de10_standard/README.md#december-21-2026) |
| 10 Mbit Ethernet | receive and transmit host-composed `ping` replies | `ethernet_store_rx` (21), `relay` (2) and `ethernet_tx_fcs` (17) for ping. FIFO alternative with `ethernet_rx` (17) and `ethernet_tx` | At 40 MHz the Manchester receiver finds the bits and the CRC unit checks them. `StoreEthernet` uses `STREAM_RX` to keep one frame of up to 1,518 bytes including FCS for later SPI readout. The [host](../sw/tests/test_ping_store.py) reads the request, rearms reception, composes the reply and supplies its FCS. The chip sends up to 100 bytes plus FCS. One frame can arrive during that reply. Further frames pass by until read and rearmed. With [BurstEthernet](program-limits.md#ten-more-limits-in-priority-order), `ethernet_burst_rx` keeps 15 minimum frames at the minimum gap without rearming, but cannot hold a full-size frame. The [linked FIFO version](eth-rx-notes.md) holds 100 bytes plus FCS | [Store tests](../sw/tests/test_ethernet_store_rx.py) with Verilog replay cover jitter up to ±12.5 ns, odd lengths, bad CRC, truncation, minimum gap, oversize, ARP and ping. Independent ±13 ns edge jitter can end reception early | FIFO both ways. [Store receive](../test/test_ethernet_store_chip.py) through SPI at 1,518 bytes on RTL only | Store ping passes both [overlap schedules](../flow/reports/ping-second-reply-2026-12-17.md) in the model and Verilog replay. The earlier FIFO version answered 299 of 300 pings on an FPGA over a real cable |
| 10 Mbit Ethernet | send | `ethernet_tx` (25) + `relay` (2) | At 20 MHz the host loads up to 144 bytes in the linked queues. The chip adds four FCS bytes (148 total), a preamble and link pulses between transmissions | yes | yes | yes: a UDP packet decoded from the pins. Real board: a laptop's network adapter took the link and the packets over a real cable |
| CAN, 11-bit identifiers | node | `can_tx` (21), `can_arb` (10), `can_rx` (30) or `can_length` (23) with `can_dlc_rx` (30) | stuff bits both ways, CRC-15, ACK and arbitration. The two-machine receiver retains the raw DLC for all 16 codes on 11-bit frames | yes: 72 tests against a second node written from the specification | yes | |
| Classical CAN, 11 and 29 bits together | node | `can_tx` (21), `can_arb` (10), `can_extended_rx` (32), `can_ack` (5) | reads IDE, checks CRC-15, acknowledges other senders, arbitrates through the extended identifier | yes, both ways, DLC 0 through 8, mixed traffic, arbitration at SRR, IDE and the last identifier bit, retry and a bad CRC | | |
| Classical CAN, error signalling | node | `can_checked_tx` (32), `can_extended_rx` (32), `can_runs` (31), `can_finish` (32), `can_recover` (9) replaces the run counter during bus-off | emits a flag on the sixth equal bit's successor, after a bad delimiter or EOF bit, or after the ACK field for a CRC fault. The driver counts errors | yes, injected faults on RXD, TXD checked separately, passive flags, missing ACK, arbitration loss and bus-off recovery | | |
| A checksum on any stream | both | `crc_send`, `crc_check` (13 each) | appends or checks a CRC of any width up to 32 | yes: ten published CRCs | yes | |
| Words from one machine to the next | | `bridge.pio` (5, 7) | a three-byte packer feeding a UART through a FIFO link | yes | yes | |
| Not a protocol: a logic analyser | records | `logic_analyser` (1 to 3) + `relay` (2) | records 1 to 32 of its own pins from a trigger on, a sample a clock, 1,216 samples of one pin; no hardware was added for it ([logic-analyser.md](logic-analyser.md)) | yes: every sample checked against a pattern; a UART and an I2C transfer recorded and decoded from the recording | | |

Every protocol above has a host driver in `sw/mimic/drivers/` (or, for the
smallest, a few lines in its test): the Python that sets a machine up and
moves data through its FIFOs. The same driver runs against the model, the
simulated chip and, over SPI, the real one. MIDI, Wiegand and PS/2 got
theirs on December 8 (`midi.py`, `wiegand.py`, `ps2.py`).

## Raspberry Pi's own examples, unchanged

All 34 programs of the official `pico-examples` collection, exactly as the
official assembler emits them, configured as each example's own C code
configures the Pico. They were written for another chip by other people;
that they run here is the evidence for "existing programs run unchanged".
All 34 have model and [emulator](../verif/oracle/differential.py) evidence.
See [the first set](../sw/tests/test_official_examples.py),
[eight more](../sw/tests/test_official_examples_more.py) and
[the two I2C programs](../sw/tests/test_i2c.py). The RGB555 check follows
the instructions. Its output differs from our reading of the header comment.

| Protocol | Programs (size) | How it is checked |
| --- | --- | --- |
| UART | `uart_tx` (4), `uart_rx` (9), `uart_rx_mini` (4) | transmitter into both receivers, on two machines |
| SPI, all four modes, with and without chip select | `spi_cpha0` (2), `spi_cpha1` (3), `spi_cpha0_cs` (9), `spi_cpha1_cs` (9) | bytes recovered from clock and data; chip select frames each byte |
| I2C | `i2c` (18), `set_scl_sda` (4) | the official controller, driven as its C driver drives it, against a model of a target: write, read back, missing target, bus scan, clock held low for ever |
| WS2812 LED strips | `ws2812` (4), `ws2812_parallel` (4) | colours decoded by pulse width |
| APA102 LED strips | `apa102_mini` (2), `apa102_rgb555` (15) | frames decoded from clock and data |
| 1-Wire | `onewire` (17) | against a model of a device on an open-drain line: reset, presence, bytes both ways |
| Infrared remote control (NEC) | `nec_carrier_burst` (5), `nec_carrier_control` (11), `nec_receive` (9) | the three together through a model of an IR receiver module: frames come back intact |
| Manchester | `manchester_tx` (6), `manchester_rx` (6) | transmitter into receiver |
| Differential Manchester | `differential_manchester_tx` (10), `differential_manchester_rx` (10) | transmitter into receiver |
| Quadrature encoders | `quadrature_encoder` (24), `quadrature_encoder_substep` (32) | the count follows a modelled encoder in both directions |
| HUB75 LED panels | `hub75_row` (3), `hub75_data_rgb888` (16) | row select, enable pulse widths, pixel data in three bit planes |
| ST7789 display | `st7789_lcd` (2) | bytes recovered from the pins |
| PWM | `pwm` (7) | duty cycle measured |
| Square waves, a pin clocked in, addition, hello, blink | `squarewave` (4), `squarewave_fast` (3), `squarewave_wrap` (3), `clocked_input` (3), `addition` (9), `hello` (3), `blink` (8) | what each one's own description says it does |

## Programs by other people

Fetched at pinned commits by `tools/fetch_third_party.sh`. The assembler's
output is identical to the official assembler's on all 22, and all are
compared with the [emulator](../verif/oracle/differential.py).
Use the [extra word comparison](check-it-yourself.md#pico-programs).
A blank Model cell means only instruction comparisons here. See
[the probe and USB exchanges](../sw/tests/test_third_party.py) and
[audio checks](../sw/tests/test_sigrok.py).

| Protocol | From | Programs (size) | Model | Emulator |
| --- | --- | --- | --- | --- |
| Serial Wire Debug (SWD) | the Raspberry Pi Debug Probe | `probe` (11), `probe` with output enable (15), `autobaud` (8) | yes: `probe`, driven as the probe's firmware drives it, against a model of a debug target: line reset, ID code, registers written and read back | yes |
| USB, full speed | Pico-PIO-USB | `usb_tx_dpdm` (5) and three variants, `usb_nrzi_decoder` (10), `usb_edge_detector` (17) and their debug variants | yes: a packet sent by the transmitter and taken in by the receivers | yes |
| I2S audio | pico-extras | `audio_i2s` (8), `audio_i2s_swapped` (8) | yes: `audio_i2s`, its samples read back by sigrok's I2S decoder | yes |
| S/PDIF audio | pico-extras | `audio_spdif` (4) | yes: frames built from the standard, read back by sigrok's S/PDIF decoder | yes |
| PWM audio | pico-extras | `pwm_one_bit_dither` (10), `pwm_two_bit_dither` (12) | | yes |
| SD card, bus mode | pico-extras | `sd_clk` (2), `sd_cmd_or_dat` (19) | | yes |
| VGA video timing and scanlines | pico-extras | `video_htiming` (6), `video_htiming_states` (4), two `video_24mhz_composable` (16 each) | | yes |

## Read by a decoder nobody here wrote

The decoders and device models in the tables above were written for this
project, from the specifications. If the specification was misread, it was
probably misread on both sides, and the test would pass all the same.
[sigrok](https://sigrok.org)'s protocol decoders were written by other
people, for captures from real hardware. [The first 15 families](../sw/tests/test_sigrok.py) use
scenarios from the other test files and send the waveforms to
`sigrok-cli` (version 0.7.2, decoders 0.5.3). It runs in the automatic
tests. [Another five families](../sw/tests/test_more_protocols.py)
are MIDI, Wiegand, LIN, Modbus and DALI. [MDIO](../sw/tests/test_mdio.py),
[AM2302](../sw/tests/test_am2302.py), [EM4100](../sw/tests/test_em4100.py)
and [RC5](../sw/tests/test_rc5.py) bring the total to 24. Additional
roles include [search](../sw/tests/test_onewire_search.py),
[extended CAN](../sw/tests/test_can_extended.py), [CAN errors](../sw/tests/test_can_errors.py),
[JTAG target](../sw/tests/test_jtag_target.py), [Modbus](../sw/tests/test_modbus.py),
[LIN](../sw/tests/test_lin.py) and [DALI](../sw/tests/test_dali_rx.py). The replay plugin compares
pad levels, enables and host reads with Verilog on every clock. These
runs are in the Model column. They do not exercise the whole-chip SPI
and gate-level paths required for the Chip column.

| Protocol | What was on the wires | sigrok decoder | What it read |
| --- | --- | --- | --- |
| UART | Raspberry Pi's transmitter | `uart` | the seven bytes sent |
| SPI controller, both clock phases, with and without chip select | Raspberry Pi's four programs | `spi` | the bytes sent, only while selected |
| SPI target | the chip answering a modelled controller | `spi` | the controller's bytes on MOSI and the chip's answers on MISO |
| I2C controller | Raspberry Pi's program writing to and reading from a modelled target, and reading a register after a repeated START; in the driver's standard mode every time of the standard's table is measured on the wires | `i2c` | START, address, every byte, every ACK and the final NACK, STOP |
| I2C target | the chip (three machines) answering Raspberry Pi's controller | `i2c` | the chip's acknowledgements and the byte it sent |
| I2C stand-in | a modelled device answering a modelled controller, and then the chip in that device's place | `i2c` | the same transfer both times: a write, a repeated START, four bytes read, the last one not acknowledged |
| WS2812 LED strip | Raspberry Pi's program | `rgb_led_ws281x` | the five colours |
| APA102 LED strip | Raspberry Pi's program | `spi`, 32-bit words | the three frames |
| 1-Wire | Raspberry Pi's program and a modelled device | `onewire_link`, `onewire_network` | reset, presence, "Skip ROM", the bytes both ways |
| Infrared remote control (NEC) | the three NEC programs through a modelled IR receiver | `ir_nec` | leader, address, command and their inverses, for two frames |
| PWM | Raspberry Pi's program | `pwm` | the duty cycle |
| JTAG | this project's controller walking a modelled TAP | `jtag` | the TAP's states and what went through the instruction and data registers, both directions |
| JTAG target | the controller and target programs together | `jtag` | both sides of IR and DR scans including IDCODE, user register readback and BYPASS |
| Serial Wire Debug | the Raspberry Pi Debug Probe's program and a modelled target | `swd` | line reset, IDCODE, register writes and reads by name, and "no reply" for the request sent with wrong parity on purpose |
| DMX512 | this project's transmitter, two frames | `dmx512`, `uart` | break, mark and start code; every slot (see the note) |
| CAN | the chip sending to another node; another node sending to the chip | `can` | identifier, length, data and CRC-15 of every frame with the chip's stuff bits removed; every frame acknowledged, in both directions. Also the full 29-bit identifier, data, CRC and ACK both ways. A separate damaged frame drew an EOF warning |
| USB, low speed | a modelled computer enumerating the device (twelve control transfers) | `usb_signalling`, `usb_packet` | every packet well formed with a good CRC; the device's descriptor in its DATA packets; its ACKs and STALLs; the change of address |
| I2S audio | `audio_i2s` from pico-extras | `i2s` | every sample, left and right in turn |
| S/PDIF audio | `audio_spdif` from pico-extras, with frames built from the standard | `spdif` | 22 of the 24 samples sent, in order (see the note) |
| The chip's own logic analyser | a UART recorded by the chip itself | `uart` | the three bytes |
| MIDI | the project's UART transmitter at 31,250 baud | `uart`, `midi` | note on, note off, control change and program change, with channel, note and value |
| Modbus RTU | `modbus_tx`, two requests | `uart`, `modbus` | server address, function and data; "CRC correct" for both |
| LIN | `lin_tx`, three frames | `uart`, `lin` | break, sync, identifier with its parity bits, data and checksum of each |
| DALI | `dali_tx`, four commands and an answer; and a lamp (`dali_rx` and `dali_tx`) answering two queries of a modelled controller | `dali` | address and data bytes of each command; the answers as "Reply" |
| MDIO | a register write and a read with a modelled PHY | `mdio` | both operations, PHY and register addresses and both 16-bit values |
| AM2302 (DHT22) | the chip answering a modelled controller | `am230x` | all five bytes, humidity, signed temperature and a good checksum |
| EM4100 | the chip driving the modulator control line at both Manchester rates | `em4100` | each 40-bit tag twice, with valid parity |
| Wiegand | `wiegand_tx`, two cards | `wiegand` | the 26 bits of each |
| Modbus RTU, the device's side | the answer of the Modbus device (`modbus_rx` and `modbus_tx`) to a register read | `uart`, `modbus` | server address 17; "CRC correct" |
| LIN, two senders on one wire | the header from a modelled master, the answer from the chip's LIN node | `uart`, `lin` | identifier, the node's data bytes, checksum |
| Infrared remote control (RC5) | `rc5_tx` through a modelled IR receiver, five commands | `ir_rc5` | start bits, toggle bit, address and command of each |
| 1-Wire, the device's side | the chip's 1-Wire device answering Raspberry Pi's master | `onewire_link`, `onewire_network` | reset, presence, "Read ROM", and the 64-bit code the chip was given. In a separate search capture, Search ROM and the selected code |

Notes, so that nothing here is read as more than it is:

- **The waveforms are still the model's.** sigrok replaces the project's
  decoder, not the project's model of the chip and not real wires.
- **Two decoders needed the recording to start in a particular place.**
  [The DMX512 decoder](../sw/tests/test_sigrok.py#L235-L253) takes any quiet stretch of 88 microseconds for a
  break, and loses its place on slots sent with no pause between them
  (which the standard allows and our transmitter does); it is used for the
  break, mark and start code, and the slots are read with the UART
  decoder. [The 22-of-24 audio check](../sw/tests/test_sigrok.py#L404-L445) accounts for how the decoder measures its first pulse from the first
  sample; the recording is cut so that this is a true pulse, which costs
  the first subframe.
- **sigrok found one thing we had not:** CAN identifiers whose seven
  highest bits are all 1 are not allowed on a real bus, and the tests use
  0x7FF. The chip sends and receives it correctly; the test frame is the
  odd one.
- **Ethernet has a stronger witness than a decoder:** the kernel of a
  Linux machine pings the modelled chip and receives its UDP datagrams
  (`verif/linux/tap_ping.py`; [eth-rx-notes.md](eth-rx-notes.md)).
- **No sigrok decoder exists** for 10 Mbit Ethernet, HUB75 panels or
  quadrature encoders. Its PS/2 decoder (0.5.3) prints a frame only at a
  twelfth clock edge, which it takes from the next frame, and then reads
  that frame one bit out of place; it is not used.

## Controller and target, and more than one at a time

| Question | Answer |
| --- | --- |
| Both roles of a protocol? | UART both ways; SPI and I2C as controller and as target; USB as a device (and other people's full-speed transmitter and receiver); CAN as a node with partial error handling; DMX512 both ways; Ethernet both ways; 1-Wire as master (Raspberry Pi's program) and as a device; Modbus RTU sending and as an answering device; LIN as master and as an answering node; DALI as controller and as lamp; JTAG as controller and target, SWD as controller and limited test target (ID and two writable words) |
| Several protocols at once? | Four machines, each with its own 32-instruction memory, run independently. The [overlap tests](running-together.md) include CAN with Modbus, two answering Modbus devices and HDLC in both directions. The [network keyboard](../flow/fpga/de10_standard/net_keyboard/sim/test_bench_session.py) handles Ethernet and USB together in simulation and Verilog replay. On the board those two ran separately |
| One machine feeding the next without a host? | Yes, through FIFO links: the DMX512-to-LED bridge, and the frame queues of Ethernet |

## What is missing

[Which limits can a program change?](program-limits.md) includes the
[Maple transmitter](../sw/examples/maple_tx.pio) from the follow-up to
the second held-out round. It sets both data latches high before enabling
the pads. It still actively drives high during packets.

- **Real hardware.** Four kinds of program on this page have met a real
  device on the FPGA board: USB a laptop, UART and I2C a Pico's own
  controllers, Ethernet a laptop's network adapter. The others have met
  only the chip's own other end, there or in simulation.
- **SWD** has a [test target](../sw/tests/test_swd_target.py) with an ID
  and two writable words. It cannot access a processor or its memory. The **JTAG target** implements a serial TAP
  subset, with no boundary-scan cells or TRST. TCK is pad 3. Allow at
  least 24 chip clocks per half cycle and keep TDI and TMS stable
  through TCK high. The target uses three machines, leaving one for
  the controller.
- **The logic analyser** keeps up to 38 words after the trigger in the
  queues. [PadAnalyser](logic-analyser.md#what-it-cannot-do) selects
  nonadjacent pads and accepts a masked trigger. Skipped pads still
  take space in the queue. The [store version](../sw/tests/test_store_analyser.py) keeps
  up to 1,024 samples of 16 bits each, including samples before the trigger.
- **The I2C target** queues four bytes by default. In the default mode a fifth
  byte is acknowledged and lost if the host has yet to read the queue.
  With `stretch=True` the target holds the clock low until there is room.
  [Buffered mode](program-limits.md#buffering-a-transaction) kept 24 writes
  and supplied 24 reads without host service at 400 kbit/s. An excess
  write can still be acknowledged before the host detects overflow.
- **The passive I2C listener** can keep 1,023 START or byte events with
  `buffer()`. Read after STOP. It records ACKs but no STOP markers.
  The [1 MHz test](../sw/tests/test_limit_extensions.py) left the host
  idle throughout. The active stand-in uses a separate program.
- **The I2C stand-in** replays learned prefixes by default. With
  [registers=True](../sw/mimic/drivers/i2c_clone.py) it uses one-byte
  keys to seed a writable 256-byte image. Unknown bytes start at FF.
  The pointer wraps. No automatic device behaviour. Both modes hold the
  clock for reads only. Service the host between writes (about twenty
  bit times) and before the four-byte queue overflows.
- **1-Wire** needs 2 µs of recovery after a command zero with the
  original two-machine program. The [discovery program](../sw/examples/onewire_discovery.pio)
  and `fast_recovery=True` take 1 µs, including before a 1 µs read
  strobe. A third machine with `search=True` enables SEARCH ROM and,
  with a host-set alarm, conditional search. Discovery has no overdrive
  or device-specific function commands. The [separate device programs](#device-trials-on-december-18)
  handle selected DS28EA00, DS2408 and DS2433 commands at standard speed.
- **USB devices only.** The [low-speed version](usb-notes.md#december-8-why-a-keyboard-does-not-fit)
  uses one control endpoint. A computer can read five switches and
  set five lights through it. At full speed, choose either retries
  after a missing acknowledgement or a separate interrupt IN endpoint
  for [keyboard reports](../sw/tests/test_usb_keyboard.py). The two
  options share hardware and cannot run together. The keyboard queues
  16 sampled changes behind an unread report. It misses pulses between
  calls to `poll`. No USB host.
- **Classical CAN** supports up to eight data bytes. The four-machine
  11-bit node with `full_dlc=True` reads and acknowledges all remote
  DLCs, preserves the code and maps data DLC 8–15 to eight bytes.
  The original and mixed-ID nodes expect remote DLC zero. No CAN FD. For error signalling use `ErrorNode`
  (48 clocks per bit in tests). It folds arbitration into TX to free
  a machine that checks stuff polarity. Three programs fill their 32
  instructions and the fourth has one spare. The flag is autonomous.
  Poll between frames to drop partial receptions and update counters.
  `ErrorNode.send(..., retries=n)` allows n retries after missing ACKs
  while error-active. The default is zero. Arbitration loss and other
  faults still require a new send. After a stuff error allow eight idle bits
  to resynchronize. The driver handles ordinary ISO 11898-1 counter changes,
  including the passive ACK exception, an extra eight for a dominant bit
  immediately after a receiver flag, passive at 128 and bus-off at TEC
  256. It resumes after 128 groups of eleven recessive bits. This is
  **partial fault confinement**. It does not count prolonged or overlapping
  flags in full, handle overload frames, enforce passive transmission
  suspension or distinguish a recessive-to-dominant mismatch after the
  arbitration field from arbitration loss. There is no check for the
  transmitter's last EOF bit. No claim of ISO conformance.
- The devices at the other end of each protocol are models written for
  this project from the specifications. sigrok checks the waveforms, not
  those models.
