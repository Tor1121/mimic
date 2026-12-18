# Protocol candidates, December 17, 2026

Starting at `e8f5b9d` with the chip frozen. These are choices made here.
All entries in [round one](../../docs/held-out.md), [round two](../../docs/held-out-2.md)
and [round three](../../docs/held-out-3.md) are excluded, including partial and void
entries. Existing families in [the catalogue](../../docs/protocols.md)
are also excluded. A different role or part number alone earns no row.

Decoder IDs come from the [inventory](../../verif/heldout/decoders-71f4514.tsv)
at libsigrokdecode `71f451443029322d57376214c330b518efd84f88`.
A dash means no dedicated decoder. A linked document opened here.
“Unavailable” means no readable copy in hand for this plan. Hardware notes
apply to the proposed digital role. Unless a risk is listed I see no extra
on-chip hardware requirement. Expect external peers, suitable logic levels
and pull-ups for open-drain signals. Recheck scope and family overlap
before promoting any reserve, even with a decoder.

## Wire protocols

New signalling on the pads. None has a dedicated decoder left in this
inventory that I would use for the first batch.

| Candidate | Pinned decoder | Defining document and access | Hardware or scope |
| --- | --- | --- | --- |
| DShot | – | [Betaflight DShot development guide](https://betaflight.com/docs/development/API/Dshot) | Digital ESC input. Check pulse resolution and checksum |
| NMRA DCC | – | NMRA S-9.1 and S-9.2 (unavailable) | Needs a track power bridge beyond the logic output |
| TLC5940 | – | [TI TLC5940 grayscale data and timing](https://www.ti.com/lit/ds/symlink/tlc5940.pdf) | Separate grayscale clock, latch and blanking need coordination |
| PDM microphone | – | [ST MP34DT06J timing](https://www.st.com/resource/en/datasheet/mp34dt06j.pdf) | Clock and data fit. Host can decimate |
| Parallel load shift chain | – | [TI SN74HC165 timing](https://www.ti.com/lit/ds/symlink/sn74hc165.pdf) | Load and inhibit in addition to clock and data |
| I3C SDR | – | MIPI I3C Basic (unavailable) | Push-pull to open-drain handoff and turnaround need measurement |
| BiSS C | – | BiSS C protocol description (unavailable) | Differential drivers for a cable, check timeout and CRC |
| MIPI DSI D-PHY | – | MIPI D-PHY specification (unavailable) | Missing high-speed differential PHY and likely too fast |
| PSRAM HyperBus | – | HyperBus Specification (unavailable) | Bidirectional pad count and DDR timing look prohibitive |

## Device protocols

The first 15 are my highest-confidence choices. Each has a readable
device specification, a named decoder above the transport and
a transaction with no tight response deadline. Six use I2C and
nine use SPI. A peer can supply ACK or ready levels. The device-specific
commands or replies must come from the chip. For each, read the pins against the
document, reject a damaged capture, check device-level annotations from
the pinned decoder and require cycle-by-cycle Verilog replay. Report any
miss without replacing it or counting it.

### Selected for this batch

| Candidate | Bus | Pinned decoder | Defining document and access | Hardware or scope |
| --- | --- | --- | --- | --- |
| DS1307 | I2C | ds1307 | [DS1307 timekeeper registers](https://github.com/libdriver/ds1307/blob/193cb2a9179ce67e058016fa04d20a0ef883aee6/datasheet/ds1307_datasheet.pdf) | Clock and calendar write, check 5 V interfacing on a board |
| LM75A | I2C | lm75 | [TI LM75A temperature register](https://www.ti.com/lit/ds/symlink/lm75a.pdf) | Chip as target, half-degree temperature replies |
| M24C02 | I2C | eeprom24xx | [ST M24C02-W byte and page write](https://www.st.com/resource/en/datasheet/m24c02-w.pdf) | Keep writes within a page |
| PCA9571 | I2C | pca9571 | [NXP PCA9571 port write](https://www.nxp.com/docs/en/data-sheet/PCA9571.pdf) | Direct output byte |
| TCA6408A | I2C | tca6408a | [TI TCA6408A register map](https://www.ti.com/lit/ds/symlink/tca6408a.pdf) | Output and direction registers |
| MCP23017 | I2C | mcp230xx | [MCP23017/MCP23S17 register map](https://raw.githubusercontent.com/mcauser/micropython-mcp23017/1c38dc2067629cf7e8905979868ee1d8131622c2/docs/mcp23017.pdf) | Two banks of eight ports in reset addressing mode |
| MAX7219 | SPI | max72xx | [MAX7219/MAX7221 serial format](https://github.com/libdriver/max7219/blob/56db66a8358fba4f00f712af1a80597ac9728612/datasheet/max7219_datasheet.pdf) | Load strobe and digit data, check level shifting |
| ADXL345 | SPI | adxl345 | [ADXL345 serial communications and register map](https://github.com/libdriver/adxl345/blob/b15a8985259b608a57cd6e7d1eb994805a85a062/datasheet/adxl345_datasheet.pdf) | Idle-high clock, measurement configuration |
| CC1101 | SPI | cc1101 | [TI CC1101 configuration interface](https://www.ti.com/lit/ds/symlink/cc1101.pdf) | Assume ready radio, no RF |
| nRF24L01+ | SPI | nrf24l01 | [nRF24L01+ Product Specification, SPI commands](https://raw.githubusercontent.com/nRF24/RF24/master/datasheets/nRF24L01P_datasheet_v1.pdf) | Standby register writes, no RF |
| nRF905 | SPI | nrf905 | [nRF905 Product Specification, SPI programming](https://github.com/libdriver/nrf905/blob/3655572918c3fc5d7e974269b587ffd0656b452c/datasheet/nrf905_datasheet.pdf) | Standby address and payload, no RF |
| ENC28J60 | SPI | enc28j60 | [ENC28J60 SPI instruction set](https://raw.githubusercontent.com/SeeedDocument/MT3620_Ethernet_Shield_v1.0/master/res/ENC28J60.pdf) | Control and buffer commands, no Ethernet PHY |
| ST25R3916 | SPI | st25r39xx_spi | [ST DS12484 SPI operation](https://www.st.com/resource/en/datasheet/st25r3916.pdf) | Falling-edge sample, FIFO loading only, no NFC field |
| W25Q80DV | SPI | spiflash | [W25Q80DV instruction set](https://github.com/libdriver/w25qxx/blob/3038ace3b0fa582f775c0ccf09f9a3a37c383593/datasheet/w25q80_datasheet.pdf) | Write enable and page program, no busy polling |
| WS2801 | SPI | rgb_led_spi | [WS2801 gray scale data format](https://raw.githubusercontent.com/espruino/EspruinoDocs/95cba876c7a726dc54cd0cc98d8d5c277631eeb3/datasheets/WS2801.pdf) | 24-bit RGB, keep clock low over 500 µs to latch |

### Reserves

| Candidate | Bus | Pinned decoder | Defining document and access | Hardware or scope |
| --- | --- | --- | --- | --- |
| AVR ISP | SPI | avr_isp | [ATmega328P serial programming](https://raw.githubusercontent.com/Doufless1/Microcontrollers/381490181b82c6320c0ac9094bb3f51f122956a8/atmega328p.pdf) | Reset and clock constraints, model the target reply |
| PCF8563 | I2C | rtc8564 (compatible fields) | [NXP PCF8563 register table](https://www.nxp.com/docs/en/data-sheet/PCF8563.pdf) | Check decoder compatibility and overlap with DS1307 |
| MLX90614 | I2C | mlx90614 | [MLX90614 SMBus protocol](https://github.com/libdriver/mlx90614/blob/e84167bf30f3018fa121cad7b09ef840fd6a6177/datasheet/mlx90614_datasheet.pdf) | PEC calculation, check decoder read direction |
| DS28EA00 | 1-Wire | ds28ea00 | DS28EA00 data sheet (unavailable) | Use external supply to avoid strong pull-up |
| DS2408 | 1-Wire | ds2408 | DS2408 data sheet (unavailable) | Model channel-access handshake |
| DS2433 | 1-Wire | ds243x | DS2433 data sheet (unavailable) | Scratchpad access, check programming current |
| AD5626 | SPI | ad5626 | AD5626 data sheet (unavailable) | External LDAC, no analog output on chip |
| AD7908 | SPI | ad79x0 | AD7908/AD7918/AD7928 data sheet (unavailable) | Conversion data needs a peer |
| ADE7758 | SPI | ade77xx | ADE7758 data sheet (unavailable) | Isolate any mains-connected meter |
| ADF4351 | SPI | adf435x | ADF4351 register map (unavailable) | Latch enable, RF synthesis is external |
| ADNS-5020 | SPI | adns5020 | ADNS-5020-EN data sheet (unavailable) | Check SDIO turnaround |
| LTC2420 | SPI | ltc242x | LTC2420 data sheet (unavailable) | Check ready wait and chip-driven data role |
| LTC2607 | I2C | ltc26x7 | LTC2607/2617/2627 data sheet (unavailable) | Digital DAC commands only |
| MRF24J40 | SPI | mrf24j40 | MRF24J40 data sheet (unavailable) | Short and long addresses, no RF |
| RFM12 | SPI | rfm12 | RFM12 transceiver data sheet (unavailable) | Command words only, no RF |
| X2444 | SPI | x2444m | X2444M/P data sheet (unavailable) | Check bit order and select polarity |
| MXC6225XU | I2C | mxc6225xu | MXC6225XU data sheet (unavailable) | Model accelerometer data |
| Nunchuk | I2C | nunchuk | WiiBrew extension controller protocol (unavailable) | Check initialization delays |
| EDID | I2C | edid | VESA E-EDID standard (unavailable) | Stream a full block with checksum |
| ATSHA204A | I2C | atsha204a | ATSHA204A data sheet (unavailable) | Wake pulse and CRC, command framing only |
| PAN1321 | UART | pan1321 | PAN1321 command reference (unavailable) | Check flow control |
| Amulet ASCII | UART | amulet_ascii | Amulet ASCII protocol reference (unavailable) | Serial commands |
| STM32 JTAG-DP | JTAG | jtag_stm32 | STM32F1 RM0008 debug section (unavailable) | Model chained TAPs |
| EJTAG | JTAG | jtag_ejtag | MIPS EJTAG specification (unavailable) | Check instruction widths and TAP reset |
| XFP | I2C | xfp | INF-8077i management interface (unavailable) | Memory page selection |
| CFP | MDIO | cfp | CFP MSA management interface (unavailable) | Needs Clause 45 transactions |
| NES pad | SPI | nes_gamepad | NESdev standard controller protocol (unavailable) | Check latch timing and voltage |
| ADS1115 | I2C | – | [TI ADS1115](https://www.ti.com/lit/ds/symlink/ads1115.pdf) | Single-shot configuration |
| PCA9685 | I2C | – | [NXP PCA9685](https://www.nxp.com/docs/en/data-sheet/PCA9685.pdf) | PWM registers only |
| MFRC522 | SPI | – | [NXP MFRC522](https://www.nxp.com/docs/en/data-sheet/MFRC522.pdf) | FIFO commands, no RF |
| DAC8562 | SPI | – | [TI DAC8562](https://www.ti.com/lit/ds/symlink/dac8562.pdf) | SYNC and LDAC control |
| INA219 | I2C | – | [TI INA219](https://www.ti.com/lit/ds/symlink/ina219.pdf) | Calibration arithmetic on host |
| TMP117 | I2C | – | [TI TMP117](https://www.ti.com/lit/ds/symlink/tmp117.pdf) | Check alert configuration |
| ADS7846 | SPI | – | [TI ADS7846](https://www.ti.com/lit/ds/symlink/ads7846.pdf) | Check conversion timing |
| PCA9548A | I2C | – | [NXP PCA9548A](https://www.nxp.com/docs/en/data-sheet/PCA9548A.pdf) | Switch takes effect on STOP |
| LIS3DH | SPI | – | [ST LIS3DH](https://www.st.com/resource/en/datasheet/lis3dh.pdf) | Check multiple register access |
| LPS22HB | I2C | – | [ST LPS22HB](https://www.st.com/resource/en/datasheet/lps22hb.pdf) | Model pressure samples |
| TMP107 | UART | – | [TI TMP107 SMAART Wire](https://www.ti.com/lit/ds/symlink/tmp107.pdf) | Single-line turnaround |
| HDC1080 | I2C | – | [TI HDC1080](https://www.ti.com/lit/ds/symlink/hdc1080.pdf) | Wait for conversion |
| DAC7571 | I2C | – | [TI DAC7571](https://www.ti.com/lit/ds/symlink/dac7571.pdf) | Host packs power mode and code |
| LP5012 | I2C | – | [TI LP5012](https://www.ti.com/lit/ds/symlink/lp5012.pdf) | LED bank configuration |
| LSM6DSL | SPI | – | [ST LSM6DSL](https://www.st.com/resource/en/datasheet/lsm6dsl.pdf) | Model IMU FIFO |
| ADS1299 | SPI | – | [TI ADS1299](https://www.ti.com/lit/ds/symlink/ads1299.pdf) | Check DRDY latency and sustained rate |
