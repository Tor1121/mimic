# Everything the chip has spoken: 212 protocols and devices

**212 in simulation, on one chip.** They are 64 wire protocols, 39 chips and devices that use them, 38 from the earlier blind rounds, 31 from the last one and 40 that were invented to test the chip. Each name is counted once, and low-speed and full-speed USB are two of them.

A row says what it is, who checked it and where the proof is. Many work on one end only, or with the operations that the
proof names. What works only in part is not on this list, and [the blind rounds](blind-trials.md) show it.
The caliper and the 7-segment display do something else than their blind round had asked for, and their rows say what.
An independent AI review [counted again by narrower rules](../verif/review-submission/REPORT.md) and would defend 194 of them.
This page is written by [a script](../web/front/protocols.py) from the tables of the other pages.

## Wire protocols: 64

Chosen by us. Each has a test that checks the protocol at the pins. [More](protocols.md)

| Name | What it is | How it was checked |
| --- | --- | --- |
| [1-Wire](protocols.md#written-for-this-project) | One wire for data and power, for sensors and keys. As the controller and as a device. | sigrok, a public decoder, reads it. |
| [64 kbit/s codirectional](protocols.md#wire-trials-on-december-19) | A telephone network link with three voltage levels. | Our own test checks it at the pins. |
| [ADB](protocols.md#seven-families-added-on-december-15) | The keyboard and mouse bus of older Apple computers, both ends. | Our own test checks it at the pins. |
| [APA102](protocols.md#raspberry-pis-own-examples-unchanged) | LED strips with a clock wire. | sigrok, a public decoder, reads it. |
| [Asynchronous parallel FIFO](protocols.md#wire-trials-on-december-19) | Fills a four-bit queue chip and waits when it is full. | Our own test checks it at the pins. |
| [BiSS C](protocols.md#wire-trials-on-december-17) | Position encoders in motors. The chip is the encoder. | Our own test checks it at the pins. |
| [CAN](protocols.md#written-for-this-project) | The bus in cars: both kinds of identifier, arbitration and error signals. | sigrok, a public decoder, reads it. |
| [CC25xx debug](protocols.md#wire-trials-on-december-19) | The debug port of a Texas Instruments radio chip. | Our own test checks it at the pins. |
| [DALI](protocols.md#written-for-this-project) | Building lighting, as the controller and as a lamp. | sigrok, a public decoder, reads it. It ran on an FPGA board, against the chip's own other end. |
| [DHT sensors](protocols.md#written-for-this-project) | Humidity sensors DHT11 and DHT22, on both ends of the wire. | sigrok, a public decoder, reads it. |
| [Differential Manchester](protocols.md#raspberry-pis-own-examples-unchanged) | A line code in which every bit has an edge. | Our own test checks it at the pins. |
| [DMX512](protocols.md#written-for-this-project) | Stage lights, sending and receiving. | sigrok, a public decoder, reads it. It ran on an FPGA board, against the chip's own other end. |
| [DShot](protocols.md#wire-trials-on-december-17) | Tells the motors of a drone how fast to turn. | Our own test checks it at the pins. |
| [EasyScale](protocols.md#wire-trials-on-december-19) | Sets the brightness of an LED driver over one wire. | Our own test checks it at the pins. |
| [EasySet](protocols.md#wire-trials-on-december-19) | Sets the currents of an LED driver over one wire. | Our own test checks it at the pins. |
| [EM4100](protocols.md#written-for-this-project) | An identity card, 125 kHz. | sigrok, a public decoder, reads it. |
| [Ethernet](protocols.md#written-for-this-project) | 10 Mbit/s, sending and receiving, checksum made by the chip. | Our own test checks it at the pins. On an FPGA board it answered a Windows laptop over a cable. |
| [GamePad Cobra](protocols.md#wire-trials-on-december-19) | A game controller that changes one of two wires for each bit. | Our own test checks it at the pins. |
| [Genesis pad](protocols.md#wire-trials-on-december-19) | A Sega game controller. | Our own test checks it at the pins. |
| [Gravis GrIP](protocols.md#wire-trials-on-december-19) | A PC game controller. | Our own test checks it at the pins. |
| [HD44780](protocols.md#seven-families-added-on-december-15) | The common text display with two lines. | Our own test checks it at the pins. |
| [HDB3](protocols.md#wire-trials-on-december-19) | A telephone network code at 2,048 kbit/s. | Our own test checks it at the pins. |
| [HDLC](protocols.md#written-for-this-project) | Frames on the serial ports of routers. | Our own test checks it at the pins. |
| [HDQ](protocols.md#wire-trials-on-december-19) | Sets a register of a battery gauge over one wire. | Our own test checks it at the pins. |
| [HUB75](protocols.md#raspberry-pis-own-examples-unchanged) | Large LED panels. | Our own test checks it at the pins. |
| [HX711](protocols.md#written-for-this-project) | A scale's load cell converter. | Our own test checks it at the pins. |
| [I2C](protocols.md#written-for-this-project) | The two-wire bus of most sensors, as controller and as target. | sigrok, a public decoder, reads it. On an FPGA board it met a real Pico. |
| [I2S](protocols.md#programs-by-other-people) | Digital audio between chips. | sigrok, a public decoder, reads it. |
| [I3C SDR](protocols.md#wire-trials-on-december-17) | The successor of I2C, as the controller. | Our own test checks it at the pins. |
| [IEEE 1284 compatibility](protocols.md#wire-trials-on-december-19) | The parallel port of old printers. | Our own test checks it at the pins. |
| [InterAct digital](protocols.md#wire-trials-on-december-19) | A game controller with three data wires. | Our own test checks it at the pins. |
| [ISO 7816 T=0](protocols.md#seven-families-added-on-december-15) | Chip cards, as the card and as the terminal. | Our own test checks it at the pins. |
| [JTAG](protocols.md#written-for-this-project) | The test port of chips, on both ends. | sigrok, a public decoder, reads it. |
| [LIN](protocols.md#written-for-this-project) | The small bus in cars, as master and as node. | sigrok, a public decoder, reads it. |
| [Manchester](protocols.md#raspberry-pis-own-examples-unchanged) | The line code of Ethernet and many radios. | Our own test checks it at the pins. |
| [MDIO](protocols.md#written-for-this-project) | Settings of network chips. | sigrok, a public decoder, reads it. |
| [MIDI](protocols.md#written-for-this-project) | Music keyboards and synthesizers. | sigrok, a public decoder, reads it. |
| [Modbus](protocols.md#written-for-this-project) | Industrial controllers, on both ends, checksum on the chip. | sigrok, a public decoder, reads it. |
| [Multiplexed parallel ADC](protocols.md#wire-trials-on-december-19) | Reads a parallel analogue converter with eight inputs. | Our own test checks it at the pins. |
| [N64 Joybus](protocols.md#seven-families-added-on-december-15) | The Nintendo 64 controller, both ends. | Our own test checks it at the pins. |
| [NEC](protocols.md#raspberry-pis-own-examples-unchanged) | The most common infrared remote control. | sigrok, a public decoder, reads it. |
| [NMRA DCC](protocols.md#wire-trials-on-december-17) | Digital model railways. | Our own test checks it at the pins. |
| [Parallel load shift chain](protocols.md#wire-trials-on-december-17) | Reads many switches through shift registers. | Our own test checks it at the pins. |
| [PDM microphone](protocols.md#wire-trials-on-december-17) | The tiny microphones of phones. | Our own test checks it at the pins. |
| [PS/2](protocols.md#written-for-this-project) | Older keyboards and mice, on both ends. | Our own test checks it at the pins. |
| [PWM](protocols.md#raspberry-pis-own-examples-unchanged) | Brightness and speed by pulse width. | sigrok, a public decoder, reads it. |
| [Quadrature](protocols.md#raspberry-pis-own-examples-unchanged) | Turning knobs and motor encoders. | Our own test checks it at the pins. |
| [RC5](protocols.md#written-for-this-project) | Philips remote controls, sending and receiving. | sigrok, a public decoder, reads it. |
| [S.BUS](protocols.md#seven-families-added-on-december-15) | The link in a model aircraft's receiver. | Our own test checks it at the pins. |
| [S/PDIF](protocols.md#programs-by-other-people) | Digital audio between hi-fi devices. | sigrok, a public decoder, reads it. |
| [SENT](protocols.md#seven-families-added-on-december-15) | Sensors in cars. | Our own test checks it at the pins. |
| [Servo PPM sum](protocols.md#seven-families-added-on-december-15) | Eight servo positions on one wire. | Our own test checks it at the pins. |
| [SPI](protocols.md#written-for-this-project) | The most common fast bus, as controller and as target. | sigrok, a public decoder, reads it. It ran on an FPGA board, against the chip's own other end. |
| [ST7789](protocols.md#raspberry-pis-own-examples-unchanged) | Small colour displays. | Our own test checks it at the pins. |
| [ST7920](protocols.md#written-for-this-project) | A graphics display with four data wires. | Our own test checks it at the pins. |
| [SWD](protocols.md#programs-by-other-people) | The debug port of ARM processors. | sigrok, a public decoder, reads it. |
| [TI-8x link](protocols.md#wire-trials-on-december-19) | The link cable of Texas Instruments calculators. | Our own test checks it at the pins. |
| [TLC5940](protocols.md#wire-trials-on-december-17) | A driver for 16 LEDs. | Our own test checks it at the pins. |
| [UART](protocols.md#written-for-this-project) | The serial port. | sigrok, a public decoder, reads it. On an FPGA board it met a real Pico. |
| [Ultrasonic trigger and echo](protocols.md#wire-trials-on-december-19) | Measures distance with an HC-SR04. | Our own test checks it at the pins. |
| [USB, full speed](protocols.md#programs-by-other-people) | 12 Mbit/s, the speed of most USB devices. | Our own test checks it at the pins. On an FPGA board it was a keyboard for a Windows laptop. |
| [USB, low speed](protocols.md#written-for-this-project) | 1.5 Mbit/s, for keyboards and mice. | sigrok, a public decoder, reads it. On an FPGA board a Windows laptop used it. |
| [Wiegand](protocols.md#written-for-this-project) | Door card readers, on both ends. | sigrok, a public decoder, reads it. |
| [WS2812](protocols.md#raspberry-pis-own-examples-unchanged) | LED strips with one wire. | sigrok, a public decoder, reads it. |

## Chips and devices: 39

Chosen by us. They use a wire of the first list, and sigrok, a public decoder, reads each one. [More](protocols.md#device-trials-on-december-18)

| Name | What it is | How it was checked |
| --- | --- | --- |
| [AD5626](protocols.md#further-device-trials) | 12-bit digital-to-analogue converter. | sigrok, a public decoder, reads it. |
| [ADE7758](protocols.md#further-device-trials) | Energy meter chip. | sigrok, a public decoder, reads it. |
| [ADF4351](protocols.md#further-device-trials) | Radio synthesizer. | sigrok, a public decoder, reads it. |
| [ADNS-5020](protocols.md#further-device-trials) | The sensor of an optical mouse. | sigrok, a public decoder, reads it. |
| [ADXL345](protocols.md#through-the-second-batch) | Acceleration sensor. | sigrok, a public decoder, reads it. |
| [Amulet ASCII](protocols.md#device-trials-on-december-18) | Touch display. | sigrok, a public decoder, reads it. |
| [ATSHA204A](protocols.md#further-device-trials) | Authentication chip. | sigrok, a public decoder, reads it. |
| [AVR ISP](protocols.md#through-the-second-batch) | Programs AVR microcontrollers. | sigrok, a public decoder, reads it. |
| [CC1101](protocols.md#through-the-second-batch) | Radio below 1 GHz. | sigrok, a public decoder, reads it. |
| [CFP](protocols.md#device-trials-on-december-18) | Optical module for 100 Gbit/s networks. | sigrok, a public decoder, reads it. |
| [DS1307](protocols.md#through-the-second-batch) | Clock and calendar. | sigrok, a public decoder, reads it. |
| [DS2408](protocols.md#further-device-trials) | Eight switches on one wire. | sigrok, a public decoder, reads it. |
| [DS2433](protocols.md#further-device-trials) | Memory on one wire. | sigrok, a public decoder, reads it. |
| [DS28EA00](protocols.md#further-device-trials) | Temperature sensor on one wire. | sigrok, a public decoder, reads it. |
| [EDID](protocols.md#through-the-second-batch) | How a monitor says what it can show. | sigrok, a public decoder, reads it. |
| [EJTAG](protocols.md#further-device-trials) | Debugging of MIPS processors. | sigrok, a public decoder, reads it. |
| [ENC28J60](protocols.md#through-the-second-batch) | Ethernet controller. | sigrok, a public decoder, reads it. |
| [LM75A](protocols.md#through-the-second-batch) | Temperature sensor. | sigrok, a public decoder, reads it. |
| [LTC2607](protocols.md#further-device-trials) | Two digital-to-analogue converters. | sigrok, a public decoder, reads it. |
| [M24C02](protocols.md#through-the-second-batch) | Small memory. | sigrok, a public decoder, reads it. |
| [MAX7219](protocols.md#through-the-second-batch) | Display driver for eight digits. | sigrok, a public decoder, reads it. |
| [MCP23017](protocols.md#through-the-second-batch) | Sixteen more pins. | sigrok, a public decoder, reads it. |
| [MRF24J40](protocols.md#through-the-second-batch) | Radio for ZigBee networks. | sigrok, a public decoder, reads it. |
| [MXC6225XU](protocols.md#device-trials-on-december-18) | Tilt sensor. | sigrok, a public decoder, reads it. |
| [NES pad](protocols.md#further-device-trials) | The controller of the Nintendo Entertainment System. | sigrok, a public decoder, reads it. |
| [nRF24L01+](protocols.md#through-the-second-batch) | 2.4 GHz radio. | sigrok, a public decoder, reads it. |
| [nRF905](protocols.md#through-the-second-batch) | Radio below 1 GHz. | sigrok, a public decoder, reads it. |
| [Nunchuk](protocols.md#further-device-trials) | The Wii's second controller. | sigrok, a public decoder, reads it. |
| [PAN1321](protocols.md#device-trials-on-december-18) | Bluetooth module. | sigrok, a public decoder, reads it. |
| [PCA9571](protocols.md#through-the-second-batch) | Eight more outputs. | sigrok, a public decoder, reads it. |
| [PCF8563](protocols.md#through-the-second-batch) | Clock and calendar. | sigrok, a public decoder, reads it. |
| [RFM12](protocols.md#further-device-trials) | Radio module. | sigrok, a public decoder, reads it. |
| [ST25R3916](protocols.md#through-the-second-batch) | Reader for contactless cards. | sigrok, a public decoder, reads it. |
| [STM32 JTAG-DP](protocols.md#further-device-trials) | Debugging of STM32 processors. | sigrok, a public decoder, reads it. |
| [TCA6408A](protocols.md#through-the-second-batch) | Eight more pins. | sigrok, a public decoder, reads it. |
| [W25Q80DV](protocols.md#through-the-second-batch) | Flash memory. | sigrok, a public decoder, reads it. |
| [WS2801](protocols.md#through-the-second-batch) | LED strips with a clock wire. | sigrok, a public decoder, reads it. |
| [X2444](protocols.md#further-device-trials) | Memory that keeps its content without power. | sigrok, a public decoder, reads it. |
| [XFP](protocols.md#device-trials-on-december-18) | Optical module for 10 Gbit/s networks. | sigrok, a public decoder, reads it. |

## Earlier blind rounds: 38

From the lists of public decoders, by our rules and by lot. Only those that work in full are here. [More](blind-trials.md)

| Name | What it is | How it was checked |
| --- | --- | --- |
| [TDM audio](held-out.md#results) | Up to eight channels of audio on one wire. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [Intel 8048 bus](held-out.md#results) | The program memory bus of an Intel 8048. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [Siemens memory](held-out-2.md#results) | Memory in old television sets. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [T55xx radio tag](held-out-2.md#results) | A 125 kHz tag, from the reader's side. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [Sega Dreamcast](held-out-2.md#results) | The controllers of the Sega Dreamcast. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [GPIB](held-out-2.md#results) | The bus of laboratory instruments. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [FlexRay](held-out-2.md#results) | The fast bus of some cars, sending frames. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [DCF77 time](held-out-2.md#results) | The German time signal. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [AVR PDI](held-out-2.md#results) | Programs newer AVR microcontrollers. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [AC’97 audio](held-out-3.md#results) | The audio link inside PCs, both ends. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [Caliper](held-out-3.md#results) | The data output of cheap digital calipers. | The chip sends the distances in the form that sigrok, a public decoder, reads. The other form, which the blind round had asked for, is not read right. It was a later try, not the blind one. |
| [HDMI CEC](held-out-3.md#results) | Remote control between television and player, on the HDMI cable. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [DSI lighting](held-out-3.md#results) | Dims lamps, an ancestor of DALI. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [EM4305 radio tag](held-out-3.md#results) | Writes a 125 kHz tag. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [Philips RC6](held-out-3.md#results) | Philips remote controls, second generation. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [Sony SIRC](held-out-3.md#results) | Sony remote controls. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [Microwire](held-out-3.md#results) | A three-wire bus, older than SPI. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [Miller code](held-out-3.md#results) | A line code from 1963. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [Morse](held-out-3.md#results) | Morse code from a list of words. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [PJON](held-out-3.md#results) | A network on one wire, both ends. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [Qi charging](held-out-3.md#results) | What a phone tells its wireless charger. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [PT2262 remote](held-out-3.md#results) | Remote controls of garage doors and sockets. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [J1850 VPW](held-out-3.md#results) | A bus of older American cars. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [TI SDQ](held-out-3.md#results) | Texas Instruments' battery memories, both ends. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [7-segment](held-out-3.md#results) | Shows the ten digits. | sigrok, a public decoder, reads all ten digits when the 9 has its bottom bar. The blind round had asked for a 9 without it, and that one is read as q. It was a later try, not the blind one. |
| [Chip card](held-out-3.md#results) | Older chip cards, from the reader's side. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [Stepper motor](held-out-3.md#results) | Step, direction and step size for a motor driver. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [STM8 SWIM](held-out-3.md#results) | The debug wire of STM8 microcontrollers. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [TLC5620 DAC](held-out-3.md#results) | Four digital-to-analogue converters. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [USB-C power](held-out-3.md#results) | How USB-C devices agree on power. | sigrok, a public decoder, reads it. It worked on the blind try. |
| [Epson remote](held-out-4.md#results) | Epson's remote controls. | IrpTransmogrifier, a public decoder, reads it. It worked on a later try, not on the blind one. |
| [Xiaomi remote](held-out-4.md#results) | Xiaomi's remote controls. | IrpTransmogrifier, a public decoder, reads it. It worked on a later try, not on the blind one. |
| [XMP remote](held-out-4.md#results) | Remote controls of some cable boxes. | IrpTransmogrifier, a public decoder, reads it. It worked on the blind try. |
| [Humax remote](held-out-4.md#results) | Humax's remote controls. | IrpTransmogrifier, a public decoder, reads it. It worked on a later try, not on the blind one. |
| [Commodore IEC](held-out-4b.md#results) | The disk drives of the Commodore 64. | DSView, a public decoder, reads it. It worked on the blind try. |
| [MIPI RFFE](held-out-4b.md#results) | Controls the radio parts of a phone. | DSView, a public decoder, reads it. It worked on the blind try. |
| [FSI](held-out-4b.md#results) | Service bus of IBM POWER processors. | DSView, a public decoder, reads it. It worked on the blind try. |
| [PXX1 radio](held-out-4b.md#results) | The link of FrSky model aircraft radios. | DSView, a public decoder, reads it. It worked on a later try, not on the blind one. |

## The last blind round: 31

Real devices. The chip sends their signals and reads three recordings of each. [More](held-out-5.md)

| Name | What it is | How it was checked |
| --- | --- | --- |
| [Acurite](held-out-5.md#results) | Temperature and humidity. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Alecto V1](held-out-5.md#results) | Weather station. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Ambient Weather](held-out-5.md#results) | Temperature and humidity. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Bresser](held-out-5.md#results) | Temperature and humidity, three channels. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Companion WTR001](held-out-5.md#results) | Temperature. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Cotech 36-7959](held-out-5.md#results) | Wind, rain and temperature. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Esperanza EWS](held-out-5.md#results) | Temperature and humidity. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Esun EN2053](held-out-5.md#results) | Two temperature probes. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Fine Offset WH2](held-out-5.md#results) | Temperature and humidity. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Funkbus](held-out-5.md#results) | Remote control for a house. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [GT-WT-02](held-out-5.md#results) | Temperature and humidity. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [LaCrosse TX](held-out-5.md#results) | Temperature and humidity. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Martec MPLCD](held-out-5.md#results) | Remote control of a ceiling fan. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Maverick ET-73x](held-out-5.md#results) | Thermometer for a grill. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Missil ML0757](held-out-5.md#results) | Weather station. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Opus XT300](held-out-5.md#results) | Moisture of the soil. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Philips AJ3650](held-out-5.md#results) | Outdoor temperature for a clock radio. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [PowerSmart](held-out-5.md#results) | Remote control of blinds. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Prologue](held-out-5.md#results) | Temperature and humidity. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Regency](held-out-5.md#results) | Remote control of a ceiling fan. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Rubicson](held-out-5.md#results) | Temperature. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [WL-TH6R](held-out-5.md#results) | Temperature and humidity. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Springfield](held-out-5.md#results) | Temperature and moisture of the soil. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [TFA Twin Plus](held-out-5.md#results) | Temperature and humidity. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Thermor](held-out-5.md#results) | Weather station. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [TR-502MSV](held-out-5.md#results) | Remote control of sockets. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [TS-FT002](held-out-5.md#results) | Level of a tank. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Vion C6500](held-out-5.md#results) | Wind. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [Hyundai WS](held-out-5.md#results) | Temperature. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [WT0124](held-out-5.md#results) | Thermometer for a pool. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |
| [WT450](held-out-5.md#results) | Temperature and humidity. | rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device. |

## Invented for this chip: 40

Another AI tool made them up. The programs were written without the tests. [More](invented.md)

| Name | What it is | How it was checked |
| --- | --- | --- |
| [Copperleaf](../verif/invented/programs/01) | Each low pulse carries one bit in its width. Every high interval resets the clock. | Level: easy. 200 of 200 answers right. The chip does everything alone. |
| [Sandglass](../verif/invented/programs/02) | A short low opens each bit. Measure the following high up to the next fall. | Level: easy. 200 of 200 answers right. The chip does everything alone. |
| [Lime Kite](../verif/invented/programs/03) | One falling wire identifies the bit. Roles swap on return. | Level: easy. 200 of 200 answers right. The chip does everything alone. |
| [Dewpath](../verif/invented/programs/04) | The low and high halves of a pulse cycle carry different bits of a pair. | Level: easy. 200 of 200 answers right. The chip does everything alone. |
| [Puffin](../verif/invented/programs/06) | A single pulse selects one of three lanes or all three for a longer run. | Level: easy. 200 of 200 answers right. The chip does everything alone. |
| [Kestrel](../verif/invented/programs/05) | A leads. At the fall of B, release A for zero or keep it low for one. | Level: easy. 200 of 200 answers right. The chip does everything alone. |
| [Ochre Bell](../verif/invented/programs/08) | The lane gives the high bit of the pair and pulse width gives the low bit. | Level: easy. 200 of 200 answers right. The chip does everything alone. |
| [Starling](../verif/invented/programs/07) | Read each double knock by locating the inner fall between two outer falls at a fixed nominal separation. | Level: easy. 200 of 200 answers right. The chip does everything alone. |
| [Mosslight](../verif/invented/programs/09) | A change selects B on request or doubles the low units on answer. | Level: easy. 200 of 200 answers right. The chip does everything alone. |
| [Driftwood](../verif/invented/programs/10) | Read the entry and exit lanes on either side of a two-wire overlap. | Level: easy. 200 of 200 answers right. A small processor calculates. |
| [Foxglove](../verif/invented/programs/12) | Lengthen exactly one phase of a four-phase crossing. The common wire changes roles after the seal. | Level: medium. 200 of 200 answers right. The chip does everything alone. |
| [Harbor Mint](../verif/invented/programs/11) | The first low and its gap total five nominal units. The next low proves the change from the preceding pair. | Level: medium. 200 of 200 answers right. The chip does everything alone. |
| [Snowcap](../verif/invented/programs/13) | Select an entry shape. Finish by filling all three lanes for the upper digit. The exit gap alternates by half-byte. | Level: medium. 200 of 200 answers right. A small processor calculates. |
| [Brass Orchard](../verif/invented/programs/14) | Visit the preceding lane, bridge both lanes longer on repeats, and leave by the current lane. | Level: medium. 200 of 200 answers right. A small processor calculates. |
| [Nighthawk](../verif/invented/programs/16) | One wire stays high while three sink. Invert the set, then mark repeated symbols with a longer idle. | Level: medium. 200 of 200 answers right. A small processor calculates. |
| [Amber Stair](../verif/invented/programs/15) | Two base-four digits share a pulse cycle. A third digit checks their sum before a long rest. | Level: medium. 200 of 200 answers right. A small processor calculates. |
| [Brookstone](../verif/invented/programs/18) | Cycle the lead wire within each byte. The bit sets how soon the other two wires join it. | Level: medium. 200 of 200 answers right. A small processor calculates. |
| [Wicker](../verif/invented/programs/17) | A common timing lane precedes a direction-specific echo. Their separation transmits a modular step. | Level: medium. 200 of 200 answers right. A small processor calculates. |
| [Rain Barrel](../verif/invented/programs/20) | Read two ternary lane choices and a binary tail interval. Reject combinations outside one nibble. | Level: medium. 200 of 200 answers right. A small processor calculates. |
| [Quince](../verif/invented/programs/19) | Each byte scrambles the next with its bottom pair. Only the final symbol of each byte gets the long gap. | Level: medium. 200 of 200 answers right. A small processor calculates. |
| [Painted Fin](../verif/invented/programs/22) | Two outside rails trade places. Sample the center rail in each phase and check their disagreement in the rest interval. | Level: medium. 200 of 200 answers right. A small processor calculates. |
| [Silver Loom](../verif/invented/programs/21) | One lane interrupts the other. Split the outer dwell to carry one digit and mix it into the central dwell. | Level: medium. 200 of 200 answers right. A small processor calculates. |
| [Rust Finch](../verif/invented/programs/24) | One low announces a source. One high names a destination after an all-low intersection. Equal ends extend the crossing. | Level: medium. 200 of 200 answers right. A small processor calculates. |
| [Chalk Garden](../verif/invented/programs/23) | Read a four-interval loop. Each level must total three nominal units across its two appearances. | Level: medium. 200 of 200 answers right. A small processor calculates. |
| [Porcelain](../verif/invented/programs/25) | A gap cut into one of two overlapping pulses carries the value. The preceding group selects the unbroken wire. | Level: medium. 200 of 200 answers right. A small processor calculates. |
| [Juniper](../verif/invented/programs/26) | Two separated lane choices carry the bottom bits. Apportion five low units between them for the upper pair. | Level: medium. 200 of 200 answers right. A small processor calculates. |
| [Willow Fen](../verif/invented/programs/41) | Rank a five-part division of fourteen units in lexicographic order. | Level: hard. 200 of 200 answers right. A small processor calculates. |
| [Saffron Gull](../verif/invented/programs/42) | Send the order of six pin sets by repeatedly removing one from a list. | Level: hard. 200 of 200 answers right. A small processor calculates. |
| [Marble Estuary](../verif/invented/programs/43) | Encode maximal runs of equal bits. A third pin set extends long runs. | Level: hard. 200 of 200 answers right. A small processor calculates. |
| [Dusky Aster](../verif/invented/programs/44) | Walk around a ring of masks. Each pair chooses a signed step. | Level: hard. 200 of 200 answers right. A small processor calculates. |
| [Elm Lantern](../verif/invented/programs/45) | Read four two-bit columns across the two nibbles. A trailing run binds them. | Level: hard. 200 of 200 answers right. A small processor calculates. |
| [Bramble Ferry](../verif/invented/programs/46) | Recover a number from simultaneous congruences modulo 3, 5, 7 and 11. | Level: hard. 200 of 200 answers right. A small processor calculates. |
| [Hazel Spire](../verif/invented/programs/48) | Transmit the positions of the minority bit, choosing zeros on equal counts. | Level: hard. 200 of 200 answers right. A small processor calculates. |
| [Osprey](../verif/invented/programs/47) | Parse a variable-length binary prefix code, then send the residual bits. | Level: hard. 200 of 200 answers right. A small processor calculates. |
| [Orchid Sound](../verif/invented/programs/50) | Send four signed correlations of the base-four digits. | Level: hard. 200 of 200 answers right. A small processor calculates. |
| [Birch Delta](../verif/invented/programs/49) | Greedily subtract Fibonacci numbers. Send the skips between chosen terms. | Level: hard. 200 of 200 answers right. A small processor calculates. |
| [Slate Minnow](../verif/invented/programs/51) | Group equal heights. Each mask names every column at the next height. | Level: hard. 200 of 200 answers right. A small processor calculates. |
| [Clover Bay](../verif/invented/programs/52) | Use successive Euclidean quotients. Extra runs count complete blocks of 36. | Level: hard. 200 of 200 answers right. A small processor calculates. |
| [Tawny Owl](../verif/invented/programs/53) | Two interlaced histories choose the flipped wires. Send the resulting masks. | Level: hard. 200 of 200 answers right. A small processor calculates. |
| [Pine Comet](../verif/invented/programs/54) | Use the least circular rotation. Record its rank and where it first occurs. | Level: hard. 200 of 200 answers right. A small processor calculates. |
