# DE10-Standard and Pico W · 48 MHz bench session

**Planned run.** Quartus is unavailable here. No hardware results yet.
Build [revision `de10_mimic_48`](../flow/fpga/de10_standard/README.md#48-mhz-bench-revision) and check timing.
Verify header orientation and supplies with a meter. Power down to wire,
then load the SOF after each power-up. Leave the experiment USB plug out until run 3.
Use short 3.3 V leads, two grounds and separate SCK and CS from data and each other.

| Run | Pico W GP (physical pin) | DE10 GPIO[index] (header pin) | Part or signal |
| --- | --- | --- | --- |
| All | GP17 (22), GP18 (24) | GPIO[0] (1), GPIO[1] (2) | SPI0 CS active low, SCK |
| All | GP19 (25), GP16 (21) | GPIO[2] (3), GPIO[3] (4) | MOSI, MISO |
| All | GND (23, 28) | GND (12, 30) | Common ground including probes and parts |
| 1 | — | GPIO[29] (34), GPIO[28] (33) | Marker, watchdog output. Probes only |
| 2 | GP4 (6) | GPIO[10] (13), pad 0 | DS18B20 DQ, 4.7 kΩ to 3.3 V. VDD to 3.3 V, GND to ground |
| 2 | GP6 (9), GP7 (10) | GPIO[14] (17), GPIO[15] (18) | Pico I2C1 SDA, SCL. Each needs 2.2 kΩ to 3.3 V |
| 3 | — | **GPIO[13] (16), pad 3** | **USB D+**, 33 Ω series near FPGA, 1.5 kΩ pull-up to 3.3 V on cable side |
| 3 | — | GPIO[12] (15), pad 2 | USB D−, 33 Ω series near FPGA. Plug GND to GND, leave VBUS disconnected |
| 3 | — | SW9 up selects SW0–4 on pads 11–15 | HID keys A–E. Start with all five down |

Use header pin 29 for 3.3 V. Avoid pin 11 (5 V). Follow [step 2](../flow/fpga/de10_standard/README.md#step-2-the-pico-and-the-self-test)
for Pico W MicroPython and library files. From `sw/` also run
`mpremote cp board/experiment_demo.py board/parts_demo.py board/keyboard_demo.py :`.
At the REPL use `import pico_fpga` then `h = pico_fpga.connect(spi_hz=1000000, clk_hz=48000000)`.
Import each demo before its call. Save the entire console including the leading
`sha256 <16 hex digits> <file>` lines omitted below. Record commit, wiring and clock in `#` lines
as in the [witness records](../flow/fpga/de10_standard/witness/README.md).

## 1. `experiment_demo.run(h)` with SPI alone

The 1,024-sample ring wraps before the trigger. Indices start at zero.

```text
history: trigger index 982, 4 marker samples before, 41 samples after: correct
watchdog: 37 stalled ticks, flag 1: correct
peek: 89abcdef 89abcdef 89abcdef, levels 1 1 0: correct
wide TX: 89abcdef 01234567 80000001: correct
CRC-24: fedcba -> 7979bd, abcdef -> 1f23b8: correct
True
```

## 2. `parts_demo.run(h)` with both buses

The Pico searches for Mimic and one powered DS18B20. The second ROM varies with the sensor
(family 0x28, six serial bytes, valid Dallas CRC). The Pico then reads address 0x42 at 100 kHz.

```text
1-Wire (Mimic + DS18B20): 01ab5634120000d3 28efbeadde000027, commands f0 f0: correct
Pico I2C stretch 0x42: read 53, TX stall 1, STOP 1: correct
True
```

## 3. `keyboard_demo.run(h)` with a short USB pair

Plug into a powered hub **after** the waiting line. Look for **Keys**, 1209:0001
(test IDs), full speed (12 Mbit/s). In a blank editor raise SW0, SW2 and SW4, then lower them.
Unplug before Ctrl-C. This model example uses address 37 and simultaneous changes.
Request order, resets, address and intermediate switch masks vary. Report lines show sampled
keys in hex. Check reception on the computer too. Interrupt IN 1 has no lost-ACK retry.

```text
waiting for the computer
bus reset
request 80 06 00 01 00 00 08 00 address 0
request 00 05 25 00 00 00 00 00 address 0
request 80 06 00 01 00 00 12 00 address 37
request 80 06 00 02 00 00 22 00 address 37
request 00 09 01 00 00 00 00 00 address 37
configuration 1 address 37
switches 00 report 00 00 00 00 00 00 00 00
request 81 06 00 22 00 00 1b 00 address 37
switches 15 report 00 00 04 06 08 00 00 00
switches 00 report 00 00 00 00 00 00 00 00
```

## Eight-channel logic analyser

Keep CH0–3 on CS, SCK, MOSI, MISO (SPI mode 0, MSB first). Save a trace per run.

| Run | CH4–7 in order | Trigger and check |
| --- | --- | --- |
| 1 | Marker, watchdog, spare, spare | Marker rising at ≥24 MS/s. Expect 0.42 µs then 3.96 µs high on the next line (SET plus 37 ticks). Decode SPI for the other checks. |
| 2 | DQ, SDA, SCL, spare | DQ falling at ≥10 MS/s. Capture two resets, presence and F0 searches. Rearm on I2C START and find SCL low for about 21 µs after the address ACK, then 0x53, NACK, STOP. |
| 3 | D+, D−, spare, spare | Trigger on reset (both low). Look for D+ high at idle, SETUP, descriptors and IN 1. At 24 MS/s check activity only. Use ≥100 MS/s and short low-capacitance probes for decoding. |
