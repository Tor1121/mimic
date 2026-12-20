# Seven wire trials and fifteen device trials, December 17, 2026

Follow the [original pool](protocol-candidates-2026-12-17.md) and
[previous decisions](protocol-targets-2026-12-17.md). We chose these
protocols here, unlike the held-out rounds. Keep the chip and existing
tests unchanged. Commit the selection before writing the programs.
A link means the document or code was readable for this review.

## Wire review

Use the December 15 standard. Read the pads against the specification,
reject a damaged transfer and replay against Verilog. None of these has
a matching outside decoder in the [pinned inventory](../../verif/heldout/decoders-71f4514.tsv).
Keep the outside-decoder tally separate.

| Candidate | Outside decoder | Source and access | Scope and hardware |
| --- | --- | --- | --- |
| DShot | None | [Betaflight DShot](https://betaflight.com/docs/development/API/Dshot) | DShot300 throttle and checksum, digital output only |
| NMRA DCC | None | [S-9.1 (2020) and S-9.2 (2004), English transcriptions](https://github.com/kakkun61/nmra-ja/tree/b9630b4182d83d0771851d203a04555ddc3893b9/content) | Baseline speed packet at logic level, external track bridge required |
| TLC5940 | None | [TI TLC5940 timing and grayscale operation](https://www.ti.com/lit/ds/symlink/tlc5940.pdf) | SIN, shift and latch, blank and grayscale clocks, mode tied low |
| PDM microphone | None | [ST MP34DT06J table 4 and figure 2](https://www.st.com/resource/en/datasheet/mp34dt06j.pdf) | Receive a running microphone's selected half-cycle, no acoustic test |
| Parallel load shift chain | None | [TI SN74HC165 function and timing](https://www.ti.com/lit/ds/symlink/sn74hc165.pdf) | Clock, inhibit and parallel load, receive serial output |
| I3C SDR | None | [MIPI I3C Basic v1.2 §§4.3.7 and 4.3.11](https://raw.githubusercontent.com/mbits-mirafra/i3c_avip/1b0637b2cf63a419ee3c9af088cbeb53b22aeff8/rtl_dev/doc/MIPI-I3C-Basic-Specification-v1-2-public-edition.pdf) | Pure bus, broadcast RSTDAA, open drain to push-pull, ideal pull-up |
| BiSS C | None | [BiSS C protocol](https://raw.githubusercontent.com/Hello-FPGA/BISS-C/d3b254576f99a641def052edb7d44e918a7bb451/doc/BiSS_C_protocol.pdf) and [RESOLUTE unidirectional profile](https://raw.githubusercontent.com/Hello-FPGA/BISS-C/d3b254576f99a641def052edb7d44e918a7bb451/doc/L-9709-9005-03-F_Data_sheet_BiSS_%28unidirectional%29_RESOLUTE_en%281%29.pdf) | Encoder response at logic levels, external differential drivers |
| MIPI DSI D-PHY | None | MIPI D-PHY specification unavailable | Skip. Also lacks a high-speed differential PHY |
| PSRAM HyperBus | None | [S27KL0641 HyperRAM interface](https://raw.githubusercontent.com/Wren6991/HyperRam/fd5b310b4c2e1f42829606cb05860250d291143e/s27kl0641_datasheet.pdf) | Skip. DQ0..7 plus RWDS need nine bidirectional pads, the chip has eight |

## Device selection

Use the pinned upper decoder in addition to the wire checks. Require
the decoder to read a field the chip drives. Prefer the device role,
including readback of writable state from the store. The three input-only
command interfaces have no payload reply for a decoder to judge, so
exercise their controller side. Test restricted operations only. Where
vendor PDFs were unavailable, the linked independent driver defines the
specific interoperable subset checked here. Do not infer other operations
or electrical limits from it.

| Candidate | Bus | Decoder | Source and access | Digital scope and risk |
| --- | --- | --- | --- | --- |
| DS28EA00 | 1-Wire | ds28ea00 | [DS28EA00 data sheet](https://raw.githubusercontent.com/mortonkopf/OneWire_DS28EA00/a936e8e1491da9ab07c78288054a3003e0068487/DS28EA00_datasheet.pdf) | Scratchpad, external power, no conversion |
| DS2408 | 1-Wire | ds2408 | [DS2408 data sheet](https://raw.githubusercontent.com/printfChins/DS2408_Driver/df07b6379d38cc02ff11b87ee626633b8ae6c866/Example/DS2408_Project/STM32F103C8T6/datasheet/ds2408.pdf) | Conditional search registers, no loads |
| DS2433 | 1-Wire | ds243x | [Linux w1_ds2433 scratchpad verification](https://raw.githubusercontent.com/torvalds/linux/v6.12/drivers/w1/slaves/w1_ds2433.c) | Scratchpad, no programming voltage |
| ADE7758 | SPI | ade77xx | [ADE7758 data sheet](https://raw.githubusercontent.com/maassikll/ADE7758/327f0e8bf47f2da65c3d1813d6ca8e20ca07a4bc/documentation/ade7758.pdf) | Register access, no mains connection |
| ADNS-5020 | SPI | adns5020 | [ADNS-5020-EN data sheet](https://raw.githubusercontent.com/SebastiaanVanspauwen/ADNS5020/bd727361fe5252dd85d7e09145b0393cb03bae50/datasheet.pdf) | Bidirectional SDIO, check turnaround |
| X2444 | SPI | x2444m | [MAME X2444 NOVRAM command table](https://raw.githubusercontent.com/mamedev/mame/mame0280/src/devices/machine/eepromser.cpp) | Active-high select, RAM only |
| RFM12 | SPI | rfm12 | [RFM12B command definitions](https://raw.githubusercontent.com/LowPowerLab/RFM12B/b1ff98905c1a142702c9b1f4665f719392274dba/RFM12B.h) and [FIFO access](https://raw.githubusercontent.com/LowPowerLab/RFM12B/b1ff98905c1a142702c9b1f4665f719392274dba/RFM12B.cpp) | Receive FIFO with synthetic input, no RF |
| Nunchuk | I2C | nunchuk | [CircuitPython extension driver](https://raw.githubusercontent.com/adafruit/Adafruit_CircuitPython_Nunchuk/6f0d9cd4f8954200eb861fe1c6919caf18002221/adafruit_nunchuk.py) | Six-byte sample, no motion sensor |
| ATSHA204A | I2C | atsha204a | [ATSHA204A data sheet](https://raw.githubusercontent.com/turris-cz/libatsha204/9577112eeea13e7724e17a4a8be80cceb8d5e56f/devdoc/Atmel-8885-CryptoAuth-ATSHA204A-Datasheet.pdf) | Device revision and CRC only, already awake |
| NES pad | SPI | nes_gamepad | [Linux gamecon NES protocol](https://raw.githubusercontent.com/torvalds/linux/v6.12/drivers/input/joystick/gamecon.c) | Latch and shift, logic levels only |
| STM32 JTAG-DP | JTAG | jtag_stm32 | [STM32F1 RM0008 §31](https://www.st.com/resource/en/reference_manual/rm0008-stm32f101xx-stm32f102xx-stm32f103xx-stm32f105xx-and-stm32f107xx-advanced-armbased-32bit-mcus-stmicroelectronics.pdf) | IDCODE with boundary scan bypass |
| EJTAG | JTAG | jtag_ejtag | [OpenOCD MIPS EJTAG register definitions](https://raw.githubusercontent.com/openocd-org/openocd/v0.12.0/src/target/mips_ejtag.h) | Control register fields only |
| ADF4351 | SPI | adf435x | [ADF4351 data sheet](https://raw.githubusercontent.com/F1CJN/ARDUINO-ADF4351/58ebf16c2f73f697239932b67a90b57ca25ee404/ADF4351.pdf) | Controller, latch enable and fields, no RF synthesis |
| AD5626 | SPI | ad5626 | [12-bit transfer and LDAC driver](https://raw.githubusercontent.com/BlueJayRacing/22xt_sw/73000f740cd9f53035793cd123acb92d67194776/firmware/esp_idf/components/ad5626/ad5626.cpp) | Controller, no analog output |
| LTC2607 | I2C | ltc26x7 | [LTC2607 command table](https://raw.githubusercontent.com/analogdevicesinc/Linduino/master/LTSketchbook/libraries/LTC2607/LTC2607.h) and [write operation](https://raw.githubusercontent.com/analogdevicesinc/Linduino/master/LTSketchbook/libraries/LTC2607/LTC2607.cpp) | Controller, no analog output |
