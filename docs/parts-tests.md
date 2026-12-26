# Tests with ordinary parts

**Wire one part, run one command, read PASS or FAIL.** Every test needs the
[48 MHz image](../flow/fpga/de10_standard/README.md#48-mhz-bench-revision)
on the DE10-Standard and the Pico W wired as its host. Each pass was fixed
here, before the first measurement, and rests on something only the part
can know, such as its checksum or an answer from a second device.

> **No part has been bought, connected or measured yet.** The scripts have
> run only against [models of the parts](../sw/tests/parts_desk.py), written
> from data sheets. The models have no voltages, no loose wires and no
> electrical noise.

## Before you order

These details decide whether a part can be tested at all.

| Part | Look for | Why |
| --- | --- | --- |
| ST7789 display, 240x240 | **A CS pin** (eight pins, not seven) | Without CS the controller [needs SPI mode 3](https://forum.arduino.cc/t/st7789-library-fusion/524902), and the program used here is mode 0. Reading also [needs CS to go high](https://dl.espressif.com/dl/schematics/LCD_ST7789.pdf) before the next command |
| WS2812B stick | A solder pad marked DOUT or DO | The pass reads what leaves the last LED |
| RS-485 modules | MAX3485 (3.3 V, not MAX485), with DE and RE on **separate** pins | The script switches DE. RE stays low |
| USB-RS485 adapter | One that runs at 250,000 baud and can send a break | DMX512 needs both. An FT232 type is the safer choice (not checked against a document) |
| USB-CAN adapter | slcan or candleLight firmware, 120 Ω that can be switched on | python-can 4.7.0, which the laptop's program uses, has both in its list |
| Load cell | Two equal weights, such as two full bottles | The pass compares them |
| Soldering iron and pin headers | LED stick, HX711 and many small modules come without pins | A pushed-in header makes a bad contact |

Resistors for everything below, if wired one part at a time: 100 Ω, 330 Ω
(3), 1 kΩ (2), 2.2 kΩ (4), 4.7 kΩ, 10 kΩ (3). Measure each one, because a
strip marked 2.2 kΩ [once held 220 Ω](external-parts.md#what-actually-ran-on-a-board).

## Rules for every wiring

1. Switch both boards off before you change a wire.
2. **The chip's inputs take 3.3 V only.** Parts marked **5 V** below can put
   out more. Connect their supply first, measure the output with a meter,
   and connect it to the header only if it shows 3.4 V or less.
3. All grounds together: part, DE10 (pins 12 and 30), Pico.
4. 3.3 V comes from header pin 29 and 5 V from pin 11. The board's
   [manual](https://ftp.intel.com/Public/Pub/fpgaup/pub/Intel_Material/Boards/DE10-Standard/DE10_Standard_User_Manual.pdf)
   allows 1.5 A and 1 A. Check pins 11, 12, 29 and 30 with a meter: their
   places come from [this page](../flow/fpga/de10_standard/README.md#the-header),
   not from the manual's text.
5. SW9 stays down. Leave the [five host wires](../flow/fpga/de10_standard/README.md#step-2-the-pico-and-the-self-test)
   and the second ground in place.

GPIO0 to GPIO7 go both ways. From GPIO8 up, a pad's input and its output are
**different header pins**, so the tables say which one is meant. The pins
follow from [the board's top file](../flow/fpga/de10_standard/de10_mimic.v),
and [a test](../sw/tests/test_parts.py) compares every row below with it.

## Set up once

Raspberry Pi's programs are not in this repository. The script assembles
them from your own copy, unmodified, and copies the files that the named
tests need. In PowerShell or a terminal, from the repository:

```sh
git clone --depth 1 --branch sdk-2.3.1 https://github.com/raspberrypi/pico-examples ../pico-examples
py -m pip install mpremote
py sw/pc/parts_setup.py ../pico-examples/pio dht11 encoder
```

(On Linux write `python3` for `py`.) Then run a test:

```sh
py -m mpremote exec "import parts_tests; parts_tests.run('dht11')"
```

The first lines name the files. The next one says that the chip answers and
how fast its clock is, so a wrong FPGA image is found before the part gets
the blame. The last line is `dht11: PASS` or `dht11: FAIL`. Every test has a
time limit. At the Pico's prompt, `parts_tests.run("strip", leds=16)` sets
an option.

**Keep every printout, the failures too.** If a pass rule turns out to be
wrong, change it here with a date and the reason, and run again.

**Logic analyser** (8 channels, 24 MHz): ground first, then the channels
named below, 24 MS/s unless a rate is given. Save the raw file under the
test's name. It is evidence beside the verdict, and never replaces it.

## Group A

### Display

`display` · ST7789, Raspberry Pi's `st7789_lcd` · supply 3.3 V

| Display pin | Mimic pad | Header pin | Between them |
| --- | --- | --- | --- |
| SDA | GPIO7 | 20 | nothing |
| SCL | GPIO12 out | 33 | nothing |
| DC | GPIO13 out | 34 | nothing |
| CS | GPIO14 out | 35 | nothing |
| RES | GPIO15 out | 36 | nothing |
| VCC and BLK | | 29 | 3.3 V |

**Pass:** the display gives the same identity three times, neither all
zeros nor all ones, and register 0x0B returns three values written just
before. An ST7789 [should say 858552](https://dl.espressif.com/dl/schematics/LCD_ST7789.pdf).
**By eye, not part of PASS:** eight bars, white, yellow, cyan, green,
magenta, red, blue, black. Take a photo. If the bars are right and the test
fails, the module probably does not let SDA talk back. Record "picture
only", not PASS.
**Capture:** SCL (3 MHz), SDA, DC, CS, RES. Decode as SPI mode 0.

### LED stick

`strip` · WS2812B, Raspberry Pi's `ws2812` · supply **5 V**, header pin 11 ·
option `leds=16`

| Stick pin | Mimic pad | Header pin | Between them |
| --- | --- | --- | --- |
| DIN | GPIO8 out | 31 | 74AHCT125 pin 2 in, pin 3 out, then 330 Ω |
| DOUT, **5 V** | GPIO11 in | 23 | 2.2 kΩ in series, and 2.2 kΩ from the header side to ground |

The [74AHCT125](https://ti.com/lit/pdf/SCLS264) gets 5 V on pin 14 and ground
on pins 7, 1, 4, 5, 9, 10, 12 and 13, with 100 nF across its supply. It is needed because the LED
[wants 0.7 x 5 V = 3.5 V](https://cdn.shopify.com/s/files/1/0174/1800/files/WS2812B-LED-datasheet.pdf)
for a 1. The two resistors turn 5 V into 2.5 V, and the FPGA
[takes 1.7 V as high](https://intel.com/content/www/us/en/docs/programmable/683801/current/single-ended-i-o-standards.html).
Measure that point before connecting it.
**Pass:** each LED keeps the first colour it hears and passes on the rest.
Five times the script sends one colour too many, and exactly that colour has
to come out of the last LED. With no colour too many, nothing may come out.
**Capture:** header pins 31 and 23, and DIN after the buffer.

### DHT11

`dht11` · our [dht11.pio](../sw/examples/dht11.pio) · supply 3.3 V. A DHT22 does not work here:
[am2302.pio](../sw/examples/am2302.pio) plays that sensor and does not read it.

| Sensor pin | Mimic pad | Header pin | Between them |
| --- | --- | --- | --- |
| DATA | GPIO1 | 14 | 4.7 kΩ to 3.3 V, unless the module has a resistor already |

**Pass:** five readings in a row with a right checksum, 5 to 95 % humidity,
5 to 45 °C, and no more than 2 °C apart. The first reading does not count,
because the sensor [answers with an old one](../sw/mimic/drivers/dht11.py).
**Capture:** DATA, 1 MS/s, from the falling edge.

### DS18B20

`ds18b20` · Raspberry Pi's `onewire`, then
[parts_demo.py](../sw/board/parts_demo.py) · supply 3.3 V

| Sensor pin | Mimic pad | Header pin | Between them |
| --- | --- | --- | --- |
| DQ (middle) | GPIO0 | 13 | 4.7 kΩ to 3.3 V, and a wire to Pico GP4 (pin 6) |

**Pass**, all of it: Mimic reads a serial number of family 28 and nine bytes
of data, both with a [right CRC](https://www.analog.com/media/en/knowledge-bundles/ds18b20.md),
at 5 to 45 °C (85 °C is what the sensor says before it has measured). The
Pico, with MicroPython's own code, reads the same temperature. Then Mimic
plays a second sensor, and the Pico has to find both.
**Capture:** DQ, 1 MS/s.

### Infrared

`infrared` and `remote` · Raspberry Pi's `nec_carrier_burst`,
`nec_carrier_control`, `nec_receive` · supply 3.3 V

| Part | Mimic pad | Header pin | Between them |
| --- | --- | --- | --- |
| Receiver OUT | GPIO12 in | 24 | nothing. **5 V** if you supply it with 5 V, so do not |
| 2N2222 base | GPIO9 out | 32 | 1 kΩ |

Emitter to ground. Collector to the LED's short leg, long leg through 100 Ω
to 3.3 V, about 20 mA by calculation. Pin orders differ between makers, both of the
transistor and of the receiver, so read the sheet that came with yours.
Point LED and receiver at the same wall.
**Pass, `infrared`:** five frames go through the air and come back the same,
then the receiver is silent for 0.2 s.
**Pass, `remote`:** five different keys of the remote control, each with the
[right check byte](https://www.sbprojects.net/knowledge/ir/nec.php), and at
most one damaged frame. This is the stronger test, since nobody here made
the remote. **Capture:** header pins 32 and 24.

### Rotary encoder

`encoder` · KY-040, Raspberry Pi's `quadrature_encoder` · supply 3.3 V

| Encoder pin | Mimic pad | Header pin | Between them |
| --- | --- | --- | --- |
| DT | GPIO13 in | 25 | nothing |
| CLK | GPIO14 in | 26 | nothing |

The module's [10 kΩ resistors](https://envistiamall.com/blogs/learn/ky-040-rotary-encoder-module-user-guide)
pull DT and CLK up to whatever feeds its + pin: **5 V** there would reach
the chip.
**Pass:** one full turn clockwise and back to the mark gives 80 counts (20
clicks of four changes, within 8), then 0 (within 4). For a knob with
another number of clicks set `turn=` before the first run. If it counts
backwards, exchange DT and CLK. **Capture:** both pins, 1 MS/s.

### Load cell

`hx711` · our [hx711.pio](../sw/examples/hx711.pio) · supply 3.3 V

| HX711 pin | Mimic pad | Header pin | Between them |
| --- | --- | --- | --- |
| SCK | GPIO6 | 19 | 10 kΩ to ground, or the converter [switches off](https://e2e.ti.com/cfs-file/__key/communityserver-discussions-components-files/73/HX711.pdf) while nobody drives it |
| DT | GPIO15 in | 27 | nothing. **5 V** if VCC is 5 V |

Screw one end of the cell down and let the other hang free. The usual
colours are red E+, black E-, white A-, green A+ (not checked against a
document).
**Pass:** ten readings of the empty cell are neither all equal nor at full
scale. The first weight moves the count. The second, equal weight moves it by the
same amount within 10 %. With both off, it is back within 5 %. The script
says when to do what. **Capture:** both pins.

### EEPROM

The 24LC02B is [run 13 of the bench plan](bench-session.md#13-mimic-as-i²c-controller-at-400-kbits--40-min--new).
It uses GPIO2 and GPIO3, which are free in group A.

## Group B

These use GPIO1 to GPIO5. Take the DHT11 off first. The laptop needs
`py -m pip install python-can pyserial minimalmodbus`.

### CAN

`can` · our [can.pio](../sw/examples/can.pio), 125 kbit/s · supply 3.3 V

| SN65HVD230 module | Mimic pad | Header pin | Between them |
| --- | --- | --- | --- |
| CTX (D) | GPIO4 | 17 | nothing |
| CRX (R) | GPIO5 | 18 | nothing |

CANH to CANH, CANL to CANL, and a ground wire to the adapter. With
everything off, a meter between CANH and CANL must show about 60 Ω: 120 Ω in
the module and 120 Ω in the adapter. The second module stays a spare.
Start `py sw/pc/parts_can.py slcan COM7` on the laptop, then the test.
**Pass:** 20 frames, each acknowledged by the adapter's own CAN controller,
and each answered by the laptop with all data bits turned round.
**Capture:** header pins 17 and 18, decoded as CAN at 125,000.

### RS-485

`rs485`, then `modbus`, then `dmx` · [modbus.pio](../sw/examples/modbus.pio),
[modbus_rx.pio](../sw/examples/modbus_rx.pio), [dmx_tx.pio](../sw/examples/dmx_tx.pio),
[dmx_rx.pio](../sw/examples/dmx_rx.pio) · supply 3.3 V

| Module pin | Mimic pad | Header pin | Between them |
| --- | --- | --- | --- |
| First module DI | GPIO2 | 15 | nothing |
| First module RO | GPIO3 | 16 | nothing |
| First module DE | GPIO10 out | 5 | nothing |
| Second module RO, only for `rs485` | GPIO1 | 14 | nothing |

RE of both modules and DE of the second go to ground. A to A, B to B (some
makers swap the letters). **Add 330 Ω from A to 3.3 V and 330 Ω from B to
ground.** Between two frames nobody drives the pair, and a
[MAX3485](https://www.analog.com/media/en/knowledge-bundles/max3483-max3491.md)
promises a 1 only above 0.2 V or with its inputs open, not across a 120 Ω
resistor. With two such resistors the pair then rests at 0.27 V.

| Test | On the laptop | Pass |
| --- | --- | --- |
| `rs485` | adapter unplugged | 20 of 20 DMX512 frames from the first module to the second, a check of the wiring |
| `modbus`, 9,600 baud | `py sw/pc/parts_modbus.py COM8`, started after the test | 30 rounds of reading and writing with the library MinimalModbus, none wrong, and at least 50 requests answered |
| `dmx`, 250,000 baud | `py sw/pc/parts_dmx.py COM8`, started before the test | 20 frames in a row that the laptop reads without a fault and answers, and that Mimic reads back right |

**Capture:** DI, RO, DE. Decode RO as UART, 9600 8N1 or 250000 8N2.

## If time is left

| Test and part | Part pin | Mimic pad | Header pin | Between them, supply |
| --- | --- | --- | --- | --- |
| `sound`, PCM5102 | BCK | GPIO12 out | 33 | 3.3 V supply. SCK and FMT to ground, XSMT to 3.3 V |
| `sound` | LCK | GPIO13 out | 34 | |
| `sound` | DIN | GPIO14 out | 35 | |
| `phy`, LAN8720 | MDC | GPIO12 out | 33 | 3.3 V supply |
| `phy` | MDIO | GPIO3 | 16 | 2.2 kΩ to 3.3 V |
| `text`, HD44780 | DB4 | GPIO0 | 13 | **5 V** supply. Both-way shifter on all seven wires |
| `text` | DB5 | GPIO1 | 14 | shifter |
| `text` | DB6 | GPIO2 | 15 | shifter |
| `text` | DB7 | GPIO3 | 16 | shifter |
| `text` | RS | GPIO4 | 17 | shifter |
| `text` | R/W | GPIO5 | 18 | shifter |
| `text` | E | GPIO6 | 19 | shifter |
| `apa102`, APA102 | DI | GPIO8 out | 31 | **5 V** supply. 74AHCT125, pin 2 in, pin 3 out |
| `apa102` | CI | GPIO9 out | 32 | 74AHCT125, pin 5 in, pin 6 out |
| `apa102` | DO, **5 V** | GPIO13 in | 25 | 2.2 kΩ and 2.2 kΩ, as for the LED stick |
| `apa102` | CO, **5 V** | GPIO14 in | 26 | the same |
| `keyboard`, PS/2 | data, **5 V** | GPIO2 | 15 | both-way shifter, keyboard on 5 V |
| `keyboard` | clock, **5 V** | GPIO3 | 16 | both-way shifter |

| Test | Pass |
| --- | --- |
| `sound` | The Pico measures the converter's analog output: 750 Hz and 1,500 Hz are there while they are sent, and at most a tenth of that otherwise. OUTL through 1 kΩ and 100 nF to Pico GP26 (pin 31), and 10 kΩ from GP26 to 3.3 V and to ground. No headphones on this output |
| `phy` | One address answers with [identity 0007 C0Fx](https://static.chipdip.ru/lib/928/DOC012928190.pdf), and register 4 keeps what is written to it, 100 times |
| `text` | Two lines are read back from the display's own memory. V0 (contrast) needs about 1 kΩ to ground, and looking at it is not part of PASS |
| `apa102` | As for the LED stick: the colour for a ninth LED comes out behind the eighth, after one empty frame for each LED |
| `keyboard` | Type MIMIC. The right keys, and no byte with a wrong parity bit |

**Capture:** the pads of the table. Decode as I2S, MDIO, SPI (APA102) or PS/2.

## Three parts at once

`video` runs the display, the LED stick with eight LEDs and the knob, wired
as in group A. The knob moves a bar on the display and a light on the
stick.

| | Used | There are |
| --- | --- | --- |
| Machines | 4 | 4 |
| Program words | 2, 4, 3 and 24, together 33 of the 128 | 32 for each machine |
| Pads for parts | 9 (display 5, stick 2, knob 2) | 20, besides the host's four |
| Store words | 768 for eight colours | 2,048, in two halves of 1,024 |

It fits, with all four machines busy. On an RP2040 the same four programs
would not go into one PIO block, which holds 32 words for all its machines.
**Pass:** the display gives the right answers before and after, the knob
moves at least 128 steps, and every one of at least 50 LED frames comes
back right from the last LED. The script also counts the frames that left
while pixels were on their way. **Film** the knob, both parts and the
printout in one take.

## What was checked, and what was not

- **Simulated:** each script ran against its part's model, first with a good
  part and then with faults that it has to find: a wrong checksum, a cut
  wire, a wrong number of LEDs, no part. If the chip stops answering in the
  middle, every test still ends in time. MicroPython on a computer repeated the
  good runs with the same register accesses and printout
  ([test_parts.py](../sw/tests/test_parts.py)). Most runs used a lower
  clock than 48 MHz with the timing scaled. The display, the LED stick, CAN
  and DMX512 also ran at 48 MHz.
- **Tried on a computer:** the Modbus program with the real MinimalModbus
  library over a pretended serial port, and the CAN program with python-can's
  virtual bus. No adapter was involved.
- **Not checked at all:** every voltage, the resistor values in a real
  circuit, a real Pico's speed and memory with these files, any real part,
  any USB adapter, `mpremote` with a Pico, and any capture.
- **Not checked against a document:** the pin names printed on modules, wire
  colours, the shifter with the HD44780 and PS/2, and the PCM5102 module's
  solder bridges. The other facts link to the page they came from.
