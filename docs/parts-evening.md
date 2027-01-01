# One evening with five real parts

**Status: ready to run, not run yet.** At the end, the chip on the FPGA board has talked to five
parts that other people made. For four of them, sigrok reads a recording of the wires as a
second judge.

This is the second evening, after [the three tests at 48 MHz](bench-48mhz.md).
[The invented protocols](../verif/invented/board/README.md) come after it. About three hours. If time is
short, stop after any part.

| Part | What it shows | Who judges |
| --- | --- | --- |
| 1. Temperature sensor DS18B20 | 1-Wire with a real sensor, and the chip as a second sensor on the same wire | The sensor's check bytes, the Pico, the recording |
| 2. Display | A picture from Raspberry Pi's own program | The display's own registers, a photo |
| 3. Infrared remote | Five keys of a remote control | The remote's check bytes, the recording |
| 4. CAN | 20 messages to a USB adapter, 20 answers | The adapter's CAN controller, the laptop, the recording |
| 5. RS-485 with Modbus | A laptop reads and writes registers in the chip | The library MinimalModbus, the recording |

The rules were fixed before the first run. **Write down the first result of each part, also if it fails
and a second try works.** Keep every file.

## Before the evening

1. Lay out: DS18B20, the 240×320 display, the infrared receiver and a remote, one SN65HVD230 and the
   USB-CAN adapter, one MAX3485 module and the USB-RS485 adapter, the logic analyser.
   Resistors: 4.7 kΩ, 10 kΩ, two of 330 Ω, and 120 Ω if a module has none.
2. The board uses the same image as the first evening, `de10_mimic_48`.
3. Install [PulseView and sigrok-cli](https://sigrok.org/wiki/Downloads). `sigrok-cli --version`
   has to work in PowerShell.
4. In PowerShell, from the root of the repository:

```
git clone --depth 1 --branch sdk-2.3.1 https://github.com/raspberrypi/pico-examples ../pico-examples
py -m pip install mpremote "python-can[gs-usb]" pyserial minimalmodbus
py sw/pc/parts_setup.py ../pico-examples/pio ds18b20 display remote can modbus
mkdir parts-evening
```

## The same steps for every part

1. **All power off.** Remove the part before. The five wires to the Pico and both grounds stay.
2. Wire the part from its table. **Read the pin names on the board of the part.** They may be in another order.
3. **Header pin 11 is 5 V: nothing goes there.** All parts of this evening take 3.3 V from pin 29. Ground is pin 12 or 30.
4. Analyser: ground first, then the wires of the last column. Keep the names D0 to D7 in PulseView and record all eight.
5. Power on, load the image, press KEY0.
6. In PulseView set the rate and the number of samples, choose the trigger and press Run.
7. Start the test. It ends with `PASS` or `FAIL`.
8. Save the recording in `parts-evening` under the name of the test, for example `can.sr`, and judge it.

```
py -m mpremote exec "import parts_tests; parts_tests.run('can')"
py sw/pc/parts_recording.py can parts-evening/can.sr
```

## 1. DS18B20

| Sensor | Header pin | Analyser |
| --- | --- | --- |
| DQ | 13, also Pico GP4 (its pin 6), and 4.7 kΩ to pin 29 | D0 |
| VDD, GND | 29, 12 | |

Record 4 MHz, 20 M samples, trigger D0 falling. Run `ds18b20`. **Good:** a serial number that starts with 28, a room
temperature, the same one from the Pico, and two devices in the search.

## 2. Display

| Display | Header pin |
| --- | --- |
| DIN | 20 |
| CLK | 33 |
| DC | 34 |
| CS | 35 |
| RST | 36 |
| VCC and BL, GND | 29, 12 |

No recording. Run `display`, then take a photo with all four edges. **Good:** eight bars side by side, white at one
end and black at the other, and `PASS`. If the picture is right and the script says "picture only", the display cannot answer over
this wire. Write that down. It is not a `PASS`.

## 3. Infrared remote

| Receiver | Header pin | Analyser |
| --- | --- | --- |
| OUT | 24 | D0 |
| VCC, GND | 29, 12 | |

Record 500 kHz, 20 M samples, trigger D0 falling. Run `remote` and press five different keys, a second
apart. **Good:** five keys. It has to be a remote that speaks NEC. If nothing comes, try another one.

## 4. CAN

| SN65HVD230 | Header pin | Analyser |
| --- | --- | --- |
| Transmit input (D, TX or CTX) | 17 | D0 |
| Receive output (R, RX or CRX) | 18 | D1 |
| VCC, GND | 29, 12, ground also to the adapter | |
| CANH, CANL | CANH and CANL of the adapter | |

With the power off, measure between CANH and CANL: about 60 Ω. If it is 120 Ω, one end has no resistor: add 120 Ω there.
Start the laptop's side in a second PowerShell window first:

```
py sw/pc/parts_can.py gs_usb 0
```

Record 4 MHz, 20 M samples, trigger D0 falling. Run `can`. **Good:** `20 of 20 frames acknowledged, 20 answered`.
The recording shows more: who pulled the wire low in the acknowledge bit. It has to be the adapter.

## 5. RS-485 with Modbus

| MAX3485 module | Header pin | Analyser |
| --- | --- | --- |
| DI | 15 | D0 |
| RO | 16, and 10 kΩ to pin 29 | D1 |
| EN (DE and /RE) | 5 | D2 |
| VCC, GND | 29, 12, ground also to the adapter | |
| A | A of the adapter, and 330 Ω to pin 29 | |
| B | B of the adapter, and 330 Ω to ground | |

Find the adapter's COM port in the Device Manager. Record 500 kHz, 10 M samples, trigger D1 falling. Run
`modbus`, and when it says so, start this in the second window:

```
py sw/pc/parts_modbus.py COM8
```

**Good:** `30 rounds, 0 wrong` on the laptop, and `PASS`. If nothing answers, exchange A and B.
Some makers name them the other way round.

## What to keep

The folder with the four recordings, the text of every window, a photo of each wiring and of the
display, and the commit (`git rev-parse HEAD`). For the video, film the display coming up and
the remote with the terminal beside it.

## What this does not show

The board is an FPGA, not the manufactured chip. Each part is one piece, tried once at room temperature. The analyser sees
only high and low, no voltages. More parts, with more detail, are in [parts-tests.md](parts-tests.md).
