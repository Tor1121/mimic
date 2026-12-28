# What runs together?

**One chip can take Ethernet packets in and send USB keystrokes out at
48 MHz.** The [network keyboard test](../flow/fpga/de10_standard/net_keyboard/sim/test_bench_session.py)
uses all four machines. The simulated computer sends packets while it
keeps asking for keys. It gets the expected text, including repeated
letters, even when a copy of a packet or an acknowledgement goes missing.
[Dropping both copies](../flow/fpga/de10_standard/net_keyboard/sim/test_bench_session.py#L275-L278)
of a keypress loses that letter.
The [simulation](../flow/fpga/de10_standard/net_keyboard/README.md#what-was-tried)
and [Verilog replay](../verif/replay/net-keyboard-2026-12-27.tsv)
agreed for all 8,946,396 clocks in four keyboard tests. **Nobody has tried the pair on real wires
yet.** On the [FPGA board](../flow/fpga/de10_standard/README.md#december-21-2026),
the USB keyboard and Ethernet each ran alone.

**Two Modbus devices can answer at once. A CAN node can check a frame
while Modbus sends. HDLC can send and receive while SPI transfers a byte.**
Here is what the peers at the other ends of the wires saw. Each row links
to the test on a single modelled chip at 48 MHz. A machine runs one small
program at a time. In the rows marked optional, the test ran once with
SPI and once without it.

| Overlapping transfers | Machines | What the test checked |
| --- | ---: | --- |
| [Ethernet out + UART in, with optional SPI](../sw/tests/test_together.py#L267-L325) | 2 or 3 | A 1,514-byte frame plus its four-byte check left the lower half of the store. All 300 serial bytes arrived in the upper half. SPI sent `69` and read `FF`. |
| [Two answering Modbus RTU devices](../sw/tests/test_together.py#L170-L210) | 4 | Two requests started together on separate lines. The replies carried `1234` and `BEEF` with correct checksums. Their first edges came 1,213 and 1,253 clocks after the requests ended, about 25.3 and 26.1 µs. |
| [CAN node + Modbus RTU sender](../sw/tests/test_together.py#L140-L166) | 4 | CAN received ID `321` at 1 Mbit/s and acknowledged it in the peer's time slot. Modbus sent a read request and its CRC-16. |
| [HDLC in + HDLC out, with optional SPI](../sw/tests/test_together.py#L232-L262) | 2 or 3 | Different messages crossed on two clocked links. Both passed their frame checks, including data that needs extra bits on the wire. SPI sent `69` and read `FF`. |
| [UART + SPI + DMX512 + PS/2](../sw/tests/test_together.py#L40-L89) | 4 | UART sent `A5` from the store, SPI sent `69` and read `FF`, the first lighting slot carried `56` and the keyboard sent `1C` with odd parity. |
| [UART + SPI, UART + DMX512, SPI + DMX512](../sw/tests/test_together.py#L40-L89) | 2 | Each pair overlapped with the same values as above. For lighting the test counts the data slot, after the break and start code. |
| [CAN node + UART](../sw/tests/test_together.py#L92-L107) | 4 | The peer heard ID `123` with bytes `00 FF` and acknowledged it while the UART sent `A5`. |

IDs, data and register values in the table are hexadecimal.
The [replay record](../verif/replay/together-2026-12-27.tsv) covers all
24 cases in [test_together.py](../sw/tests/test_together.py), including
the deliberately broken runs and the page tests below. Driven pins,
output enables and host reads agreed with the Verilog over **521,030 clocks**.
These trials use a direct register bus. They do not measure host SPI
bandwidth, electrical margins or full protocol compliance.

## Why some combinations work and others fail

**The two CRC units can work independently.** A CRC is a checksum
calculated one bit at a time. After reset all four machines use the first
unit. While both units are idle, [route machines](../sw/tests/test_dual_crc.py)
to the second with `Host.crc_route(mask)`. Bit 3 selects machine 3.
The units [share two sets of settings](registers.md#two-crc-units), A and B.
Changing the route alone does not change the polynomial or the pin a
program reads for the result.

- [CAN and Modbus](../sw/tests/test_together.py#L127-L166) keep CAN's
  CRC-15 in A and put Modbus CRC-16 in B. The test changes the sender's
  two control instructions to select B. Both stock drivers initialise
  both sets. Routing both jobs to the first unit loses the CAN acknowledgement.
- [The two Modbus devices](../sw/tests/test_together.py#L170-L210) use
  the same settings. Machines 0 and 1 use the first unit, 2 and 3 the
  second. The second receiver checks pin 28 instead of 24. The host
  services the second device while waiting for the first reply to finish.
  With the route cleared, the peer no longer gets both valid replies.
- [HDLC](../sw/tests/test_together.py#L232-L262) uses its second CRC unit
  to send. Its receive program removes extra bits itself. Putting both
  directions on the first unit breaks the frame check.

**All machines share the line coder settings.** [CAN + HDLC send
failed](../sw/tests/test_together.py#L329-L361) even with separate CRC
units. CAN inserts the opposite bit after five equal levels. HDLC inserts
a zero after five ones. With CAN's setting, the peer saw a one inserted
after five zeros and could decode no HDLC frame. Removing the extra bits
by CAN's rule recovered the exact HDLC message and checksum. CAN still
answered until the test moved its receiver to the wrong CRC unit.

The [network keyboard](../flow/fpga/de10_standard/net_keyboard/sim/test_bench_session.py)
uses [special programs](../flow/fpga/de10_standard/net_keyboard/resident.pio).
They leave the coder in Ethernet's Manchester mode and form USB symbols
in software on machine 1. Machine 0 checks Ethernet first and then makes
the USB checksum. This is a fixed packet format. The ordinary
[USB device](../sw/tests/test_usb_device.py) and
[Ethernet ping driver](../sw/tests/test_ping_store.py) each take four
machines on their own.

**The 4 KB store has two halves.** Each has 1,024 words of 16 bits at
addresses 0 through 1,023. The [bank tests](../sw/tests/test_store_banks.py)
show how `STORE_BANK` chooses the half for the host, transmit stream,
receive stream and pages separately. A busy engine keeps its selection.

- The [Ethernet and UART trial](../sw/tests/test_together.py#L267-L325)
  uses 763 words at 0–762 in bank 0 and 300 at 400–699 in bank 1.
  Together they need 1,063 words, more than either half can hold.
  Sending both streams to bank 0 lets UART overwrite Ethernet data before
  it leaves. The outgoing CRC still matches the changed bytes. Comparing
  the payload catches the error. At 48 MHz the sender uses a fractional
  clock divider of 2 + 102/256, about 10.007 Mbit/s. The peer samples
  at that rate. This checks the bits without establishing cable timing.
- Only [one stream runs each way](../sw/tests/test_fits.py). A table
  lookup uses the receive channel. A [narrow stream](../sw/tests/test_store.py#L163-L169)
  can move at most 1,023 words because equal start and end addresses
  mean zero. [Wide transmit](../sw/tests/test_wide_tx.py) can move 512
  pairs. Addresses wrap inside the chosen half.
- A [page](../sw/tests/test_store_banks.py#L65-L81) holds 32 instructions.
  There is room for 64 pages, with one shared choice of 32 visible at
  a time. [The keyboard test](../flow/fpga/de10_standard/net_keyboard/sim/test_bench_session.py#L281-L287)
  fills the lower half with pages and checks that all 1,024 words in
  the upper half survive.

## Which combinations fit?

Run [the counter](../sw/tools/fits.py) from the repository root. These
[examples](../sw/tests/test_fits.py) give **FITS**, **DOES NOT FIT** and
**UNKNOWN**, in order.

```sh
python3 sw/tools/fits.py ethernet-send uart-rx spi
python3 sw/tools/fits.py can hdlc-tx
python3 sw/tools/fits.py dali-lamp uart-duplex
```

**FITS** covers the tested combination at its measured clock, bank and
pin assignments. **DOES NOT FIT** names a conflict in those programs or
settings. **UNKNOWN** means the evidence is missing. A DALI lamp and
two-way UART use four machines on paper, but nobody has measured the
overlap here. For each passing combination the counter prints
[the test it used](../sw/tests/test_fits.py#L110-L123).
The [conflict tests](../sw/tests/test_fits.py#L55-L90) also explain why
SPI cannot join the CAN and Modbus pair or the two answering devices.
Each would need a fifth machine. A third live CRC also exceeds the limit.

Use `--list` for names, `--mhz` for the clock and `--board` for host pin
reservations. For [the trials](../sw/tests/test_fits.py#L15-L40), use
`can modbus-tx`, `modbus-device modbus-device` or `hdlc-tx hdlc-rx spi`.
The [keyboard profile](../sw/tests/test_fits.py#L137-L148) is
`net-keyboard`. A suffix such as
`:1` selects a store half. Try `ethernet-send uart-rx:0` to see the
overlap. A pad list such as `dmx@12` moves the output. The
[four-way test](../sw/tests/test_together.py#L40-L89) uses output 11,
which the [board](../sw/tests/test_fits.py#L93-L107) needs for host SPI.
A free pin still needs a timing test after the move.

## Can pages save a machine?

[Low-speed USB used three machines](../sw/tests/test_together.py#L419-L502).
Two read tokens and data. The third loads another page to reply. The two
pages and 22 words of queued data take 86 store words. The chip checked
incoming data and the host supplied the outgoing checksum. The replies
met the [2 to 6.5 bit timing window](../sw/tests/test_usb_device.py)
at 48 MHz. **All three were late at 24 MHz.**

| Clocks per bit | ACK after SETUP data | DATA1 on IN | NAK on next IN |
| --- | ---: | ---: | ---: |
| 32 at 48 MHz | 5.3125 | 4.8125 | 4.8125 |
| 16 at 24 MHz | 8.375 | 7.875 | 7.875 |

The table measures bit times from the end of the host packet to the
first reply edge. Both runs returned the expected bits. This preloaded
exchange at address zero omits enumeration, STALL, retry and closely
spaced follow-up packets.

[Standard CAN used two machines](../sw/tests/test_together.py#L540)
at 1 Mbit/s and 48 MHz. One receives and checks the CRC. The other loads
a send page and watches for a competing sender. Two pages and eight
frame words take 72 store words. ID `400` beat `700` and yielded to
`100`. The losing sender retried after the winner was acknowledged.
The chip's retry needed host service. The test covers three clocks of
bus delay and no error frames.

## Repeat the tests

From the repository root, build the [Verilog replay](../verif/replay/README.md)
and run the cases. The [network keyboard has its own replay](../flow/fpga/de10_standard/net_keyboard/README.md#what-was-tried).

```sh
make -C verif/replay
cd sw
PYTHONPATH=../verif/replay:. python3 -m pytest -q -p recorder tests/test_together.py
python3 -m pytest -q tests/test_fits.py tests/test_docs.py
```

## Device counts

Each machine has space for 32 instructions. The [counter tests](../sw/tests/test_fits.py)
check the [assembled programs](../sw/tools/fits.py) and their reservations.
Each row lists alternatives. Store counts are 16-bit words. A checksum
calculated on the host costs no hardware CRC unit.

| Role and test | Machines | Store words | Hardware CRC units |
| --- | ---: | ---: | ---: |
| [UART](../sw/tests/test_together.py), [MIDI, PS/2, Wiegand](../sw/tests/test_small_drivers.py), [DMX512](../sw/tests/test_dmx.py), [RC5](../sw/tests/test_rc5.py), [S.BUS](../sw/tests/test_sbus.py), [servo PPM sum, SENT](../sw/tests/test_chosen_pulses.py), [Manchester and differential Manchester](../sw/tests/test_official_examples.py) | 1 per direction | 0 | 0 |
| [SPI controller](../sw/tests/test_together.py) or [target](../sw/tests/test_spi_target.py), [I2C controller](../sw/tests/test_lift_limits.py), [1-Wire master](../sw/tests/test_official_examples_more.py), [JTAG controller](../sw/tests/test_own_protocols.py), [SWD probe](../sw/tests/test_third_party.py), [MDIO controller](../sw/tests/test_mdio.py) | 1 each | 0 | 0 |
| [I2C listener / target](../sw/tests/test_i2c_target.py) or [clone](../sw/tests/test_i2c_clone.py) | 2 / 3 | 0 | 0 |
| [Buffered I2C listener](../sw/tests/test_limit_extensions.py) | 2 | 1 per START or byte reserved | 0 |
| [Buffered SPI / I2C target](../sw/tests/test_limit_extensions.py) | 1 / 3 | Incoming bytes reserved + reply bytes | 0 |
| [1-Wire READ ROM](../sw/tests/test_onewire_device.py) or [fast recovery](../sw/tests/test_rom_discovery.py) / [search](../sw/tests/test_onewire_search.py) | 2 / 3 | 0 | 0 |
| [JTAG target with registers](../sw/tests/test_jtag_target.py) | 3 | 0 | 0 |
| [LIN master / answering node](../sw/tests/test_lin.py), [DALI one direction / lamp or controller](../sw/tests/test_dali_rx.py) | 1 / 2 | 0 | 0 |
| [HDLC](../sw/tests/test_hdlc.py) or [Modbus RTU](../sw/tests/test_modbus.py), one direction | 1 | 0 | 1 |
| [Answering Modbus device](../sw/tests/test_modbus.py) | 2 | 0 | 1 |
| [11-bit CAN receive / send with arbitration / node](../sw/tests/test_can.py) | 1 / 2 / 3 | 0 | 1 / 0 / 1 |
| CAN with [mixed IDs](../sw/tests/test_can_mixed.py), [extended IDs](../sw/tests/test_can_extended.py), [full DLC](../sw/tests/test_board_limits.py) or [error signalling](../sw/tests/test_can_errors.py) | 4 each | 0 | 1 |
| USB device at [low](../sw/tests/test_usb_device.py) or [full speed](../sw/tests/test_usb_full_speed.py), including [full-speed retry](../sw/tests/test_usb_retry.py) | 4 | 0 | 1 |
| Full-speed USB with [interrupt IN](../sw/tests/test_usb_reports.py) or [keyboard](../sw/tests/test_usb_keyboard.py) | 4 | 71 (0–63 and 1017–1023) | 1 |
| Ethernet with [linked queues](../sw/tests/test_ethernet_rx.py) / [single-frame store](../sw/tests/test_ethernet_store_rx.py) or [ping](../sw/tests/test_ping_store.py) / [burst](../sw/tests/test_board_limits.py) | 4 | 0 / 761 / 1,023 | 1 |
| [Ethernet full-size send alone at 20 MHz](../sw/tests/test_store.py#L209-L247) | 1 | 763 | 1 |
| [Network keyboard after setup](../flow/fpga/de10_standard/net_keyboard/sim/test_bench_session.py) | 4 | 1,024 | 1 |
| [DMX512 to WS2812 bridge](../sw/tests/test_dmx.py), [NEC infrared send, HUB75 row + data](../sw/tests/test_official_examples_more.py) (HUB75 programs tested separately) | 2 each | 0 | 0 |
| Store-backed [JTAG](../sw/tests/test_jtag_store.py) / [cJTAG](../sw/tests/test_cjtag_edges.py) / [SWD target](../sw/tests/test_swd_target.py) | 1 / 2 / 4 | 256 / 258 / 128 | 0 / 0 / 1 |
| [SDA 2506](../sw/tests/test_sda2506.py) / [Z80 memory](../sw/tests/test_z80_ram.py) / [BCD display](../sw/tests/test_board_limits.py#L196) | 1 each | 192 / 32 per Z80 bank / 32 | 0 |
| [DCF77](../sw/tests/test_dcf77_clock.py) / [PDI memory](../sw/tests/test_pdi_ram.py) | 2 each | 704 / 1,024 | 1 |
| [VGA from the store](../flow/fpga/de10_standard/vga/test_vga.py) | 3 | 960 | 0 |
| Logic analyser with [queues](../sw/tests/test_logic_analyser.py) / [store](../sw/tests/test_store_analyser.py) | 1–4 / 1 | 0 / 1,024 | 0 |

<details>
<summary>Other wire programs and device profiles</summary>

| Role and test | Machines | Store words | Hardware CRC units |
| --- | ---: | ---: | ---: |
| [DHT11](../sw/tests/test_dht11.py), [AM2302](../sw/tests/test_am2302.py), [EM4100](../sw/tests/test_em4100.py), [HX711](../sw/tests/test_hx711.py), [ST7920](../sw/tests/test_st7920.py), [caliper](../sw/tests/test_board_limits.py#L216), [Maple send](../sw/tests/test_lift_limits.py) | 1 each | 0 | 0 |
| [WS2812, ST7789, quadrature, PWM](../sw/tests/test_official_examples.py), [APA102, NEC receive](../sw/tests/test_official_examples_more.py), [I2S, S/PDIF](../sw/tests/test_sigrok.py) | 1 each | 0 | 0 |
| [ISO 7816 T=0](../sw/tests/test_t0.py), [ADB, N64 Joybus](../sw/tests/test_chosen_buses.py), [HD44780](../sw/tests/test_hd44780.py) | 1 per side | 0 | 0 |
| [DShot, NMRA DCC, TLC5940, PDM microphone, parallel load shift chain, I3C SDR, BiSS C](../sw/tests/test_wire_trials.py) | 1 each | 0 | 0 |
| [EasyScale, EasySet, HDQ, ultrasonic trigger and echo, CC25xx debug, asynchronous parallel FIFO, multiplexed parallel ADC, IEEE 1284 compatibility, HDB3, 64 kbit/s codirectional, TI-8x link, Genesis pad, GamePad Cobra, Gravis GrIP, InterAct digital](../sw/tests/test_wire_links.py) | 1 each | 0 | 0 |
| [Full-speed USB packet test, sender / receiver alone](../sw/tests/test_third_party.py) | 1 / 2 | 0 | 0 |
| SPI or I2C controller commands for [PCA9571, MAX7219, WS2801](../sw/tests/test_device_protocols.py), [ADF4351, AD5626, LTC2607](../sw/tests/test_peripheral_trials.py) | 1 each | 0 | 0 |
| [I2C memory](../sw/tests/test_i2c_memory.py), [M24C02, DS1307, PCF8563, TCA6408A, MCP23017, EDID](../sw/tests/test_register_targets.py) | 4 each | 256 | 0 |
| [LM75A](../sw/tests/test_device_protocols.py) / [MXC6225XU or XFP](../sw/tests/test_reserve_devices.py) / [Nunchuk / ATSHA204A](../sw/tests/test_peripheral_trials.py) | 3 each | 0 / 2 / 6 / 4 | 0 |
| [MRF24J40, ADXL345, CC1101, nRF24L01+, nRF905, ENC28J60, ST25R3916](../sw/tests/test_register_targets.py) | 1 each | 64 | 0 |
| [W25Q80DV, AVR ISP](../sw/tests/test_register_targets.py), [DS28EA00, DS2408, DS2433](../sw/tests/test_peripheral_trials.py) | 1 each | 256 | 0 |
| [ADE7758, ADNS-5020, X2444 / RFM12](../sw/tests/test_peripheral_trials.py) | 1 each | 32 / 32 + queued bytes | 0 |
| [NES pad / STM32 JTAG-DP or EJTAG](../sw/tests/test_peripheral_trials.py) / [CFP](../sw/tests/test_reserve_devices.py) | 1 each | 1 / 2 / 2 | 0 |
| [PAN1321 / Amulet ASCII](../sw/tests/test_reserve_devices.py) | 2 each | 1 / 4 per slot | 0 |

Counts cover the operations in the [device trials](protocols.md#device-roles-and-replies).
The [wire trials](../sw/tests/test_wire_trials.py) and
[later links](../sw/tests/test_wire_links.py) start on machine 0.
[Two such drivers](../sw/tests/test_fits.py) need remapping before they can share the chip.

</details>
