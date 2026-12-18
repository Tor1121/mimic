# Remaining device candidates, December 18, 2026

Started from `f7b50c5`. These are our choices, unlike the held-out rounds.
The [original pool](https://github.com/Tor1121/mimic/blob/ee867e8596b506b6eee7a2c6d592260b53623994/flow/reports/protocol-candidates-2026-12-17.md)
has 43 reserves. Subtract four [new targets](https://github.com/Tor1121/mimic/blob/ee867e8596b506b6eee7a2c6d592260b53623994/flow/reports/protocol-targets-2026-12-17.md)
and fifteen [later trials](https://github.com/Tor1121/mimic/blob/ee867e8596b506b6eee7a2c6d592260b53623994/flow/reports/protocol-wire-review-2026-12-17.md).
This checkout does not yet contain those branches. Count only evidence
present in the merged catalogue. No changes to the chip or existing tests.

Use an outside controller where possible, the store for state, and a
second transaction to read back a write for writable registers. Require
a pin check against the documented operation, rejection of a damaged
capture and identical Verilog replay. For a counted row the unmodified
[device decoder](../../verif/heldout/decoders-71f4514.tsv) must also
read a chip-driven field. A bus decode alone earns no device row.
Test limited digital operations with simulated inputs. No analog conversion,
optics, radio links, persistent storage or board timing claims.

Links below were readable. Where a manual was inaccessible, name it and
use only the subset evidenced by an independent implementation or capture.

| Candidate | Bus | Pinned decoder | Source and access | Planned operation and limits |
| --- | --- | --- | --- | --- |
| MLX90614 | I2C | mlx90614 | [MLX90614 data sheet](https://raw.githubusercontent.com/libdriver/mlx90614/e84167bf30f3018fa121cad7b09ef840fd6a6177/datasheet/mlx90614_datasheet.pdf) | SMBus read word with PEC. Decoder appears to require writes. |
| AD7908 | SPI | ad79x0 | AD7908/18/28 sheet unavailable. [Linux AD7908 driver](https://raw.githubusercontent.com/torvalds/linux/v6.12/drivers/iio/adc/ad7923.c) | Pipelined 8-bit conversion and channel selection. Decoder targets AD7910/20. |
| LTC2420 | SPI | ltc242x | LTC2420 data sheet unavailable. [LTC2422 related format](https://raw.githubusercontent.com/analogdevicesinc/Linduino/master/LTSketchbook/libraries/LTC2422/LTC2422.h) only | Do not assume the LTC2421/22 decoder proves this part. |
| MXC6225XU | I2C | mxc6225xu | [MXC6225XU data sheet](https://raw.githubusercontent.com/rngadam/XinCheJian-experiments/d8e3b3e36845a884500e3c7ddc76e3ff472d9993/DTOS_MXC6225XU/DTOS_MXC6225XU_datasheet.pdf) and [controller example](https://raw.githubusercontent.com/rngadam/XinCheJian-experiments/d8e3b3e36845a884500e3c7ddc76e3ff472d9993/DTOS_MXC6225XU/i2c_communication/i2c_communication.pde) | X and Y read. Check address convention with the example. |
| PAN1321 | UART | pan1321 | PAN1321 command reference unavailable. [Serial port example](https://raw.githubusercontent.com/jreimers/tiva-bt-echo/df764eb0b48570f8655587274d1640ee2330300a/bt_echo.c) | AT command and acknowledgement with flow control ready. |
| Amulet ASCII | UART | amulet_ascii | Display user guide p. 159 unavailable. [Wiring notes](https://raw.githubusercontent.com/sigrokproject/sigrok-dumps/0ad13477abc959d37fc9a5acbd23901c371c9c76/uart/amulet_lcd/README) and [hardware capture](https://raw.githubusercontent.com/sigrokproject/sigrok-dumps/0ad13477abc959d37fc9a5acbd23901c371c9c76/uart/amulet_lcd/bootup.sr) | String write, ACK and readback. Derive byte order from the two 115200 baud wires. |
| XFP | I2C | xfp | INF-8077i unavailable. [INF-8077i rev 4.5 offsets](https://raw.githubusercontent.com/vjardin/libsffcmis/420f3bd1874d7d26672f4c47fcb0c9699fe3aba4/src/xfp.h) and [module codes](https://raw.githubusercontent.com/vjardin/libsffcmis/420f3bd1874d7d26672f4c47fcb0c9699fe3aba4/src/module-common.h) | Signal conditioner control and ID, lower page. |
| CFP | MDIO | cfp | CFP MSA Management Interface Specification unavailable. [CFP reader firmware](https://raw.githubusercontent.com/maxk9/CFP_CFP2_usb_reader/e06c35ccc4095d4d884fb4f17f669517d7caeee9/W_cfp_reader/cfp_reader.cydsn/main.c) | Clause 45, device address 1, ID at 8000. Check independent ID code evidence. |
| ADS1115 | I2C | – | [ADS1115 data sheet](https://www.ti.com/lit/ds/symlink/ads1115.pdf) | Low threshold |
| PCA9685 | I2C | – | [PCA9685 data sheet](https://www.nxp.com/docs/en/data-sheet/PCA9685.pdf) | Channel 0 duty register |
| MFRC522 | SPI | – | [MFRC522 data sheet](https://www.nxp.com/docs/en/data-sheet/MFRC522.pdf) | Water level register |
| DAC8562 | SPI | – | [DAC8562 data sheet](https://www.ti.com/lit/ds/symlink/dac8562.pdf) | Controller, write and update a DAC. No serial reply |
| INA219 | I2C | – | [INA219 data sheet](https://www.ti.com/lit/ds/symlink/ina219.pdf) | Calibration register |
| TMP117 | I2C | – | [TMP117 data sheet](https://www.ti.com/lit/ds/symlink/tmp117.pdf) | High limit |
| ADS7846 | SPI | – | [ADS7846 data sheet](https://www.ti.com/lit/ds/symlink/ads7846.pdf) | Touch reading, no screen |
| PCA9548A | I2C | – | [PCA9548A data sheet](https://www.nxp.com/docs/en/data-sheet/PCA9548A.pdf) | Channel switch after STOP |
| LIS3DH | SPI | – | [LIS3DH data sheet](https://www.st.com/resource/en/datasheet/lis3dh.pdf) | Control register |
| LPS22HB | I2C | – | [LPS22HB data sheet](https://www.st.com/resource/en/datasheet/lps22hb.pdf) | Pressure threshold |
| TMP107 | UART | – | [TMP107 data sheet](https://www.ti.com/lit/ds/symlink/tmp107.pdf) | Single drop, high limit over a shared wire |
| HDC1080 | I2C | – | [HDC1080 data sheet](https://www.ti.com/lit/ds/symlink/hdc1080.pdf) | Configuration register |
| DAC7571 | I2C | – | [DAC7571 data sheet](https://www.ti.com/lit/ds/symlink/dac7571.pdf) | Controller, power and code. Only ACK returned |
| LP5012 | I2C | – | [LP5012 data sheet](https://www.ti.com/lit/ds/symlink/lp5012.pdf) | LED bank color |
| LSM6DSL | SPI | – | [LSM6DSL data sheet](https://www.st.com/resource/en/datasheet/lsm6dsl.pdf) | Accelerometer control |
| ADS1299 | SPI | – | [ADS1299 data sheet](https://www.ti.com/lit/ds/symlink/ads1299.pdf) | Read and write configuration with continuous output disabled |
