# What runs together?

> **[E1 rehearsal](adopting-e1.md) · Do not merge.** PIO_COMPAT affects all four machines. Check timing and virtual inputs across the whole workload before turning any bit on. Earlier build and board results belong to their recorded revisions. [E1 physical record](adopting-e1.md#physical-record).

**UART, SPI, DMX512 and PS/2 ran together. A standard CAN node
leaves one machine free. The shipped USB device and Ethernet drivers each take all four.
A separate full-size Ethernet send test uses just one.**
The two trials below use fewer machines for a limited set of messages.

## How to count

Each machine runs up to 32 instructions locally. The separate **store**
has 1,024 words of 16 bits. A saved program page takes 32 words. The
**CRC unit** computes a running check on one bit stream at a time.
The tables count [shipped roles](protocols.md) and [drivers](../sw/mimic/drivers)
on one chip. Read “each” as one choice per named role.

| Role | Machines | Store words | Hardware CRC |
| --- | ---: | ---: | --- |
| UART, MIDI, DMX512, PS/2, RC5, Wiegand, S.BUS, servo PPM sum, SENT, Manchester, differential Manchester | 1 per direction | 0 | No |
| SPI controller or target, I2C controller, 1-Wire master, JTAG controller, SWD probe, MDIO controller | 1 each | 0 | No |
| I2C listener / target or clone | 2 / 3 | 0 | No |
| Buffered I2C listener | 2 | 1 per START or byte reserved | No |
| SPI or I2C target with [buffering](../sw/mimic/drivers/_capture.py) | 1 / 3 | Incoming bytes reserved + reply bytes | No |
| 1-Wire READ ROM (also fast recovery) / search | 2 / 3 | 0 | No |
| JTAG target with registers | 3 | 0 | No |
| LIN master / answering node, DALI one direction / lamp or controller | 1 / 2 | 0 | No |
| HDLC or Modbus RTU one direction / answering Modbus device | 1 / 2 | 0 | Yes |
| [CAN](../sw/mimic/drivers/can.py) 11-bit receive / send with arbitration / node | 1 / 2 / 3 | 0 | Yes / No / Yes |
| CAN mixed IDs, extended node, full DLC or error signalling | 4 each | 0 | Yes |
| USB device low or full speed, including full-speed retry | 4 | 0 | Yes |
| USB full speed with [interrupt IN](../sw/mimic/drivers/usb_reports.py) or keyboard | 4 | 71 (0–63 and 1017–1023) | Yes |
| [Ethernet](../sw/mimic/drivers/ethernet.py) driver with linked queues / single-frame store or ping / burst | 4 | 0 / 761 / 1,023 | Yes |
| [Ethernet full-size send alone](../sw/tests/test_store.py#L209-L242), 1,514 bytes plus FCS | 1 | 763 | Yes |
| DMX512 to WS2812 bridge, NEC infrared send, HUB75 row + data | 2 each | 0 | No |
| Store-backed JTAG target / cJTAG / SWD target | 1 / 2 / 4 | 256 / 258 / 128 | No / No / Yes |
| SDA 2506 / Z80 memory / BCD display | 1 each | 192 / 32 per bank / 32 | No |
| DCF77 / PDI memory | 2 each | 704 / 1,024 | Yes |
| [VGA from the store](../flow/fpga/de10_standard/vga/README.md) | 3 | 960 | No |

<details>
<summary>Other wire programs and device profiles</summary>

| Role | Machines | Store words | Hardware CRC |
| --- | ---: | ---: | --- |
| DHT11, AM2302, EM4100, HX711, ST7920, WS2812, APA102, ST7789, NEC receive, quadrature, PWM, I2S, S/PDIF, caliper, Maple send | 1 each | 0 | No |
| ISO 7816 T=0, ADB, N64 Joybus, HD44780 | 1 per side | 0 | No |
| DShot, NMRA DCC, TLC5940, PDM microphone, parallel load shift chain, I3C SDR, BiSS C | 1 each | 0 | No |
| EasyScale, EasySet, HDQ, ultrasonic trigger and echo, CC25xx debug, asynchronous parallel FIFO, multiplexed parallel ADC, IEEE 1284 compatibility, HDB3, 64 kbit/s codirectional, TI-8x link, Genesis pad, GamePad Cobra, Gravis GrIP, InterAct digital | 1 each | 0 | No |
| Full-speed USB packet test, sender / receiver alone | 1 / 2 | 0 | No |
| Device commands on SPI or I2C controllers, including PCA9571, MAX7219, WS2801, ADF4351, AD5626, LTC2607 | 1 each | 0 | No |
| I2C memory, M24C02, DS1307, PCF8563, TCA6408A, MCP23017, EDID | 4 each | 256 | No |
| LM75A / MXC6225XU or XFP / Nunchuk / ATSHA204A | 3 each | 0 / 2 / 6 / 4 | No |
| MRF24J40, ADXL345, CC1101, nRF24L01+, nRF905, ENC28J60, ST25R3916 | 1 each | 64 | No |
| W25Q80DV, AVR ISP, DS28EA00, DS2408, DS2433 | 1 each | 256 | No |
| ADE7758, ADNS-5020, X2444 / RFM12 | 1 each | 32 / 32 + queued bytes | No |
| NES pad / STM32 JTAG-DP or EJTAG / CFP | 1 each | 1 / 2 / 2 | No |
| PAN1321 / Amulet ASCII | 2 each | 1 / 4 per slot | No |

Counts cover the operations in the [device trials](protocols.md#device-roles-and-replies).
Host calculations cost no hardware CRC. The [wire trials](../sw/mimic/drivers/wire_trials.py)
and [later links](../sw/mimic/drivers/wire_links.py) start on machine 0.
Two such drivers need remapping before they can share the chip.
For [capture](../sw/mimic/drivers/logic_analyser.py), the logic analyser
uses 1–4 machines and no store, or one machine and all 1,024 words.
Neither version uses CRC.

</details>

## Which combinations fit?

Run [the counter](../sw/tools/fits.py) from the repository root. Use
`--list` for the role names and `--help` for buffer sizes and board options.

```sh
python3 sw/tools/fits.py uart spi dmx ps2
python3 sw/tools/fits.py can hdlc-tx
python3 sw/tools/fits.py dali-lamp uart-duplex
```

The commands give **FITS**, **DOES NOT FIT** and **UNKNOWN**, respectively.
FITS covers the measured core profile. Short names select UART, DMX and
PS/2 senders, the SPI controller and the standard CAN node. The counter
uses the largest resident program on each machine and counts saved pages
in the store. It assumes independent pins and the trial clock. Use
`--mhz` to check another clock. The four-way case includes the stored
UART byte. Use `--board` to check host pin reservations.
For example, `dmx@12` moves the lighting output. A remap still needs testing.
An unknown role, missing size or unmeasured overlap gives UNKNOWN unless a
known conflict already rules it out. A question mark marks a missing count.

Add rows up to four machines and 1,024 **non-overlapping** words.
Check pins, clock, interrupt flags, line coder and pin comparator too.
Only one stream runs each way. Lookup shares the receive channel.
Some drivers need the store or host bus to themselves.

For example, [the four-way model test](../sw/tests/test_together.py#L31-L44)
uses UART output 8, SPI outputs 9 and 10 with input 6, lighting output
11 and keyboard pins 0 and 1. Check the [physical map](architecture.md#the-pin-assignment)
before wiring it. Output 11 is also the host's SPI reply. The model
uses a direct register bus here. For a board, move the lighting output
to a free pin such as 12 and check for four-line bus use first.

- **Fits on paper.** A DALI lamp plus two-way UART uses 2 + 2 machines.
  Replace UART with SPI and MIDI send for 2 + 1 + 1.
- **Clashes.** A CAN node and HDLC sender fit by machine count, but need
  the same CRC unit and incompatible line coding. Even send-only CAN
  configures the CRC at startup. Ethernet ping leaves CRC to the receiver
  by computing the outgoing check on the host.

[These tests](../sw/tests/test_together.py) checked overlapping transfers
on one modelled chip per case at 48 MHz. [Verilog replay](../verif/replay/README.md)
agreed on driven pins, output enables and host reads every clock.
The DMX tests require overlap with the first lighting slot, after the
break and start code. IDs and bytes are in hexadecimal.

| Together | What came through | Clocks |
| --- | --- | ---: |
| UART + SPI | UART A5, SPI sent 69 and read FF | 12,577 |
| UART + DMX512 | A5 and lighting value 56 | 19,768 |
| SPI + DMX512 | 69 and lighting value 56 | 19,763 |
| All three + PS/2 | A5 from the store, SPI 69, lighting 56 and key 1C with odd parity | 53,557 |
| CAN + UART | ID 123 with 00 FF and acknowledgement, plus A5 | 6,998 |

## Can pages save a machine?

**Low-speed USB in three machines worked for this exchange at 48 MHz.
At 24 MHz all three replies were late.** Two machines read tokens and
data. The third swaps between listening and replying. Two pages and
22 words of queued data occupy 86 store words. A page takes about 100 clocks,
over six bit times at 24 MHz. The store supplied the replies, including
a host-computed outgoing CRC. The chip checked incoming data.

| Clocks per bit | ACK after SETUP data | DATA1 on IN | NAK on next IN |
| --- | ---: | ---: | ---: |
| 32 at 48 MHz | 5.3125 | 4.8125 | 4.8125 |
| 16 at 24 MHz | 8.375 | 7.875 | 7.875 |

Times are in bits from the end of the host packet to the first reply
edge. The [test window](../sw/tests/test_usb_device.py) is 2 to 6.5.
Both rates gave the expected wire bits, including eight DATA1 bytes.
This preloaded sequence at address zero leaves out enumeration, STALL,
retry and closely spaced follow-up packets.

**11-bit CAN in two machines worked at 1 Mbit/s and 48 MHz.** One
receives and checks CRC. The other loads its send page before waiting
for idle, then compares the two pins during each bit to detect losing
the bus. Two pages plus eight words for the frame occupy 72 store words.
ID 400 hex sent alone, beat 700 and yielded to 100. The loser retried
after the winner was acknowledged. Our retry needed host service.
This covers one bus delay of three clocks and no error frames.

All ten cases agreed over 197,881 clocks. The 24 MHz test requires
the observed late replies. The five concurrent runs used 112,663 clocks,
the USB trials 30,082 and the CAN trials 55,136. Repeat from the repository root.

```sh
make -C verif/replay
cd sw
PYTHONPATH=../verif/replay:. python3 -m pytest -q -p recorder tests/test_together.py
```

These are digital core tests. They do not check host SPI bandwidth,
electrical timing, every combination or complete protocol compliance.
