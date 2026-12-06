# Mimic on a DE10-Standard FPGA board

This directory builds the chip's Verilog, unchanged, for a Terasic
DE10-Standard, so that it can be tried against real hardware (a computer's
USB port, to begin with) before any silicon exists.

**Status: tried in simulation, not yet built or run on the board.** The
files were written without Quartus or the board at hand; the pin numbers
are from the board's user manual. What has been done instead: the wrapper,
with the chip inside it and a stand-in for the PLL, is simulated, and the
scripts of steps 2 to 4 below run against it through the header pins
named on this page ("Tried in simulation", at the end). That has already
found one fault, in the USB driver. It cannot find what only Quartus or
real pins would show, so still expect to fix something on the first try,
and please report what Quartus says.

*New here? [docs/start-here.md](../../../docs/start-here.md) explains what
the chip is. This page assumes you have read it.*

## What you need

| | |
| --- | --- |
| The DE10-Standard, its power supply and its USB cable for the programming port | |
| Quartus Prime Lite (free), with Cyclone V device support | On your computer |
| A Raspberry Pi Pico (RP2040) with MicroPython | It plays the *host*: it loads programs into the chip over SPI |
| A USB plug with screw terminals | To connect two FPGA pins to a computer's USB port |
| Resistors: one 1.5 kΩ, two of about 33 Ω | |
| Jumper wires, a breadboard | |

## How the pieces connect

```
  your computer                DE10-Standard                         Raspberry Pi Pico
 +-------------+          +---------------------+                  +-------------------+
 |   USB port  |==D+,D-===|  header: USB pins   |                  |                   |
 |             |          |                     |==== 4 wires =====|  SPI (the "host") |
 |   USB port  |==========|=====================|==================|  USB (to type     |
 +-------------+          |  programming port   |                  |  commands)        |
        ||                +---------------------+                  +-------------------+
        ++======== USB-Blaster cable (to load the FPGA) ===========
```

Three separate USB connections go to your computer, and it helps to keep
them apart in your head:

1. the DE10's programming port, used once to load the design;
2. the Pico's own USB cable, through which you type Python commands;
3. the experiment itself: two wires from the FPGA header that pretend to be
   a USB device.

## The header

The board's 40-pin header carries `GPIO[0]` to `GPIO[35]`, all 3.3 V.

On Terasic boards the header is numbered like this: pins 1 to 10 are
`GPIO[0]` to `GPIO[9]`, **pin 11 is 5 V**, pin 12 is ground, pins 13 to 28
are `GPIO[10]` to `GPIO[25]`, **pin 29 is 3.3 V**, pin 30 is ground, and
pins 31 to 40 are `GPIO[26]` to `GPIO[35]`. **Check this against the
figure in your board's manual and with a multimeter before connecting
anything to a power pin.** We could confirm the FPGA pin numbers from the
manual's tables, but not this numbering, which is in a drawing.

| Header signal | Header pin | Direction | What it is |
| --- | --- | --- | --- |
| `GPIO[0]` | 1 | in | SPI chip select from the Pico |
| `GPIO[1]` | 2 | in | SPI clock |
| `GPIO[2]` | 3 | in | SPI data from the Pico (MOSI) |
| `GPIO[3]` | 4 | out | SPI data to the Pico (MISO) |
| `GPIO[10]` to `GPIO[17]` | 13 to 20 | both | The chip's GPIO0 to GPIO7 |
| `GPIO[12]`, `GPIO[13]` | 15, 16 | both | USB D+ and D- in the demo below (chip GPIO2, GPIO3) |
| `GPIO[14]`, `GPIO[15]` | 17, 18 | out | Ethernet TD+ and TD- in step 4 (chip GPIO4, GPIO5) |
| 3.3 V | 29 | | For the USB pull-up resistor |
| GND | 12, 30 | | Ground for the Pico and for the USB plug |

The full list, including the chip's other inputs and outputs, is in the
comment at the top of `de10_mimic.v`.

## Step 1: build and load the FPGA

1. Open `de10_mimic.qpf` in Quartus.
2. Processing > Start Compilation. It takes a few minutes. The design uses
   a few percent of the FPGA.
3. Look at the timing summary: the clock from the PLL should have positive
   slack at 24 MHz. (On the real chip the limit is about 37 MHz; an FPGA is
   faster.)
4. Tools > Programmer. Click "Auto Detect" and pick `5CSXFC6D6`. Two devices
   appear, because the board's chip contains a processor as well as the
   FPGA. Select the FPGA one (`5CSXFC6D6`), "Change File", choose
   `output_files/de10_mimic.sof`, tick "Program/Configure", and press Start.

What you should see: `LEDR0` on (the PLL has locked), `LEDR1` blinking about
once a second (the clock is running), `LEDR2` on (out of reset; it goes off
while you hold `KEY0`).

For Ethernet later, the chip needs a 20 MHz clock instead of 24: change the
`CLOCK` parameter at the top of `de10_mimic.v` to `"20.000000 MHz"` and
compile again.

## Step 2: the Pico and the self-test

This step uses only the four SPI wires and ground. It proves that the chip
inside the FPGA is alive and that the Pico can talk to it.

| Pico | DE10 header |
| --- | --- |
| GP17 (pin 22) | `GPIO[0]`, pin 1 |
| GP18 (pin 24) | `GPIO[1]`, pin 2 |
| GP19 (pin 25) | `GPIO[2]`, pin 3 |
| GP16 (pin 21) | `GPIO[3]`, pin 4 |
| GND (pin 23) | GND, pin 12 |

1. Put MicroPython on the Pico: hold its BOOTSEL button while plugging it
   in, and copy the `.uf2` file for your board from
   [micropython.org/download](https://micropython.org/download/) onto the
   drive that appears. (For a Pico W, take the Pico W file.)
2. Copy the library and the board scripts to it. With `mpremote`
   (`pip install mpremote`), from the repository's `sw/` directory:

   ```
   mpremote mkdir :mimic
   mpremote cp mimic/__init__.py mimic/isa.py mimic/regs.py mimic/program.py mimic/host.py mimic/spi.py :mimic/
   mpremote cp -r mimic/drivers :mimic/
   mpremote cp board/programs.py board/selftest.py board/pico_fpga.py board/usb_demo.py board/eth_demo.py :
   ```

3. Open a prompt on the Pico (`mpremote`) and run:

   ```python
   >>> import pico_fpga, selftest
   >>> host = pico_fpga.connect()
   >>> selftest.run(host)
   ```

What you should see: a line naming the chip ("Mimic version ..., 4 state
machines, 32-word program memories"), then the self-test's steps, ending in
`True`. `LEDR4` flickers while the Pico talks.

If the first line reports a wrong identity register, the SPI wiring is the
first thing to check: all four wires, and the common ground.

## Step 3: a USB device on a real computer

Now the two USB wires. Use the screw-terminal plug; its terminals are
marked V, D-, D+ and G.

```
   plug "D+" ----[ 33 ohm ]---- GPIO[12]  (header pin 15)
   plug "D-" ----[ 33 ohm ]--+- GPIO[13]  (header pin 16)
                             |
                         [ 1.5 kohm ]
                             |
                           3.3 V          (header pin 29)
   plug "G"  ------------------ GND       (header pin 30)
   plug "V"  --- leave unconnected ---
```

**The plug's V terminal carries 5 V from the computer. It must not touch
any FPGA pin**: the FPGA's pins are 3.3 V and 5 V can destroy them. Put a
piece of tape over that terminal.

The 1.5 kΩ resistor from D- to 3.3 V is how a low-speed USB device
announces itself: the computer sees D- pulled high and knows something slow
has been plugged in.

With the resistor on 3.3 V the computer believes a device is there from the
moment the plug is in, also before the chip has been set up, and it gives
up on a device that does not answer. So do not plug the USB plug into the
computer yet. (There is a way around the plugging and unplugging: see "The
pull-up on a pad" below.) On the Pico:

```python
>>> import pico_fpga, usb_demo
>>> host = pico_fpga.connect()
>>> usb_demo.run(host)
waiting for the computer
```

Now plug in the USB plug. Going through the powered hub is the safer
habit: a wiring mistake then meets the hub and not your computer's port.
The Pico should print `bus reset`, then a line for each request. On the computer, look for a new device:

| System | Where |
| --- | --- |
| Linux | `lsusb` shows `1209:0001`; `dmesg` shows "new low-speed USB device" and the name "Mimic protocol emulator" |
| Windows | Device Manager, under "Other devices" or "Universal Serial Bus devices" |
| macOS | System Information > USB |

No driver will claim the device, and that is expected: it describes itself
as having no function. Seeing it listed with its name means the computer
reset it, gave it an address and read its descriptors, with every answer
sent by the four state machines inside the FPGA at USB's timing.

### The pull-up on a pad

Instead of 3.3 V, connect the far end of the 1.5 kΩ resistor to `GPIO[16]`
(header pin 19; chip GPIO6), leave the USB plug in the computer, and start
the demo with

```python
>>> usb_demo.run(host, attach=6)
```

The script then switches that pad to 3.3 V when the chip is ready. Each
time you start it, it first lets the pad float for a moment, which the
computer takes for unplugging the device and plugging it in again.

### If it does not appear

In rough order of likelihood:

1. **Wiring.** D+ and D- swapped is the classic. The pull-up must be on D-.
2. **The hub, or the port.** In simulation the programs take a line as
   bad as USB allows, with or without a hub in between. A real line has not
   been tried. If it fails through the hub, try a port directly on the
   computer, and the other way round; a difference between the two is
   worth knowing about.
3. **The Pico answering too slowly.** The state machines answer every
   packet in time by themselves, but the *content* of an answer comes from
   the Python on the Pico. In simulation the device enumerates with the
   Pico's side looking only every 4 ms. If the real one is slower than a
   computer's patience, the Pico's output shows the same request repeating.
4. **Edges that are too sharp.** See the last lines of `de10_mimic.qsf`.
5. **Something we have not thought of.** This design has only ever met a
   simulated computer. The logic analyzer on D+ and D- (PulseView decodes
   USB low-speed) will show what was actually sent, and that capture is
   exactly what is needed to fix it.

Whatever happens, please keep the Pico's printout and, if you can, a logic
analyzer capture.

## Step 4: Ethernet packets on a real cable

The chip can send 10 Mbit Ethernet (not receive it). For this step the
FPGA must be built with the 20 MHz clock (step 1, last paragraph).

You need an Ethernet cable you are willing to cut, and two resistors of
about 47 ohms. Cut the cable in the middle and strip one end. Of its eight
wires two are used:

```
   GPIO[14] (header pin 17) ----[ 47 ohm ]---- white/orange wire   (pin 1 of the plug)
   GPIO[15] (header pin 18) ----[ 47 ohm ]---- orange wire         (pin 2 of the plug)
```

(On a cable with the other colour scheme, T568A, pins 1 and 2 are
white/green and green. The plug's pins are numbered from the left when you
hold it with the clip down and the contacts towards you.)

Plug the other end into a computer's Ethernet port, not into a switch you
care about. On the Pico:

```python
>>> import pico_fpga, eth_demo
>>> host = pico_fpga.connect(clk_hz=20000000)
>>> eth_demo.run(host)
sent packet 0
sent packet 1
```

What you should see on the computer:

1. **A link.** Within a second or two the port's light comes on and the
   system reports a connection at 10 Mbit/s, half duplex. That alone means
   the chip's link pulses are right: one bit time long, every 13 ms.
2. **The packets.** In Wireshark, on that network interface: one UDP
   packet a second from `169.254.77.77` to `255.255.255.255`, port 4660,
   with the text `Hello from Mimic, packet N`. Or, on Linux or a Mac,
   `nc -ul 4660` prints the text (a firewall may have to allow it).

Honest limits of this wiring:

- **It is not a standard Ethernet port.** A real one has a small
  transformer and drives about 2.5 V; this is two 3.3 V logic pins and two
  resistors. Hobby projects have long shown that network cards accept it
  over a short cable, and the card's own transformer keeps the computer
  safe. Do not expect it to work over a long cable or with every card.
- **Some ports no longer speak 10 Mbit/s** (a few 2.5 and 10 Gbit ones).
  If no link comes up, try another computer or an old switch.
- **If there is a link but the wires are crossed,** the port usually sorts
  that out by itself. If it does not, swap to the white/green and green
  wires (pins 3 and 6).
- The chip only talks. It does not answer a ping.

## Tried in simulation

`sim/` holds a test bench for this directory (cocotb with Icarus Verilog,
the tools the rest of the repository uses):

```
source ~/mimic-tools/env.sh
make -C flow/fpga/de10_standard/sim        # about ten minutes
```

| Test | What runs | What it shows |
| --- | --- | --- |
| `selftest_through_the_header` | `sw/board/selftest.py`, unchanged, over SPI on `GPIO[0]` to `GPIO[3]` | Reset, clock, the four SPI pins and their directions are wired as this page says |
| `usb_demo_meets_a_computer` | `sw/board/usb_demo.py`, unchanged, with `attach=6`; a modelled computer on `GPIO[12]` and `GPIO[13]` | The pads are released and driven through the header as they should be; the pull-up pad switches; the computer reads this device's descriptors, gives it an address and configures it |
| `eth_demo_sends_udp` | `sw/board/eth_demo.py`, unchanged; what leaves `GPIO[14]` and `GPIO[15]` decoded as a network card would | Two frames with preamble and a right CRC-32, each a UDP packet with a right IP checksum and the expected text; the pair let go in between |

What is real in it: `de10_mimic.v`, the chip's Verilog, the header's pin
numbers, the SPI framing, both scripts. What is not: the PLL (replaced by
a 24 MHz clock), Quartus and its timing, the Pico, the cable, and the
computer. The modelled computer keeps USB's rules but is far more patient
and far quicker to retry than a real one.

Two of the three tests failed on their first run, each for a fault in a
program or driver that every earlier test had missed. The USB one: With every register access taking
as long as it does over SPI, the driver mistook two ends of packet for a
bus reset ("An end of packet taken for a reset" in
[docs/architecture.md](../../../docs/architecture.md)). The fix has one
consequence for the wiring: keep the Pico's SPI clock at 100 kHz or more
(`pico_fpga.connect()` uses 1 MHz).
The Ethernet one: the second packet came out as nonsense, because the
unsent rest of the first frame's last word led it ("Ethernet, sending" in
the same document).
