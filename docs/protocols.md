# Protocols: what runs on the chip, and how far each was tested

One page with every protocol, the program that speaks it, and the evidence.
Nothing here has run on silicon or on a real board yet; "tested" means in
simulation, at the levels named below.

*New here? [start-here.md](start-here.md) explains what a program for this
chip is.*

> **In short.** 21 protocol families have a test that checks the protocol
> itself: nine of them with programs written for this project, the rest with
> programs written by Raspberry Pi and others for the Pico, running here
> unchanged. Five more families run as other people's programs and are
> compared, instruction by instruction, with an emulator of the real Pico.

## How to read the evidence columns

| Column | What it means |
| --- | --- |
| **Model** | The program runs on the software model of the chip, and a checker that knows the *protocol* (not the program) looks at the pins: a decoder, or a model of the device at the other end |
| **Emulator** | The same program, on random settings, is compared instruction by instruction with rp2040js, an emulator of the real RP2040 written by other people |
| **Chip** | A whole-chip test through the pins and the SPI port, on the Verilog and on the gate-level circuit (`test/test.py`) |
| **Board** | The script a Pico will run next to the FPGA board, unchanged, against the FPGA wrapper in simulation (`flow/fpga/de10_standard/sim`) |

The Verilog is also compared with the model on every clock under random
programs ([verification.md](verification.md), "Lockstep"), so a "Model"
entry says more about the chip than its name suggests.

## Written for this project

Programs are in `sw/examples/`; "size" is in instructions (a machine holds
32).

| Protocol | Role | Program (size) | What the chip does by itself | Model | Chip | Board |
| --- | --- | --- | --- | --- | --- | --- |
| UART | send | `uart_tx` (4) | start bit, eight bits, stop bit | yes | yes | yes |
| UART | receive | `uart_rx` (9) | finds the start bit, samples mid-bit, checks the stop bit | yes | yes | yes |
| SPI, mode 0 | controller | `spi_mode0` (2) | clock and data both ways | yes | | |
| SPI, mode 0 | target | `spi_target` (22) | answers on MISO while taking MOSI; lets MISO go when not selected; the watchdog notices a transfer that was cut short, so the next one starts on a byte | yes: against a modelled controller at many clock rates, and against the chip's own controller through the loopback | | |
| I2C | target | `i2c_watch` (8), `i2c_target` (28), `i2c_answer` (13), on three machines | START and STOP seen at any moment; its address acknowledged in the ninth clock; bytes taken and acknowledged; bytes sent; a repeated START | yes: the controller is Raspberry Pi's own `i2c` program on the fourth machine, and a decoder checks the wires | | |
| JTAG | controller | `jtag` (2) | TCK, TMS, TDI out and TDO in; a driver walks the TAP | yes, against a TAP model | yes | |
| PS/2 | receive | `ps2_rx` (8) | a frame on the keyboard's clock; the watchdog drops a half frame | yes | | |
| DMX512 (stage lighting) | send | `dmx_tx` (8) | break, mark, 513 slots | yes | yes | |
| DMX512 | receive | `dmx_rx` (21) | finds the break, checks the start code, passes the levels on | yes | yes | |
| DMX512 to WS2812 bridge | both | `dmx_rx` + `leds` (4) | lighting data in, LED-strip signal out, no host taking part | yes | yes | |
| USB, low speed | device | `usb_device.pio`: four programs (17, 26, 32, 16) | answers every packet inside USB's time limit: tokens, data with CRC16, handshakes, bit stuffing, NRZI | yes: a modelled computer enumerates it, also on a line as bad as the standard allows | yes: one request | yes: enumeration |
| 10 Mbit Ethernet | receive, and answer `ping` | `ethernet_rx` (17) + `relay` (2), beside `ethernet_tx` | the Manchester receiver (a fixed block) finds the bits; the program takes them while the CRC unit checks CRC-32; frames up to 100 bytes queue in the linked FIFOs. Needs the chip at 40 MHz ([eth-rx-notes.md](eth-rx-notes.md)) | yes: frames on a line with jitter and distortion; ARP and ping answered | yes: a frame both ways | yes: a modelled computer pings and gets replies |
| 10 Mbit Ethernet | send | `ethernet_tx` (25) + `relay` (2) | a frame with preamble and CRC-32, Manchester coded, and link pulses in the quiet | yes | yes | yes: a UDP packet decoded from the pins |
| CAN, 11-bit identifiers | node | `can_tx` (21), `can_arb` (10), `can_rx` (30) | stuff bits both ways, CRC-15 checked as the frame arrives, the ACK in the next bit, arbitration | yes: 54 tests against a second node written from the specification | yes | |
| A checksum on any stream | both | `crc_send`, `crc_check` (13 each) | appends or checks a CRC of any width up to 32 | yes: ten published CRCs | yes | |
| Words from one machine to the next | | `bridge.pio` (5, 7) | a three-byte packer feeding a UART through a FIFO link | yes | yes | |
| Not a protocol: a logic analyser | records | `logic_analyser` (1 to 3) + `relay` (2) | records 1 to 32 of its own pins from a trigger on, a sample a clock, 1,216 samples of one pin; no hardware was added for it ([logic-analyser.md](logic-analyser.md)) | yes: every sample checked against a pattern; a UART and an I2C transfer recorded and decoded from the recording | | |

## Raspberry Pi's own examples, unchanged

All 34 programs of the official `pico-examples` collection, exactly as the
official assembler emits them, configured as each example's own C code
configures the Pico. They were written for another chip by other people;
that they run here is the evidence for "existing programs run unchanged".
Every one has both Model and Emulator evidence
(`sw/tests/test_official_examples*.py`, `test_i2c.py`).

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
compared with the emulator.

| Protocol | From | Programs (size) | Model | Emulator |
| --- | --- | --- | --- | --- |
| Serial Wire Debug (SWD) | the Raspberry Pi Debug Probe | `probe` (11), `probe` with output enable (15), `autobaud` (8) | yes: `probe`, driven as the probe's firmware drives it, against a model of a debug target: line reset, ID code, registers written and read back | yes |
| USB, full speed | Pico-PIO-USB | `usb_tx_dpdm` (5) and three variants, `usb_nrzi_decoder` (10), `usb_edge_detector` (17) and their debug variants | yes: a packet sent by the transmitter and taken in by the receivers | yes |
| I2S audio | pico-extras | `audio_i2s` (8), `audio_i2s_swapped` (8) | | yes |
| S/PDIF audio | pico-extras | `audio_spdif` (4) | | yes |
| PWM audio | pico-extras | `pwm_one_bit_dither` (10), `pwm_two_bit_dither` (12) | | yes |
| SD card, bus mode | pico-extras | `sd_clk` (2), `sd_cmd_or_dat` (19) | | yes |
| VGA video timing and scanlines | pico-extras | `video_htiming` (6), `video_htiming_states` (4), two `video_24mhz_composable` (16 each) | | yes |

## Controller and target, and more than one at a time

| Question | Answer |
| --- | --- |
| Both roles of a protocol? | UART both ways; SPI and I2C as controller and as target; USB as a device (and other people's full-speed transmitter and receiver); CAN as a full node; DMX512 both ways; Ethernet both ways; JTAG and SWD as controller only |
| Several protocols at once? | Four machines, each with its own 32-instruction memory, run independently. The whole-chip tests run a UART transmitter and receiver together, DMX512 in and LED data out, and three machines as one CAN node |
| One machine feeding the next without a host? | Yes, through FIFO links: the DMX512-to-LED bridge, and the frame queues of Ethernet |

## What is missing

- **Real hardware.** No program on this page has met a real device.
- **A JTAG or SWD target.** It would be a program; it is not written.
- **The logic analyser** holds 38 words and keeps nothing from before the
  trigger.
- **The I2C target** takes four bytes between two visits of the host (its
  FIFO); a fifth is acknowledged and lost. It does not stretch the clock.
- **USB**: one low-speed device with one endpoint. No host.
- **CAN**: no error frames, no 29-bit identifiers.
- A decoder that nobody here wrote (sigrok) has not yet been run over the
  waveforms; the decoders above were written for this project, the devices
  at the other end from the specifications.
