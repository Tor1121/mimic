# Check a DE10-Standard capture

Use the [board setup and header table](../../flow/fpga/de10_standard/README.md#the-header)
to check pin 1 and ground first. Power down to attach short leads. Connect
the analyser ground to header pin **12 or 30** and use 3.3 V logic inputs.
Leave the analyser's supply lead off. Pin 11 carries 5 V. Chip pads 0–7
are header pins 13–20. The examples below reuse pins, so wire one at a time.

| Signal to record | Physical header pins in probe order D0, D1, … | Checker options |
| --- | --- | --- |
| UART from `la_demo` at a 24 MHz FPGA clock | 17 (pad 4) | `--protocol uart --channels D0 --rate 375000` |
| UART from `peer_demo` | 13 (chip TX) or 14 (Pico TX) | `--protocol uart --channels D0 --rate 115200` |
| I2C from `peer_demo` | 18 SCL, 17 SDA, with the demo's pull-ups | `--protocol i2c --channels D0,D1 --rate 400000` |
| Pico host SPI, mode 0 | 2 clock, 3 MOSI, 1 select, 4 MISO | `--protocol spi --channels clk=D0,mosi=D1,cs=D2` |
| SPI from `talk_demo` at a 24 MHz FPGA clock | 14 clock, 13 MOSI, 15 select, 16 MISO | `--protocol spi --channels clk=D0,mosi=D1,cs=D2 --rate 1500000` |
| CAN with RXD on pad 5 | 18 (transceiver's logic output) | `--protocol can --channels D0` |
| Standard 1-Wire with data on pad 3 | 16 (pulled up to 3.3 V) | `--protocol 1-wire --channels D0` |
| DMX512 from `talk_demo` | 17 (pad 4) | `--protocol dmx512 --channels D0` |

CAN and 1-Wire pin assignments are examples. Check the loaded program.
Probe the logic side of transceivers only. For SPI replies use `miso=D3`
in place of `mosi=D1`. Select one direction and one speed per run.

## Record and check

1. In PulseView select the analyser (often `fx2lafw`), **24 MHz**, and
   **1 M samples** (about 42 ms). Keep the channel names or give them
   distinct labels. Trigger on a falling edge of TX, SDA, select or the
   data line, with about 10% pre-trigger. Include idle on both sides of
   the entire transfer. Increase the sample count for longer runs.
2. For a first capture, follow step 2 of the board setup. Arm PulseView,
   run `import la_demo` then `la_demo.run(host)` on the Pico and save the
   external recording as a sigrok session (`uart.sr`). At 24 MHz the program
   uses 64 clocks per UART bit and sends `Hi Mimic`.
3. Install `sigrok-cli` (Debian/Ubuntu package of the same name). From the
   repository root run

   ```sh
   python3 verif/board/check_capture.py uart.sr --protocol uart --channels D0 \
       --rate 375000 --expect '48 69 20 4D 69 6D 69 63'
   ```

Use the saved probe labels or zero-based channel numbers. Labels take
precedence. Defaults are UART 115200 baud (8N1), CAN 1 Mbit/s, I2C 100 kHz
and SPI 1 MHz (8 bits, MSB first, active-low select optional). Set `--rate`
to the actual speed. For I2C and SPI it sets the sampling check only.
The checker requires four samples per bit or clock, eight for CAN, and
1 MHz for standard 1-Wire. At 24 MHz it cannot judge 10 Mbit/s Ethernet
or 12 Mbit/s USB, or measure voltage or edge shape.

`--expect` compares all decoded bytes in order. I2C and CAN include only
data bytes. Inspect the printed addresses, identifiers and ACKs separately.
1-Wire includes the ROM command and any ROM bytes in wire order. DMX512
includes each start code and its slots. The checker uses sigrok's DMX512
decoder for the first header and its UART decoder for consecutive slots.
Exit 0 means an exact byte match, 1 a mismatch or inspection without
`--expect`, and 2 an input or decoder error.

## Keep the evidence

Under [witness/](../../flow/fpga/de10_standard/witness/README.md), keep
the original session and unedited checker output together, for example
`captures/YYYY-MM-DD-uart.sr` and `captures/YYYY-MM-DD-uart.txt`.
The checker prints the session's SHA-256. Prefix notes with `#` and include
the date, wiring, FPGA and software commits, clock, PulseView settings,
`sigrok-cli --version`, exact command, source of the expected bytes and
exit status. Keep failed runs too. List the pair in the witness index when
adding it and add a replay test. Keep model-generated sessions out of the
board records.
