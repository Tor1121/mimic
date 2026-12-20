# Wire screening and device-side plan, December 17, 2026

Follow-up to the [candidate list](protocol-candidates-2026-12-17.md).
These choices are ours, unlike the held-out rounds. Keep the chip frozen.

## Wire decisions first

Checked the [pinned inventory](../../verif/heldout/decoders-71f4514.tsv)
and decoder sources at libsigrokdecode 71f4514. None of the nine has a
decoder that judges the protocol. Stop at this gate for each. No pin,
damage or replay claims for these nine. The original plan records the
documents, access and hardware risks.

| Wire candidate | Reason for deferral at this pin |
| --- | --- |
| DShot | PWM can measure duty but cannot check the ESC frame or checksum. |
| NMRA DCC | No DCC packet decoder for the preamble, track bits and error byte. A track also needs a power bridge. |
| TLC5940 | SPI cannot judge 12-bit channel packing with XLAT, BLANK and GSCLK. |
| PDM microphone | No PDM decoder for the edge-selected density stream. |
| Parallel load shift chain | Neither parallel sampling nor SPI interprets the SN74HC165 load and inhibit controls. |
| I3C SDR | I2C cannot judge SDR turnaround or the T bit. |
| BiSS C | No decoder for the acknowledgement, position and CRC. |
| MIPI DSI D-PHY | The inventory's dsi is for lighting ballasts. The high-speed differential PHY is also missing. |
| PSRAM HyperBus | No HyperBus decoder for command/address, RWDS and DDR data. Eight bidirectional data pads leave no bidirectional strobe. |

## Device trials

Require a real device-level reading of **the chip's reply** from the pinned
stack, protocol checks on the resolved pads, rejection of a changed reply
bit and identical model and Verilog traces. Use a separate simulated
controller. Write, end the transfer and read the same location. For the
read-only display block select the offset and read the complete block.
Use the store for data and host service where needed. No new hardware
for the digital transactions. Do not claim timekeeping, programming
physics, RF, sensing or a physical display.

Four candidates from the reserves have both a readable specification and
a decoder with reply fields. The first two documents are linked in the
original plan. The other two became accessible through mirrors.

| Candidate | Pin | Defining document checked here | Scope |
| --- | --- | --- | --- |
| PCF8563 | rtc8564 | NXP PCF8563 register map | Compatible calendar fields from 02h, including VL, weekday order and century bit |
| EDID | edid | [VESA E-EDID A2](https://raw.githubusercontent.com/glenwing/glenwing.github.io/master/docs/VESA-EEDID-A2.pdf) | I2C display data, base block 1.4 and checksum |
| MRF24J40 | mrf24j40 | [MRF24J40 data sheet](https://raw.githubusercontent.com/UBC-Thunderbots/Electrical/deba64316738e9ee6eb32e8517e28fd6ebd19bdc/datasheets/ics/Radios/MRF24J40/MRF24J40.pdf) | SPI short register access, PAN ID |
| AVR ISP | avr_isp | ATmega328P table 27-19 | SPI programming session, flash page zero, low and high bytes |

Also try eleven roles on already counted command sets, using the
[original specifications and decoder IDs](protocol-candidates-2026-12-17.md).
I2C covers M24C02 memory, DS1307 calendar, TCA6408A and MCP23017 port
registers. SPI covers W25Q80DV flash and registers on ADXL345, CC1101,
nRF24L01+, nRF905, ENC28J60 and ST25R3916. Adding a role earns no
additional protocol. Publish any misses separately.
