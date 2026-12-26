# From the pads to the bus

The demo board uses **3.3 V digital I/O**. Tiny Tapeout's
[GPIO guide](https://tinytapeout.com/specs/gpio/#limitations) warns that inputs are **not 5 V
tolerant**. Use level shifting for 5 V signals. This is board wiring
guidance. The guide's pad table describes a different process, so it
cannot establish CMOS5L pad ratings. Use short wires and a shared ground.

## Just wires to a 3.3 V device

| Family | Program pins | Parts | Why | Source |
| --- | --- | --- | --- | --- |
| UART | TX (send) to the other end’s RX (receive) and vice versa | None for logic UART | Both ends drive their own wire at logic levels, unlike an RS-232 port which needs a voltage converter. | usual practice, not checked against a document |
| SPI | MOSI (controller data), SCK (clock), CS (select) in that order on consecutive target pins, plus MISO (reply) | None, use a bidirectional pin (one that can switch between input and output) for target MISO | The controller clocks data on separate wires and the target stops driving MISO when deselected. | usual practice, not checked against a document |
| HDLC | Data and clock per direction, clock immediately after data on RX | None for a clocked logic link | The sender supplies both the bits and the clock that tells the receiver when to read them. | usual practice, not checked against a document |
| JTAG | TDI (data in), TMS (mode), TCK (clock), TDO (data out), named at the target | None for matching levels | The controller drives TDI and the next pin TMS, while the target needs TCK on pin 3 and a bidirectional TDO it can release. | usual practice, not checked against a document |
| HX711 | DOUT input and PD_SCK clock output (6 and 2 in the test) | None with a 3.3 V digital supply | The converter already turns the load cell voltage into bits and signals readiness on DOUT. | HX711 v2.0, Table 3 and Fig. 2 for signals, supply choice is usual practice, not checked against a document |
| ST7789 | Serial data and clock out | None for a 3.3 V display | The program shifts bytes directly while the host handles command/data, select and reset separately. | usual practice, not checked against a document |
| Manchester | One data output or input | None for logic | A change halfway through each bit carries the timing on the data wire. | usual practice, not checked against a document |
| Differential Manchester | One data output or input | None for logic | “Differential” here means reading changes relative to the previous level, so one signal wire suffices. | usual practice, not checked against a document |
| Quadrature | A and B on consecutive inputs | None for an encoder that drives both levels | The program counts steps by watching which of the two signals changes first. | usual practice, not checked against a document |
| PWM | One output | None into a logic input | Pulse width modulation varies the fraction of time the pin is high, which a digital input can read directly. | usual practice, not checked against a document |
| I2S | Data out, bit clock and left/right select on adjacent clock pins | None into a 3.3 V digital audio input | The two clocks tell the receiver which bit and channel it is getting. | usual practice, not checked against a document |

## Finding the pins

The [ETR board](https://github.com/TinyTapeout/tt-demo-pcb/blob/bbf3dd1f771d5aed249b07ddf130b3ddc8261d60/README.md#pmods) has separate input, output
and bidirectional Pmod headers. Tiny Tapeout suggests these assignments
on the **top row of the bidirectional header**. Each row below is an
alternative. The indices refer to signals on the chip.

| Interface | `uio[0]` | `uio[1]` | `uio[2]` | `uio[3]` |
| --- | --- | --- | --- | --- |
| [SPI](https://tinytapeout.com/specs/pinouts/#spi) | CS | MOSI | MISO | SCK |
| [UART](https://tinytapeout.com/specs/pinouts/#uart-optional-hardware-flow-control) | optional CTS | TXD | RXD | optional RTS |
| [I2C](https://tinytapeout.com/specs/pinouts/#i2c-optional-interrupt-and-reset) | optional INT | optional RESET | SCL | SDA |

Check before plugging in a module. Our [SPI target](../sw/mimic/drivers/spi_target.py)
expects MOSI, SCK and CS in that order on consecutive pins. Our
[I2C driver](../sw/mimic/drivers/i2c.py) puts SDA before SCL. Both differ from the suggested row. The
[host SPI connection](architecture.md#the-pin-assignment) uses separate
input and output pins.

Follow [Mimic’s pin map](../info.yaml). General-purpose pin numbers 0–7 are `uio[0..7]`, the pins that can change direction. For 8–15 subtract eight to find the separate input (`ui`) or output (`uo`) connector position. Reserve `ui[0..2]` and `uo[3]` for the host SPI port and check [shared pins](registers.md) if using interrupts or four-line transfers. Pin assignments come from the [drivers](../sw/mimic/drivers/), [programs](../sw/examples/) and [tests](../sw/tests/). Unless fixed in the program, choose the pin numbers when setting it up.

For example, [the transmitter](../README.md#try-it) writes logical 12.
Subtract 8 for output 4, marked `uo_out[4]`. With power off connect that
signal to a compatible 3.3 V receiver input and connect grounds. Check
the header labels, since logical 12 does not mean connector pin 12.

## Lines that need a high level when released

A **pull-up** is a resistor from a wire to its supply, here 3.3 V on the chip side. An **open-drain** output pulls low or disconnects, so the resistor supplies the high level. Count any resistors already on the module. These ranges are starting points for short wires. Too much resistance makes the rise slow, too little draws too much current when low. A **buffer** repeats a logic signal using its own supply to drive the load. A **level shifter** translates voltages between the two sides.

| Family | Program pins | Parts | Why | Source |
| --- | --- | --- | --- | --- |
| I2C | SDA data then SCL clock on the next pin, both bidirectional | 2.2–4.7 kΩ each, check rise time at the chosen speed | [I2C48](program-limits.md) releases both lines from reset and sinks lows. The original Pico controller setup briefly drives both high. | [UM10204](https://www.nxp.com/docs/en/user-guide/UM10204.pdf) §§3.1.1 and 7.1 for wiring and sizing, range is usual practice, not checked against a document |
| 1-Wire | One bidirectional data pin for controller or device | 2.2–4.7 kΩ | The controller and device take turns pulling the same wire low. | usual practice, not checked against a document |
| DHT sensors | One bidirectional data pin, host for DHT11 or sensor for AM2302 (DHT22) | 4.7–10 kΩ, shift if pulled to 5 V | The host releases the line after starting a reading so the sensor can send timed pulses. | usual practice, not checked against a document |
| MDIO | MDC clock out and bidirectional MDIO data | 1.5–2.2 kΩ on MDIO for a compatible 3.3 V interface | The controller releases MDIO for a read. With `open_drain=True` it also releases every transmitted one in Clause 22 and Clause 45. Verify rise time on the board. | IEEE 802.3 Clause 22 for the handover, range is usual practice, not checked against a document |
| PS/2 | Data and clock, consecutive in that order for receive | Bidirectional open-drain shifter for a 5 V keyboard, 2.2–10 kΩ per line on each side to its own supply | Both ends can hold a line low and the keyboard’s high level can exceed 3.3 V. | usual practice, not checked against a document |
| Wiegand | D0 then D1 on adjacent pins | 2.2–10 kΩ each for open-drain lines, shift higher voltages | [WiegandReader](program-limits.md) with `open_drain=True` sinks pulses and releases highs on adjacent bidirectional pads. The default drives highs and still needs open-drain buffers on a shared line. | usual practice, not checked against a document |
| SWD | SWCLK clock and bidirectional SWDIO data, test pins 5 and 4 | Check target pull-up on SWDIO, add 10–100 kΩ if absent, use a direction-controlled buffer for the split input/output variant | The probe and target exchange control of one wire and the buffer’s enable pin disconnects the sender during replies. | usual practice, not checked against a document |
| SD card, bus mode | CLK out, bidirectional CMD and DAT0 or DAT0–3 | 10–100 kΩ each on CMD and DAT0–3 to 3.3 V, including unused data lines | The card and host release command and data lines between transfers. | usual practice, not checked against a document |

## Cable interfaces

A **transceiver** combines a transmitter and receiver that translate between logic pins and the cable. A **differential pair** carries a signal as the voltage difference between two wires. **Termination** is a resistor matched to the cable to absorb reflections. A **series resistor** sits in the signal path.

| Family | Program pins | Parts | Why | Source |
| --- | --- | --- | --- | --- |
| MIDI, five-pin DIN | UART TX and RX at 31,250 bits/s | 3.3 V MIDI output driver with current-limiting resistors, optocoupler (light-isolated receiver) with 3.3 V output | The cable carries current through the receiver’s LED, keeping the instruments’ grounds separate. | usual practice, not checked against a document |
| Modbus RTU over two-wire RS-485 | TX and RX, arrange driver enable separately | 3.3 V RS-485 transceiver with automatic direction or host control, 120 Ω across each cable end for 120 Ω cable | Only the sender may drive the shared differential pair while the other stations listen. | usual practice, not checked against a document |
| DMX512 | One TX or RX pin, bridge adds WS2812 output | 3.3 V RS-485 driver or receiver, 120 Ω across the pair at the far end | The desk drives a differential cable that the last fixture must terminate. | usual practice, not checked against a document |
| CAN, Classical | TXD out and RXD in for all identifier and error modes | High-speed CAN transceiver with 3.3 V logic, 120 Ω across CANH and CANL at each end | A node must read the actual bus while sending because another node can force a dominant bit (one that overrides the other senders). | usual practice, not checked against a document |
| LIN | TX out, RX in | LIN transceiver with 3.3 V logic and bus supply, controller pull-up typically 1–1.1 kΩ through a diode to the battery supply | The single bus wire rises toward battery voltage when all drivers release it. | usual practice, not checked against a document |
| DALI | TX out, RX in | Isolated DALI transceiver and a current-limited DALI bus supply | The lighting pair carries power at about 16 V and a sender signals by pulling it low. | usual practice, not checked against a document |
| USB, low speed | D+ then D− on adjacent bidirectional pins, optional attach output | Device pull-up 1.5 kΩ from D− to 3.3 V, series resistor on each data line (33 Ω on the FPGA), keep 5 V power off pads | The pull-up announces low speed and the series resistors reduce reflections. | USB 2.0 §7.1.5.1 for attachment, [board record](../flow/fpga/de10_standard/README.md) for resistance |
| USB, full speed | D+ and D− on 2 and 3 in the packet test | For a device, 1.5 kΩ from D+ to 3.3 V and series resistors sized for the driver, typically 22–33 Ω each | The opposite pull-up position announces full speed and the faster edges need controlled drive. | USB 2.0 §§7.1.1.1 and 7.1.5.1, resistor range is usual practice, not checked against a document |
| Ethernet, 10BASE-T | TD+ then TD− out and one digital RD input | Line driver and differential receiver for the encoded pulses, isolation transformers and matched 100 Ω pair termination | The cable needs balanced pulses and the program expects the received voltage difference converted to one logic bit. | IEEE 802.3 Clause 14, especially §14.3 |

### Optional 40 MHz oscillator for Ethernet

For 10BASE-T reception and ping, choose a **40 MHz, 3.3 V logic
oscillator** with 50% nominal duty and total frequency error within
±100 ppm (±4 kHz), including temperature and aging. The
[competition FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/#faq) advises a dedicated source for tight accuracy.

The [20 MHz send-only example](first-day.md#8-send-ethernet-packets-to-a-computer)
needs a source of its own for the same accuracy: a **20 MHz** oscillator of
the same kind, within ±2 kHz. Follow the steps below with `clk_hz=20000000`
in step 1, and after step 3 run `eth_demo.run(host)` instead of step 9.
Without it the board's controller makes the clock, and its accuracy has to
be measured at the pin.

On the [ETR revision 3.3 layout](https://github.com/TinyTapeout/tt-demo-pcb/blob/bbf3dd1f771d5aed249b07ddf130b3ddc8261d60/tinytapeout-demo.kicad_pcb#L10-L13),
[J9 pin 3](https://github.com/TinyTapeout/tt-demo-pcb/blob/bbf3dd1f771d5aed249b07ddf130b3ddc8261d60/tinytapeout-demo.kicad_pcb#L24128-L24138)
reaches the project clock through [JP1](https://github.com/TinyTapeout/tt-demo-pcb/blob/bbf3dd1f771d5aed249b07ddf130b3ddc8261d60/tinytapeout-demo.kicad_pcb#L9990-L10009).
Verify the revision and link on your board. Share ground, keep the clock
lead short and use an oscillator whose output can be held high impedance.

1. Leave the external output disabled through power-up and project
   selection. Run `tt, host = tt_demo.connect(clk_hz=40000000)` once.
2. Hold reset with `tt.reset_project(True)`. If
   `tt.manual_project_clock is not None`, [disable its timer](https://github.com/TinyTapeout/tt-micropython-firmware/blob/f2e54ebe45083b6f8ddb3192c042a450c2b8809e/src/ttboard/pins/manual_clock.py#L16-L29)
   with `tt.manual_project_clock.monitoring = False`. Call
   [`tt.clock_project_stop()`](https://github.com/TinyTapeout/tt-micropython-firmware/blob/f2e54ebe45083b6f8ddb3192c042a450c2b8809e/src/ttboard/demoboard.py#L394-L403) to stop PWM
   and [release GPIO16](https://github.com/TinyTapeout/tt-micropython-firmware/blob/f2e54ebe45083b6f8ddb3192c042a450c2b8809e/src/ttboard/pins/pins.py#L279-L285).
3. Confirm the controller has released the line before enabling the
   oscillator. Check the clock at the pin, then run `tt.reset_project(False)`.
   Continue [step 9](first-day.md#9-add-ethernet-reception-and-try-ping)
   at the ID check, using the same host. Import `eth_ping` and **skip the second connect call.**

Disable the external output before reconnecting, selecting a project,
changing modes or rebooting. Those operations can drive the clock again.

## Light, radio, displays and sound

Use a buffer that accepts 3.3 V inputs when driving 5 V devices. Power panels and strips separately from the signal pins.

| Family | Program pins | Parts | Why | Source |
| --- | --- | --- | --- | --- |
| RC5 infrared | One burst output and one receiver input | Transistor driver, infrared LED and current-limiting resistor for TX, 3.3 V 36 kHz receiver module for RX | The transistor supplies the LED current and the module turns bursts of light into low pulses. | usual practice, not checked against a document |
| NEC infrared | One LED output and one receiver input | Transistor driver, infrared LED and current-limiting resistor for TX, 3.3 V 38 kHz receiver module for RX | The program generates the rapid flashes but expects the receiver to report only the duration of each burst as a low pulse. | usual practice, not checked against a document |
| EM4100 | One modulation output | Tuned coil and capacitor with a transistor switching a load across the coil | The reader detects changes in the load on its magnetic field and the pin supplies only the switch timing. | usual practice, not checked against a document |
| WS2812 | One data output per strip, consecutive for parallel strips | 5 V logic buffer for 5 V strips, 220–470 Ω in series near each first LED | A 3.3 V high may be too low for the first LED and the resistor damps ringing on the wire. | usual practice, not checked against a document |
| APA102 | Data and clock out | Shift both signals up for a 5 V strip that requires 5 V logic | The strip must recognize a high on both the data wire and the clock. | usual practice, not checked against a document |
| HUB75 | Six colour bits, clock, row A–E, latch and output enable | 5 V buffers for a 5 V panel, one possible layout is rows 0–4, colours 5–10, clock 12, latch 13 and enable 14 | The panel takes two pixels per clock and the model’s row pins 8–12 overlap host output 11. | usual practice, not checked against a document |
| ST7920 | Seven consecutive outputs DB4–7, RS (register select), E (enable), XRESET | Tie PSB high for parallel mode and R/W low for writes, shift all seven for a 5 V logic display | Fixing the direction lets the chip send four bits at a time without the display driving the pins back. | usual practice, not checked against a document |
| VGA | Pixel bits for red, green and blue, horizontal and vertical sync, timing program also emits a clock and third control bit | Weighted resistors per colour to give 0–0.7 V into the monitor’s 75 Ω inputs, reduce the 16-bit pixel output to fit the available pins | The monitor measures analog colour voltages while the program emits digital bits. | usual practice, not checked against a document |
| S/PDIF | One encoded output | For coaxial cable, a 75 Ω line driver or divider and pulse transformer, about 0.5 V peak-to-peak into 75 Ω, or an optical transmitter for fibre | The receiver expects a small voltage swing on coax or pulses of light on fibre. | usual practice, not checked against a document |
| PWM audio | One pulse output per channel for either program | Resistor and capacitor as a low-pass filter, then an amplifier for a speaker | The filter averages the pulses into an audio voltage and the amplifier supplies the load current. | usual practice, not checked against a document |

## What actually ran on a board

These are field-programmable gate array (FPGA) results from the [DE10-Standard log](../flow/fpga/de10_standard/README.md) and [verification record](verification.md#on-real-hardware). These runs used no Tiny Tapeout silicon. The [protocol list](protocols.md) distinguishes tests of signals from comparisons of program execution alone, as for PWM audio, SD and VGA.

- [The peer demo](../sw/board/peer_demo.py) wired pins 0/1 directly to a Pico’s UART and 4/5 to its I2C controller. The December 11 record lists two 2.2 kΩ pull-ups. On December 13 a strip marked 2.2 kΩ turned out to contain **220 Ω** parts, including that afternoon’s I2C pair. Do not copy that value.
- [The loopback demo](../sw/board/talk_demo.py) fed the FPGA’s own outputs back to its inputs for SPI (0–3), DMX512 (4) and DALI (5). No external lighting transceivers were tested. The separate host SPI connection used a Pico.
- [Low-speed USB](../sw/board/usb_demo.py) used D+/D− on 2/3 and pin 6 to switch a 1.5 kΩ pull-up made from three 1 kΩ resistors. The first run had no series resistors. A later run used 33 Ω in each line and a powered hub. Neither run establishes that these pads meet USB electrical limits.
- [Ethernet](../sw/board/eth_ping.py) used an RJ45 breakout and a two-metre cable to an ASIX AX88179 USB Ethernet adapter. Pins 4/5 drove the pair through about 47 Ω each. The receive pair had 100 Ω across it, a 2.2 kΩ and 1 kΩ divider with 100 nF to set the resting voltage, and 330 Ω in series to pin 6. The FPGA end had no transformer. This experiment relied on the FPGA input protection and switching voltage. Do not use that receive circuit on the demo board.
