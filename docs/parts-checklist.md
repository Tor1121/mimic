# One afternoon with the parts

**For one evening, take the [five parts](parts-evening.md) first.** This page is the long version.

**Nothing has been connected or measured yet.** Allow four hours. Save
the complete output even on FAIL. Put the terminal in each shot and save
the [logic analyser captures](parts-tests.md) alongside it.

## Before the clock starts

Load the [48 MHz image and Pico host](../flow/fpga/de10_standard/README.md#48-mhz-bench-revision).
Keep SW9 down and the host wires in place. Follow the
[setup](parts-tests.md#set-up-once) to get the examples. In the repository run

```sh
py -m pip install mpremote "python-can[gs-usb]" pyserial minimalmodbus
py sw/pc/parts_setup.py ../pico-examples/pio can rs485 modbus dmx video display strip encoder dht11 ds18b20 infrared remote hx711 sound text
```

Use two terminals for laptop and Pico. Replace COM8 with the actual
RS-485 port and use python3 for py on Linux. Each **run** below is a
Pico command. For example, run `can` with

```sh
py -m mpremote exec "import parts_tests; parts_tests.run('can')"
```

Substitute each quoted test name in order. Require the final PASS and
the checks below. Power off everything between wiring changes. Numbers
are DE10 header pins unless marked Pico. Verify 29 = 3.3 V, 11 = 5 V,
12 and 30 = ground. Use 29 for all 3.3 V modules and join all grounds,
including adapters and external supplies. Keep 5 V off FPGA inputs.
Signal names describe functions. For any unknown pin name, **read it on the board**
and verify against the module diagram before connecting.

### Resistors and capacitors

Counts cover separate harnesses, even where a resistor can be reused.
Count fitted components toward the totals. Check resistance with power off.

| Value | Count | Where |
| --- | --- | --- |
| 120 Ω | 2 per active bus (4 total for separate CAN and RS-485 pairs) | One at each end of CAN or RS-485, including built-in termination. Reuse the pair when changing buses |
| 330 Ω | 3 | Two RS-485 bias resistors and one LED data resistor |
| 1 kΩ | 2 | Audio series and text contrast |
| 2.2 kΩ | 2 | LED return divider |
| 4.7 kΩ | 2 | DS18B20 and DHT11, omit the latter if fitted |
| 10 kΩ | 4 | First RO pull-up, HX711 clock pull-down, two audio bias resistors |
| 100 nF | 2 | Buffer bypass and audio series coupling |

Use BSS138 boards with pull-ups already fitted on both sides of all seven
channels (14 onboard pull-ups). Use modules with onboard decoupling.
Leave the text backlight disconnected. No loose IR driver parts are needed.

## 0–30 min · CAN

- Wire the 3.3 V SN65HVD230 transmit input to 17 and receive output to
  18. Join CANH, CANL and ground to the DSD TECH SH-C30A. Check about
  60 Ω across H and L with power off.
- Start `py sw/pc/parts_can.py gs_usb 0` for candleLight, then run `can`.
  Require 20 acknowledgements, 20 replies with every data bit inverted
  and zero bad frames. Film both logs and the adapter. Stop with Ctrl-C.

## 30–80 min · RS-485

Wire two 3.3 V MusRock MAX3485 boards. Join A to A and B to B. Bias A
to 29 and B to ground through 330 Ω each. Terminate both ends. On the
first board connect DI to 15, RO to 16 with 10 kΩ to 29 and the single
enable (DE and /RE joined) to 5. Photograph the pull-up and both enables.

1. Ground second enable and DI, connect second RO to 14. Run `rs485`
   without the adapter. Photograph 20/20 matching frames. This checks
   wiring only.
2. Replace the second module with the USB-RS485 adapter on A, B and
   ground. Recheck termination. Run `modbus`, then start
   `py sw/pc/parts_modbus.py COM8` at the prompt. Photograph both logs
   showing 30 clean rounds and at least 50 requests answered at 9600 baud.
3. Start `py sw/pc/parts_dmx.py COM8` first, then run `dmx`. Film both
   logs showing 20 consecutive correct inverted replies at 250000 baud,
   8N2 with break. Stop the laptop program.

## 80–145 min · Video

Remove the bus wiring. Build this set once. Keep all three parts in place.

- **Waveshare 2 inch ST7789** — DIN 20, CLK 33, DC 34, CS 35, RST 36,
  VCC and BL 29, ground 12. Run `display`. Require three identical IDs
  other than all zeros or ones, then register 0x0B matching A8, 54 and
  00. Photograph all eight bars from top to bottom of the 240×320 panel.
- **WS2812B** — clip eight LEDs at a cut mark. Follow the
  [supply limits](parts-tests.md#strip-current). Use a separate current-limited
  5 V supply for strip and 74AHCT125 until the rating is known. Pin 31
  to buffer input 2, output 3 through 330 Ω to DIN. Buffer 14 to 5 V,
  1, 4, 5, 7, 9, 10, 12 and 13 to ground, 100 nF across 14 and 7.
  DOUT through 2.2 kΩ to 23, another 2.2 kΩ from 23 to ground.
  Run `strip`. Require five exact returned markers and no extra colour
  on the final frame. Film both clips, changing colours and final green.
- **KY-040** — supply 29, DT 25, CLK 26. Run `encoder`. Film a marked
  full clockwise turn and return. Require 80 ± 8 counts then 0 ± 4, never below −8.
- Run `video`. Film the knob, moving bar, moving light and terminal in
  one take. Cover at least 128 steps of travel and require all of at
  least 50 frames correct plus both display checks before and after.
  For either display test, visible output without readback is
  **picture only**, never PASS.

## 145–205 min · Sensors and infrared

Disconnect the video set. Test one 3.3 V part at a time.

| Run | Wires | PASS | Photograph or film |
| --- | --- | --- | --- |
| `dht11` | Data 14, 4.7 kΩ to 29 unless fitted | After discard, five valid checksums, 5–95% RH, 5–45 °C within 2 °C | Sensor and five readings |
| `ds18b20` | Data 13 and Pico GP4 (physical 6), 4.7 kΩ to 29 | Family 28, both CRCs, 5–45 °C, same Pico reading and both devices discovered | Shared wire and search results |
| `infrared` | Sender input 32, receiver output 24, both boards on 29 | Five identical returns then 0.2 s quiet | Film the optical path and log |
| `remote` | Keep receiver on 24, point an NEC remote at it | Five distinct valid keys, at most one damaged frame | Film keys and decoded values |
| `hx711` | Clock 19 with 10 kΩ to ground, data 27. Clip bare wires separately to pinned excitation ± and signal A ± by function | Ten varying unsaturated empty readings, equal load increments within 10%, return within 5% of one step | Film fixed end, two equal weights added in sequence and both removed |

## 205–240 min · Audio and text

- **PCM5102** — verify the board accepts 3.3 V. BCK 33, LCK 34, DIN 35,
  SCK and FMT grounded, XSMT 29. OUTL through 1 kΩ and 100 nF in series
  to Pico GP26 (physical 31), with one 10 kΩ to 29 and one to ground at
  GP26. Run `sound`. Photograph the ADC wiring and tone results. Both
  750 and 1500 Hz scores must reach 1000 and the weaker must be at least
  ten times the largest off-tone or silent score.
- **HD44780** — supply 11, contrast through 1 kΩ to ground. Use BSS138
  shifters with low rail 29 and high rail 11. Route 13–16 to DB4–DB7,
  17 to RS, 18 to R/W and 19 to E through separate channels. Run `text`.
  Photograph the two lines and their exact memory readback. Both must match.

PS/2 keyboard, APA102, LAN8720 and 24LC02B are **simulated only**.
