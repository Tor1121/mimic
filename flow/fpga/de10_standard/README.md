# Mimic on a DE10-Standard FPGA board

**On this board the chip was a USB keyboard at 12 Mbit/s for a Windows laptop, and it answered 300 of 300 pings over an
Ethernet cable.** The board runs the chip's own Verilog, unchanged, before any silicon exists.

| Date, 2026 | What ran on real wires | Result |
| --- | --- | --- |
| [December 21](#december-21-2026) | USB keyboard at full speed, 48 MHz | Typed on a Windows laptop |
| [December 21](#december-21-2026) | Ping at 48 MHz, a trial version with the receiver of today's chip | 300 of 300 answered |
| [December 21](#december-21-2026) | Ping at 40 MHz, through the store | 299 of 300 answered |
| [December 13](#december-13-2026) | Ethernet to an ordinary network adapter | The adapter took the chip's packets, and 299 of 300 pings were answered |
| [December 8](#on-the-board) | A USB device at low speed | The laptop found it, read the board's switches and set its lights |
| [December 8](#on-the-board) to [13](#december-13-2026) | UART and I2C with a Raspberry Pi Pico's own controllers, SPI, DMX512 and DALI against itself, the store | All ran |

These were earlier versions of the chip. Next are [three tests](../../../docs/bench-48mhz.md) with the chip as we submit it.
The rest of this page is the guide to repeat all of it.

<details>
<summary>How it was built, tried and recorded, step by step</summary>

This directory builds the chip's Verilog, unchanged, for a Terasic
DE10-Standard, so that it can be tried against real hardware (a computer's
USB port, to begin with) before any silicon exists.

For colour bars followed by stored text on the board's VGA connector,
see the [48 MHz VGA demonstration](vga/README.md). It has its own revision,
`de10_mimic_vga`. It has only been tried in simulation.

**Status: the five original steps have run on the board. Steps 1 to 3 on
December 8, 2026: the self-test and both demonstrations pass, and a
Windows laptop found the USB device and talked to it. Steps 4 and 5 on
December 13: the chip sent Ethernet packets to a real network adapter
over a real cable. The host composed ping replies and the earlier linked
queues carried 299 of 300. On December 21, at 48 MHz, the chip was a
full-speed USB keyboard on a Windows laptop, at 40 MHz the store path
carried 299 of 300 pings, and a trial version with the receiver of today's chip carried 300 of 300 at
48 MHz ("December 21, 2026", below). Next: [three tests](../../../docs/bench-48mhz.md) with the chip as we submit it.**

- *Compiled:* Quartus Prime 19.1 Lite built the project at the first
  attempt on December 7 ("Built", near the end). On December 8 the slide
  switches and five more LEDs were wired in for step 3, and the owner
  compiled and loaded that version the same evening.
- *Simulated:* the wrapper, with the chip inside it and a stand-in for the
  PLL, runs the scripts of steps 2 to 5 below through the header pins
  named on this page ("Tried in simulation", at the end). That found two
  faults before any hardware was involved.
- *On the board:* the project's owner loaded it on December 8 and ran
  steps 2 and 3 from a Raspberry Pi Pico. "On the board", near the end,
  has what was seen: a wiring fault in the first hour, and in the evening
  a fault in the USB driver that only a real computer could show.
- *On December 11 and 13:* the same owner, the chip as it had become by
  then. December 13 was the chip with the four changes of December 12,
  every script of this page on it, and Ethernet for the first time
  ("On the board"). Every header pin this page names has now met the
  board.
- *Not yet:* a logic analyser or an oscilloscope on any of it. What is
  recorded is what programs printed.

</details>

*New here? [docs/start-here.md](../../../docs/start-here.md) explains what
the chip is. This page assumes you have read it.*

## What you need

| | |
| --- | --- |
| The DE10-Standard, its power supply and its USB cable for the programming port | |
| Quartus Prime Lite (free), with Cyclone V device support | On your computer |
| A Raspberry Pi Pico (RP2040) with MicroPython | It plays the *host*: it loads programs into the chip over SPI |
| A USB plug with screw terminals | To connect two FPGA pins to a computer's USB port |
| Resistors: one 1.5 kΩ, two of about 33 Ω | For USB (step 3) |
| Jumper wires, a breadboard | Female-to-female wires go straight from the board's header pins to a Pico with pins |
| A multimeter | To check the header's pin numbers before wiring (see "The header") |
| For Ethernet (steps 4 and 5): an RJ45 breakout board with screw terminals, a short Ethernet cable, two resistors of about 47 Ω; for receiving also 100 Ω, 330 Ω, 1 kΩ, 2.2 kΩ and a 100 nF capacitor | A computer with an Ethernet port, or a USB-to-Ethernet adapter that still speaks 10 Mbit/s |
| Optional: a powered USB hub, a cheap logic analyser (8 channels, 24 MHz) | The hub keeps a wiring mistake away from the computer's own port; the analyser shows what is on the wires when something does not work |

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

### Finding pin 1 without a multimeter

Once the FPGA is loaded (step 1), the board can show which pin is pin 1:
`LEDR4` lights whenever `GPIO[0]`, header pin 1, is low.

1. Plug the Pico into the same computer as the board, so that the two
   share a ground through their USB cables.
2. Put a jumper wire on a GND pin of the Pico and touch its other end to
   each of the header's four corner pins. The corners are pins 1, 2, 39
   and 40, all signal pins, so this is safe.
3. The corner that lights `LEDR4` is pin 1. Pin 2 is across from it in the
   other row; odd pins run along pin 1's row, even pins along the other.

Before using pin 12 as ground (pin 11 beside it is 5 V), connect it to
pin 1 through a resistor of 1 kΩ or more. `LEDR4` on means it is ground;
on a wrong pin the resistor keeps the mistake harmless.

## Step 1: build and load the FPGA

1. Open `de10_mimic.qpf` in Quartus.
2. Processing > Start Compilation. It takes a few minutes. The design uses
   about 15% of the FPGA.
3. Look at the timing summary: the clock from the PLL should have positive
   slack at 24 MHz (about 13 ns of it). For this revision look for a
   generated clock period of 41.667 ns. Check setup and hold. Stop for
   missing clocks, unconstrained required paths or nonpositive margins.
   Select the USB programming cable attached to this board in Hardware
   Setup. Keep the serial port for the controller prompt.
4. Tools > Programmer. Click "Auto Detect" and pick `5CSXFC6D6`. Two devices
   appear, because the board's chip contains a processor as well as the
   FPGA. Select the FPGA one (`5CSXFC6D6`), "Change File", choose
   `output_files/de10_mimic.sof`, tick "Program/Configure", and press Start.

What you should see: `LEDR0` on (the PLL has locked), `LEDR1` blinking about
once a second (the clock is running), `LEDR2` on (out of reset; it goes off
while you hold `KEY0`). `LEDR5` to `LEDR9` show five of the chip's outputs
(GPIO9 and GPIO12 to 15) and are dark for now.

Leave `SW9` down until step 3 asks for it. While it is up, the chip's
inputs GPIO11 to 15 come from `SW0` to `SW4` and not from the header.

If Quartus says it cannot open the project because it may not write to the
project's database directory, the repository is probably inside a folder
that a file-sync service manages (OneDrive, Dropbox). Clone it to a plain
folder, such as `C:\work\mimic`, and open the project there.

For Ethernet later, the chip needs a 20 MHz clock instead of 24: change the
`CLOCK` parameter at the top of `de10_mimic.v` to `"20.000000 MHz"` and
compile again.

### 48 MHz bench revision

For the [Pico W bench session](../../../docs/bench-session.md), select
`de10_mimic_48` in Project > Revisions or run
`quartus_sh --flow compile de10_mimic -c de10_mimic_48` here. Check the derived
clock and timing (20.833 ns period, positive setup and hold slack) before
using `output_files/de10_mimic_48.sof`. Check LEDR0 (lock) and LEDR2 after loading.
On December 21 Quartus placed it with 2.188 ns of setup slack and
0.120 ns of hold slack over its four corners, and it ran on the board
("December 21, 2026", below). Check your own build all the same.

- The revision shares the original QSF and selects `MIMIC_48MHZ`.
  Leave the low-speed slew suggestions commented. The wrapper requests
  48 MHz from 50 MHz (ratio 24/25). The 600 MHz example above the
  parameter cannot make 48 MHz by integer division. The SDC keeps
  CLOCK_50 at 20 ns and derives the PLL clock and uncertainty. Its
  GPIO false paths give no evidence of USB electrical timing.
- LEDR1 is clock bit 24, now about 1.43 Hz. SPI reads allow at most
  6 MHz (clock / 8). Use the actual clock for program dividers and
  watchdog tick durations. Full speed needs four clocks per bit.
  Keep the original revision for 24 MHz low speed (16 clocks per bit)
  and the existing 20 and 40 MHz Ethernet settings.
- In `sim/`, `altera_pll_sim.v` selects the half-period. The existing
  `test_wrapper.py` assumes 24 MHz for its SPI half-period, USB peer,
  waits and Ethernet edge scaling. The default make also runs
  `make bench48` separately with 84 ns SPI half-periods and a four-clock
  USB peer. Only the 1-Wire test accelerates microseconds to one clock.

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
   (`pip install mpremote`), from the repository's `sw/` directory. (If
   Windows answers that `mpremote` is not a command, write `py -m mpremote`
   in its place.)

   ```
   mpremote mkdir :mimic
   mpremote cp mimic/__init__.py mimic/isa.py mimic/regs.py mimic/program.py mimic/host.py mimic/spi.py :mimic/
   mpremote cp -r mimic/drivers :mimic/
   mpremote cp board/programs.py board/selftest.py board/la_demo.py board/talk_demo.py board/pico_fpga.py board/usb_demo.py board/eth_demo.py :
   mpremote cp board/peer_demo.py board/witness.py board/wire_test.py board/window_demo.py :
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

If the identity is right and the test then says that a program memory
"does not read back", the wires are disturbing one another: the first
board session had exactly this, and so had the second ("On the board").
Keep the clock wire (GP18) and the chip-select wire (GP17) each a few
centimetres away from the two data wires and from each other, use a
second ground wire (another GND pin of the Pico to header pin 30), and
keep all of them short. On December 11 the second ground alone roughly
halved the wrong reads, and moving those two wires ended them.

To know and not guess, count. `wire_test.py` writes values to a register
that does nothing, reads them back, and counts the wrong ones: the two
values that came back right on that first session (few changes of level),
the two that did not (many), 600 random ones, and 100 reads of the identity
register, where nothing is written at all. It does so at 100 kHz, 1 MHz and
3 MHz and prints one row of a table for each:

```python
>>> import wire_test
>>> wire_test.run(pico_fpga.connect, "wires side by side, one ground")
| Wiring | SPI clock | identity wrong | few wrong | many wrong | random wrong |
| --- | --- | --- | --- | --- | --- |
| wires side by side, one ground | 100 kHz | 0 of 100 | 0 of 100 | 0 of 100 | 0 of 600 |
| wires side by side, one ground | 1 MHz | 0 of 100 | 0 of 100 | 0 of 100 | 0 of 600 |
| wires side by side, one ground | 3 MHz | 0 of 100 | 0 of 100 | 0 of 100 | 0 of 600 |
```

(The numbers above are what the reference model gives, which has no wires.
Under a row with wrong values it prints up to four of them, as written and
as read.) Change one thing about the wiring, run it again with a label that
says what, and compare the rows. Things worth a row each: the wires side by
side or apart; one ground wire or two; a resistor of 100 to 220 Ω in the
data wire (GP19) at the Pico's end, which slows the edge that does the
disturbing. Every count should be `0`.

### The chip records itself

With the same five wires and nothing more, a second script shows the chip
doing two things at once. One state machine sends eight bytes as a UART on
a pad. Another records that pad, as a logic analyser would, starting at the
first falling edge; two more lengthen its memory. The chip's loopback
stands in for the wire between them.

```python
>>> import la_demo
>>> la_demo.run(host)
896 samples of pad 4, one every 8 clocks, from the first falling edge
start 0 1 2 3 4 5 6 7 stop
________--____--__--   0x48 'H'
__--____--__----__--   0x69 'i'
...
the recording reads b'Hi Mimic': what was sent
True
```

Each line is one byte as recorded: two characters a bit, `_` for low and
`-` for high, the start bit first and the stop bit last. The bytes are read
from the samples by a decoder in the script, which knows nothing of the
chip.

`la_demo.run(host, save="la.vcd")` also writes the recording to the Pico as
a waveform file. `mpremote cp :la.vcd .` brings it to the computer, where
PulseView, GTKWave or Surfer open it (a UART at 375,000 baud).

To record a signal of your own, bring it to a chip pad on a jumper wire
(3.3 V only) and call, for chip pad 5 (`GPIO[15]`, pin 18 of the header):

```python
>>> samples = la_demo.record(host, pin=5, trigger="rising")
```

It returns `None` if the edge never came. [logic-analyser.md](../../../docs/logic-analyser.md)
says how many samples there are and how fast they can be taken.

### The chip talks to itself

A third script, still with nothing more wired, has the machines play both
ends of three buses. Each end runs the program and the driver it would use
on a real bus, and the chip's loopback is the wire:

```python
>>> import talk_demo
>>> talk_demo.run(host)
SPI: a controller and a target exchanged three bytes each way, three times: correct
DMX512: a desk sent the levels [10, 128, 255, 0] and a receiver took them: correct
DALI: a controller set a lamp to 77, 200 and off, and the lamp answered [77, 200, 0] when asked; nobody answered for a lamp that is not there: correct
True
```

The DALI part is the one to look at. Two machines are a lighting
controller and two are a lamp, all on one pad, at DALI's real speed of
1,200 bits a second. The lamp must begin its answer between 5.5 and
10.5 ms after the question. The Pico reads the question over SPI and tells
the lamp's sender what to answer, and the sender's program keeps the time.
The last question goes to a lamp that does not exist. That nobody answers
is also timed by the chip: the Pico counts the rounds of the receiver's
stall watchdog, so the script uses no clock of the Pico's at all. A line
that does not end in "correct" says what was sent and what came back.

**If the SPI line comes out wrong, copy `board/programs.py` to the Pico
again.** Until December 12 the target's program had a fault, and on
December 11 it read one bit wrong on the board, twice. That program
looked at chip select whenever the clock had been quiet for a while; if
the controller started a byte at the wrong moment of that look, the
target was late with the second bit of the byte and the controller read
the first bit again. On the reference model that happened at 7 of every
24 possible moments, with the bytes the board gave ("On the board",
December 11). The corrected program is right at every moment on the
model, and on the board on December 13 it was right both times it ran.

### The chip talks to the Pico's own UART and I2C

*Run on the board on December 11, 2026: every line correct ("On the
board"). It also runs on the model, with the script as slow as a Pico
makes it (`sw/tests/test_peer_demo.py`).*

In everything above the chip was at both ends of the wire. Here the other
end is hardware nobody on this project made: the UART and the I2C
controller inside the Pico's own chip, used through MicroPython's
`machine.UART` and `machine.I2C`. The Pico goes on being the chip's host
over SPI as well.

Six more wires and two resistors, all 3.3 V. The SPI wires stay.

| From | To | What |
| --- | --- | --- |
| Pico GP5 (pin 7) | header pin 13 (`GPIO[10]`, chip pad 0) | UART: the chip sends, the Pico receives |
| Pico GP4 (pin 6) | header pin 14 (`GPIO[11]`, chip pad 1) | UART: the Pico sends, the chip receives |
| Pico GP6 (pin 9) | header pin 17 (`GPIO[14]`, chip pad 4) | I2C data (SDA) |
| Pico GP7 (pin 10) | header pin 18 (`GPIO[15]`, chip pad 5) | I2C clock (SCL) |
| 2.2 kΩ | between header pin 17 and 3.3 V (header pin 29) | pull-up for SDA |
| 2.2 kΩ | between header pin 18 and 3.3 V | pull-up for SCL |

The two resistors are part of I2C: nobody on an I2C bus ever drives a wire
high. Each side only pulls it low or lets go, and the resistor brings it
back up. Without them the wires stay wherever they were left.

```python
>>> import pico_fpga, peer_demo
>>> host = pico_fpga.connect()
>>> peer_demo.run(host)
peer_demo: the chip at 24000000 Hz against the Pico's own UART and I2C
sha256 ................ peer_demo.py
  (six more lines like it)
UART 9600: the chip sent 12 bytes, the Pico's UART received them: correct
UART 9600: the Pico's UART sent 16 bytes, the chip received them: correct
UART 115200: the chip sent 12 bytes, the Pico's UART received them: correct
UART 115200: the Pico's UART sent 16 bytes, the chip received them: correct
I2C 100 kHz: the Pico finds one device, at 0x42: correct
I2C 100 kHz: the Pico wrote 4 bytes, the chip has them: correct
I2C 100 kHz: the Pico read 4 bytes that the chip had ready: correct
I2C 100 kHz: the Pico read register 0x10 as from a sensor: correct
I2C 100 kHz: with nothing ready the Pico reads ff: correct
I2C 100 kHz: nobody answers at 0x43: correct
  (the last five again at 400 kHz)
True
```

One part at a time, with only its wires in place:
`peer_demo.run(host, parts=("uart",))` or `parts=("i2c",)`.

| If it says | Look at |
| --- | --- |
| "the Pico's UART received nothing" | the wire from header pin 13 to Pico pin 7 |
| "the chip received nothing" | the wire from Pico pin 6 to header pin 14 |
| both of those | the two UART wires may be on each other's pins |
| "the Pico finds devices at no address" | the two I2C wires and the two resistors; each resistor goes from its wire to 3.3 V, not to ground |
| an error from MicroPython that names a timeout, in the I2C part | SCL is held low or has no pull-up |
| wrong bytes at 115,200 and right ones at 9,600 | long wires side by side: the same cure as for SPI, a ground wire near them and some distance between them |

The lines that begin with `sha256` name the files on the Pico, so the
printout says which code made it. Keep the whole printout: copied into
[witness/](witness/README.md), it is the record of the run.

### FIFO data on four lines

*Run on the board on December 11, 2026: no word wrong ("On the board").
The Pico's program is also run against the chip's Verilog in simulation,
pin to pin (`driven_by_a_pico_s_pio` in `test/test.py`;
`sw/tests/test_pio_port.py`).*

The chip can take the data of its FIFOs four bits to an SPI clock
([docs/registers.md](../../../docs/registers.md), "SPI framing"). The
Pico's SPI controller has one line each way, so for this the Pico drives
the port from one of its own PIO machines (`sw/board/pio_port.py`). The
FPGA must be built from a source that has the four lines, so compile and
load again (step 1) if your build is older.

The four SPI wires and the ground stay where they are. Six more:

| Pico | Header | What it carries |
| --- | --- | --- |
| GP20 (pin 26) | `GPIO[20]`, pin 23 | bit 1 of a half byte written (the chip's GPIO11 in) |
| GP21 (pin 27) | `GPIO[21]`, pin 24 | bit 2 written (GPIO12 in) |
| GP22 (pin 29) | `GPIO[22]`, pin 25 | bit 3 written (GPIO13 in) |
| GP13 (pin 17) | `GPIO[26]`, pin 31 | bit 0 of a half byte read (GPIO8 out) |
| GP14 (pin 19) | `GPIO[27]`, pin 32 | bit 1 read (GPIO9 out) |
| GP15 (pin 20) | `GPIO[4]`, pin 5 | bit 2 read (GPIO10 out) |

MOSI is bit 0 of a half byte written and MISO is bit 3 of one read. `SW9`
must be down. Copy the file (`mpremote cp board/pio_port.py :`) and run:

```python
>>> import pio_port
>>> host = pio_port.connect()
>>> pio_port.check(host)
```

What you should see:

```
1 line: 0 of 200 words wrong
4 lines: 0 of 200 words wrong
True
```

Each count is of 200 random words written into a FIFO, moved to the other
FIFO by a four-instruction program in the chip, and read back.

| If it says | Look at |
| --- | --- |
| "MicroPython assembled the port's program differently" | Nothing on the board. The Pico's assembler and the one the program was tested with disagree; the program must not be used until that is understood |
| words wrong on one line as well | the four SPI wires and the ground, as in step 2 (`wire_test.py` counts them more finely) |
| one line right, four lines wrong | the six new wires. One of the three for reading left out reads as 0 at the Pico, so the word that came back has the same bit missing from every half byte. One of the three for writing left out leaves an input of the FPGA open, and the same bit of every half byte is then whatever that input picks up |

`host` is an ordinary host from here on: every script of this page runs on
it as on `pico_fpga.connect()`'s, on one line until `SYSCFG` is told
otherwise (`host.bus.write(pio_port.R.SYSCFG, pio_port.FOUR_LINES)`).

### The store

*Run on the board on December 11, 2026, when the store had one half: all
four parts correct ("On the board"). The second half and the fifth line
below have not been on the board. It also runs on the model behind its SPI port, with the script
as slow as a Pico makes it (`sw/tests/test_store_demo.py`).*

The store is the chip's memory: 2,048 words in two halves
([docs/registers.md](../../../docs/registers.md), "The store"). The FPGA
must be built from a source that has it, so compile and load again if the
board still holds an older build, and copy `sw/mimic/` to the Pico again
as well: the script needs register names that an older copy does not
have. Nothing is wired beyond step 2.

Copy the file (`mpremote cp board/store_demo.py :`) and run:

```
>>> import pico_fpga, store_demo
>>> host = pico_fpga.connect()
>>> store_demo.run(host)
```

It prints which files are on the Pico and then one line for each of five
things, each ending in "correct":

| Line | What happened inside the chip |
| --- | --- |
| memory | every one of the 2,048 words was written and read back, twice, the second time with every bit the other way round |
| streams | 60 words went from the store into a machine's queue, through a three-instruction program, and from its other queue back into the store at another place, while the script did nothing |
| look-up | a program asked the store for the word at an address, 24 times by the word and 24 by the byte, and got what the store holds |
| pages | the script put a machine into one page of the store; the program there asked for another page by itself; the second page found X as the first had left it |
| upper half | streams, look-up and pages again in the second half, and the first half kept its words |

The memory part takes about eight thousand register accesses, a few
seconds from a Pico. A line that does not end in "correct" says what was
wrong: which word came back changed and how, how many words of a stream
had not arrived, which address got which answer.

### The four changes of December 12

*Run on the board on December 13, 2026: every part correct, the one with
the switches too ("On the board"). It also runs on the reference model
through its SPI port (`sw/tests/test_window_demo.py`).*

Build and load the FPGA again if it still holds the December 11 build.
Keep the wires of step 2. Copy the library again as in step 2 and, from
`sw/`, copy the files for this test if they are not already on the Pico.

```
mpremote cp board/pico_fpga.py board/witness.py board/wire_test.py board/window_demo.py :
```

At the Pico prompt, type

```
>>> import pico_fpga, window_demo
>>> host = pico_fpga.connect()
>>> window_demo.run(host)
```

After the file names and their SHA-256 marks, expect this on good wires.

```
| Filter | identity wrong | few wrong | many wrong | random wrong |
| --- | --- | --- | --- | --- |
| on | 0 of 100 | 0 of 100 | 0 of 100 | 0 of 600 |
| off | 0 of 100 | 0 of 100 | 0 of 100 | 0 of 600 |
filter: both rows clear: correct
waits: lost 0 of 200 divider writes and 0 of 20 program words: correct
match: each of three combinations seen twice and only then: correct
writes: 24 addresses on each of two machines, host and program read the new word: correct
True
```

The two rows count the same words on the same wires. “Few” and “many”
mean few and many changes of level on the data wire. The script puts
the filter back on. Two clear rows alone cannot tell whether there
were any spikes to catch.

During `waits`, machine 0 keeps asking for page 0 while the Pico writes
to machines 2 and 3. In `match`, the chip reads its own outputs back.
One machine puts all eight combinations on GPIO12 to GPIO14. Another
waits on pin 26 and records the pads each time they match. In `writes`,
machines 0 and 3 each write 24 words, including addresses 0 and 1023.
Each time the program asks for the word straight after writing it.
The Pico reads the same address.

To repeat just one part, give its name, as in
`window_demo.run(host, parts=("waits",))`. One extra part needs a hand
at the board. Put SW9 up and SW0 to SW4 down, then type

```
>>> window_demo.run(host, parts=("switches",))
```

SW9 up connects SW0 through SW4 to the chip's inputs GPIO11 through
GPIO15. When asked for **10101**, raise SW4, SW2 and SW0. Leave SW3 and
SW1 down. LEDR9, the chip's GPIO15 output, should light. Lower SW0
and the light should go out. Expect
`switches: LEDR9 went on and off: correct` and `True`.
Put SW9 down again afterwards.

| If it says | Look at |
| --- | --- |
| `filter` reports wrong words | Compare the two rows. If “many” is worse with the filter off, separate the clock and data wires and check both grounds. |
| `SYSCFG` read a different value | Check the FPGA build and repeat the self-test in step 2. |
| `waits` lost writes | Check the two filter rows first. With clean wires, check that the build lets a host write wait during a page swap. |
| `match` missed a value or recorded another | Check the pads printed and the comparison in `PIN_MATCH`. A low pad counts too. |
| `never saw 10101` | Check SW9 and read SW4 to SW0 in that order. |
| `never went away` | Move one of SW0 to SW4 while LEDR9 is on. Both waits have a limit. |
| `writes` gives an address | Compare the word written with what the host or program got. Check that the build has `WRITES` in `STREAM_RX` and the Pico has the matching `regs.py`. |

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
| Windows | Device Manager, under "Universal Serial Bus devices" (or "Other devices": see the table of drivers below) |
| macOS | System Information > USB |

Seeing it listed with its name means the computer reset it, gave it an
address and read its descriptors, with every answer sent by the four state
machines inside the FPGA at USB's timing.

What the Pico prints tells you how far the computer got. Each `request`
line is one question from the computer, as its eight bytes, and the
address the device had when it came:

| On the Pico | Meaning |
| --- | --- |
| `bus reset` once, then nothing | The computer does not see a device. D- is not being pulled high: "If it does not appear", below |
| `request 80 06 00 01 ...` at `address 0`, a reset, `request 00 05 ...` | The computer has found the device, read the start of its description and is giving it an address |
| Requests at the new address, with no reset between them | The address took. From here on the computer reads the rest and picks a driver |
| The same few lines again and again, each time with the next address | The computer got no answer at the new address and is starting over. This is what the owner's laptop did on the first evening, and the driver was changed for it ("On the board") |

### Switches and lights from the computer

The device also does something: a program on the computer reads the
board's switches and sets its LEDs through it. Leave the Pico's script
running, and:

1. Push `SW9` up. `SW0` to `SW4` are now the chip's inputs GPIO11 to 15.
2. On the computer, once: `pip install pyusb libusb-package`.
3. From the repository's `sw/pc` directory: `python usb_panel.py`

```
switches 00000 -> lights 00000
switches 00101 -> lights 00101
```

Move `SW0` to `SW4`. `LEDR5` to `LEDR9` follow, a line appears on the
computer, and two on the Pico (`the computer reads the switches: 00101`,
`the computer sets the lights: 00101`).

Nothing on the board connects a switch to its LED. The path is: switch,
chip input, the Pico reading it over SPI, a USB packet sent by the state
machines, the program on the computer, a USB packet back, the Pico, chip
output, LED. Stop the program on the computer and the lights stay as they
are, whatever the switches do.

| Command | What it does |
| --- | --- |
| `python usb_panel.py` | Each light follows its switch |
| `python usb_panel.py read` | Prints switches and lights once |
| `python usb_panel.py set 21` | Sets the lights to a number (`0b10101` also works) |
| `python usb_panel.py count` | Counts upwards on the lights |

How it works: a USB device talks through numbered channels called
*endpoints*, and every device has endpoint 0, which carries short
question-and-answer exchanges called *control requests*. The computer used
them above to read the descriptors. This device adds two of its own:
"read" (answer: the switches and the lights) and "write" (the lights). A
keyboard needs a second endpoint, which does not fit in the chip's four
machines ([usb-notes.md](../../../docs/usb-notes.md) has why); two more
requests on the endpoint that is already there cost nothing.

What to expect from each system:

| System | Driver |
| --- | --- |
| Windows 8 or later | None to install. The device tells Windows that the WinUSB driver it already has will do, and should appear in Device Manager under "Universal Serial Bus devices". If it sits under "Other devices" with a warning sign instead, install WinUSB for it once with [Zadig](https://zadig.akeo.ie) |
| Linux | None, but an ordinary user may not open a USB device: run the program with `sudo` |
| macOS | None |

The Windows row has been seen: on the owner's laptop the program opened
the device with nothing installed but the two Python libraries, which it
can only do once Windows has loaded WinUSB. So Windows does ask a
*low-speed* device which driver it wants, as Microsoft's documentation
says it does for any USB 2.0 device. Linux and macOS have not been tried.
Each request takes the Pico a few rounds of its loop, so the lights follow
a switch after a tenth of a second or so, not at once.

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

No 1.5 kΩ resistor at hand? Three of 1 kΩ make one: two side by side
(500 Ω together) and the third in a row with them. That is what the
owner's first try used.

### If it does not appear

In rough order of likelihood:

1. **Wiring.** D+ and D- swapped is the classic. The pull-up must be on D-.
   The chip can tell you what it sees on the two wires, which saves a
   multimeter. Stop the script (Ctrl-C) and type:

   ```python
   >>> from mimic import regs as R
   >>> usb_demo.pull_up(host, 6, True)         # if the resistor is on header pin 19
   >>> bin(host.bus.read(R.PINS) & 0x4C)
   ```

   | Answer | Meaning |
   | --- | --- |
   | `'0b1001000'` | Right: the pull-up pad is high, D- is high, D+ is low |
   | `'0b1000000'` | The pad is high and D- is not: the 3.3 V stops somewhere between header pin 19, the resistor and header pin 16. Move the wire of pin 16 along that path, one joint at a time, and read again |
   | `'0b1000100'` | D+ is high and D- is not: the two are swapped |
   | `'0b1001100'` | Both high: the plug's cable does not reach a computer (hub, cable, the G wire) |

   On the owner's first try this read `'0b0'` with the mask for the two
   USB wires alone, and the cause was on the breadboard.
2. **The hub, or the port.** In simulation the programs take a line as
   bad as USB allows, with or without a hub in between. A real line has not
   been tried. If it fails through the hub, try a port directly on the
   computer, and the other way round; a difference between the two is
   worth knowing about.
3. **The Pico answering too slowly.** The state machines answer every
   packet in time by themselves, but the *content* of an answer comes from
   the Python on the Pico. A computer waits for content (the device says
   "not yet" by itself, as often as it is asked), so slowness alone is not
   a fault. The one place where it was, the change of address, is now done
   by the chip ("On the board").
4. **Edges that are too sharp.** See the last lines of `de10_mimic.qsf`.
5. **Something we have not thought of.** This design has met one real
   computer, through one hub. The logic analyzer on D+ and D- (PulseView decodes
   USB low-speed) will show what was actually sent, and that capture is
   exactly what is needed to fix it.

Whatever happens, keep the Pico's printout and, if possible, a logic
analyzer capture: the two together are what a fault is found from.

## Step 4: Ethernet packets on a real cable

*Run on the board on December 13, 2026: a link at 10 Mbit/s, frames
counted by the computer's adapter with none in error, and the packets'
text read by a program on the computer ("On the board").*

The chip sends 10 Mbit Ethernet (receiving is step 5). For this step the
FPGA must be built with the 20 MHz clock (step 1, last paragraph).

You need two resistors of about 47 ohms and a way to reach the wires of an
Ethernet cable. The easy way is an *RJ45 breakout board*: a socket with a
screw terminal for each of its eight contacts, numbered like the plug's
pins. An ordinary, short cable (a metre or two) then goes from the socket
to the computer. Of the eight terminals two are used:

```
   GPIO[14] (header pin 17) ----[ 47 ohm ]---- terminal 1
   GPIO[15] (header pin 18) ----[ 47 ohm ]---- terminal 2
```

Without a breakout board, cut a cable in the middle and strip one end:
pin 1 is the white/orange wire and pin 2 the orange one (white/green and
green on a cable with the other colour scheme, T568A; pins 3 and 6, used
in step 5, are white/green and green, or white/orange and orange).

Plug the cable into a computer's Ethernet port, not into a switch you care
about. A USB-to-Ethernet adapter does as well, if it still speaks 10 Mbit/s
(one sold as "10/100/1000" does). On the Pico:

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
- The chip only talks in this step. Step 5 makes it listen.

## Step 5: answering a ping

The host reads the request and composes the reply. The chip sends it.

*Run on the board on December 13, 2026, with the circuit below as drawn
and no Schmitt trigger: 299 pings of 300 answered ("On the board"). Measure
the resting level before you plug the cable in. On that evening it was
2.73 V at first, where about 1.0 V belongs, because a resistor from a
strip marked 2.2 kΩ was 220 Ω, and at that level the chip hears nothing
at all.*

Build the FPGA with a 40 MHz clock: `CLOCK` at the top of
`de10_mimic.v` set to `"40.000000 MHz"`. The receiver looks at the line on
both edges of the clock, eight times in each 100 ns bit, and 20 MHz gives
it only four.

**Which wires.** Step 4 sends on pins 1 and 2 of the plug. The computer's
port notices that and sends on the other pair, pins 3 and 6: terminals 3
and 6 of the breakout board. Those two are the receive line.

**The receive circuit.** What arrives is not a logic signal. The
computer's port drives the pair through a small transformer: the two
wires swing against each other by about 2.5 V each way, and neither is
tied to our ground. The circuit gives the pair a resting level a little
below the FPGA pin's switching point (about 1.4 V), so that a silent line
reads 0 and a signal swings the pin well to both sides of it:

```
                          about 1.0 V
   3.3 V ---[ 2.2 k ]---+---[ 1 k ]--- GND
                        |
                        +---[ 100 nF ]--- GND
                        |
   terminal 6 ----------+
                        |
                     [ 100 ohm ]          (the cable expects this across the pair)
                        |
   terminal 3 ----------+---[ 330 ohm ]--- GPIO[16] (header pin 19, chip GPIO6)
```

The 330 ohm resistor limits the current when the signal swings past 3.3 V
or below ground, where the board's protection diodes take over. Parts: one
100 ohm, one 330 ohm, one 1 k, one 2.2 k, one 100 nF capacitor. Keep the
wires short. (If the 1.5 k resistor of step 3 is still on `GPIO[16]`, take
it off.)

If you have a Schmitt-trigger buffer (74LVC1G17, or one gate of a 74HC14
followed by another to undo its inversion) put it between the 330 ohm
resistor and the pin and make the resting level 1.6 V (two equal
resistors): its two switching points on either side of the resting level
keep noise on a silent line from looking like edges. That is the better
circuit.

Copy `board/eth_ping.py` to the Pico as well (step 2). Update
`board/programs.py` and `mimic/drivers/ethernet.py` together with it.
Then run

```python
>>> import pico_fpga, eth_ping
>>> host = pico_fpga.connect(clk_hz=40000000)
>>> eth_ping.run(host)
answered ARP from 169.254.77.1
answered ping from 169.254.77.1
```

On the computer, give the port an address next to the chip's and ping:

```
sudo ip addr add 169.254.77.1/16 dev eth0       # Linux; the port's name varies
ping 169.254.77.77
```

(Windows and macOS give a port without a network a `169.254` address by
themselves after about a minute; `ping 169.254.77.77` then works as it
is.)

Look for a reply once a second. The current script rearms reception
before composing each reply, including the ARP answer. It can receive
one frame during transmission. The [new path](../../reports/ping-second-reply-2026-12-17.md)
has been checked in the model and Verilog replay. The cable results
below used the earlier FIFO path (`store=False`).

**At 48 MHz,** the clock of the USB keyboard, use the image `de10_mimic_48` and
[`eth_ping48.py`](../../../sw/board/eth_ping48.py) instead. The wires are the same.
[Three tests at 48 MHz](../../../docs/bench-48mhz.md) has the commands. A test runs it on
the chip's model and beside its Verilog. It has not run on the board with this chip yet.

What can go wrong, most likely first:

- **Nothing is answered, but step 4 worked.** The receive circuit. Look at
  `GPIO[16]` with the logic analyzer while the computer pings: there should
  be bursts of pulses 50 and 100 ns wide (a 24 MHz analyzer shows only that
  something is there; a 100 MHz one shows the bits). No bursts: wrong
  pair, or the resting level is above the pin's switching point. Bursts
  all the time, also when nothing is sent: the resting level is too close
  to the switching point; lower it (1.5 k in place of 2.2 k raises it,
  3.3 k lowers it).
- **`answered ARP` but never `answered ping`.** The ARP question is 60
  bytes, a ping 98: longer frames need the receiver to follow the
  computer's clock for longer, and a line that is nearly good enough
  shows here first. `eth.poll()` returns `(frame, False)` for a frame that
  arrived damaged; count those.
- **Some pings go unanswered.** The store holds one frame of up to
  1,518 bytes including FCS. Even a frame for somebody else occupies
  it until the host reads and rearms. Replies must fit 100 bytes before
  FCS. Use the default ping size.

## Built

The project was compiled on December 7 by the project's owner with
Quartus Prime 19.1 Lite, as it is in this directory, on the first attempt,
and again on December 8 after the chip's Verilog had changed (the figures
are those of December 8):

| | |
| --- | --- |
| Logic | 6,225 ALMs, 15% of the 5CSXFC6D6 |
| Registers | 5,231 |
| Block memory | none: the program memories are registers here |
| Pins, PLLs | 51, 1 |
| Timing at 24 MHz, slow model at 85 C | 13.7 ns of slack; Quartus gives the fastest clock of this layout as 36.2 MHz |

Step 5 needs 40 MHz (a period of 25 ns). The 36.2 MHz above does not show
that this fails, since Quartus works only as hard as the target asks. So
the owner compiled it at that target too, on December 8 (the `CLOCK`
parameter at 40 MHz, nothing else changed): 6,241 ALMs, and the fastest
clock of that layout is 45.7 MHz in the slow model at 85 C, which leaves
about 3 ns of the 25. That build was not loaded.

That was before the switches and `LEDR5` to `LEDR9` were added on
December 8 (eleven more pins, a five-bit selector); the figures will
differ by a little.

It was loaded onto the board on December 8, and the version with the
switches was compiled and loaded that evening (its figures were not
noted); "On the board" has what was seen.

## On the board

December 8, 2026, by the project's owner: a DE10-Standard, a Raspberry Pi
Pico with MicroPython on jumper wires, the 24 MHz build.

| What | Result |
| --- | --- |
| Loaded | `LEDR0` on, `LEDR1` blinking, `LEDR2` on; `LEDR4` lit when header pin 1 was pulled low. Clock, PLL, reset and the first header pin are where this page says |
| Self-test, first try | The identity register read right; then "program memory 0 does not read back" |
| What it was | Simple values written to a register came back right (0x00010000, 0xFFFFFF00); values with many changes of level did not (0x12345600, 0xA5A5A500), and SPI ten times slower was no better. The data wire lay beside the clock wire, and each of its edges could put a spike on the clock that the chip took for a clock edge |
| After moving the clock wire away and adding a second ground | 600 of 600 random values written and read back at 100 kHz, 200 of 200 at 1 MHz |
| `selftest.run(host)` at 1 MHz | "UART loopback through two state machines: 8 bytes, all correct", `True` |
| `la_demo.run(host)` | 896 samples recorded; "the recording reads b'Hi Mimic': what was sent", `True` |
| `talk_demo.run(host)` | SPI, DMX512 and DALI each "correct", `True` (on a freshly reset chip: see below) |

The same evening, step 3: the build with the switches, the USB plug in a
hub on a Windows laptop, D+ and D- straight to header pins 15 and 16 (no
33 Ω resistors were at hand), and the pull-up, made of three 1 kΩ
resistors, on header pin 19 (`attach=6`).

| What | Result |
| --- | --- |
| First try | `bus reset` once, then nothing, and no device on the laptop. The chip's own reading of the two wires (`PINS`) showed D- low with the pull-up on: a connection on the breadboard |
| With that mended | The laptop found the device, read the first packet of its description, gave it an address, asked again at that address, and started over: addresses 21, 22, 23, 24, the same four requests each time |
| What it was | The chip heard requests at the new address, but answered them at the old one for some milliseconds more, because the Pico made that change. The laptop asked sooner. Now the chip makes the change itself ([usb-notes.md](../../../docs/usb-notes.md#december-8-evening-the-first-real-computer)) |
| With the new driver (two files on the Pico; the FPGA as it was) | One address (29) and no reset after it; nineteen requests, among them `80 06 ee 03`, which is Windows asking the device which driver it wants; then the program's requests |
| `py sw\pc\usb_panel.py` | `switches 00000 -> lights 00000`, then a line for each of eight changes of `SW0` to `SW3`, up to `01111` and back, each with the lights equal to the switches, and `LEDR5` to `LEDR8` lit as printed |
| `usb_panel.py count` | The lights counted from 00000 to 11111 twice and went on, 66 steps without a miss, each one a line on the Pico as well, and `LEDR5` to `LEDR9` counted with them |
| `usb_panel.py set 21`, then `read` | `lights 10101`; `switches 00000  lights 10101` |

Nothing was installed on the laptop but the two Python libraries.

Three things the session found that no simulation had:

- **The chip takes one noisy sample of its SPI clock for an edge.** The
  SPI port looks at the clock pin once every chip clock and calls a 0
  followed by a 1 a rising edge, so a spike that happens to be there at
  one look counts. Jumper wires are a harsh case, and tidier wiring cured
  it here, but a board's traces can do the same. A filter that asks for
  two looks alike makes the chip indifferent to it. The chip has
  [such a filter](../../../docs/registers.md) now.
- **The scripts did not survive being run one after another.**
  `talk_demo` after `la_demo` waited for ever, because `la_demo` left two
  FIFOs linked; and where it should then have said "nothing arrived", it
  crashed, because MicroPython has no `TimeoutError`. Every simulated test
  had begun with a reset chip. Both are fixed (each script now begins
  with `host.clear()`), and a test runs the scripts back to back.
- **A real computer is in more of a hurry than the modelled one, and the
  Pico is slower than the modelled driver.** The USB device's change of
  address was left to the Pico, which needs a few milliseconds for it;
  the tests' driver did it in no time. With the model's driver slowed to
  the Pico's 200 µs a register access, the model fails where the bench
  did. The change of address is now made by the chip's program, and that
  slowed driver is a test.

### December 11, 2026

The same board and Pico, the 24 MHz build of `main` (the chip with the
store and the four data lines), by the project's owner. The printouts are
in [witness/](witness/README.md), except where the table says otherwise.

First the SPI link, which was bad again. Each row is the same count: 50
reads of a program memory, then `wire_test.py` at 100 kHz, 1 MHz and 3 MHz.

| Wiring and build | Program reads wrong | Random values wrong, of 600, at the three speeds |
| --- | --- | --- |
| Six jumper wires lying together, one ground | 30 of 50 | 116, 76, 90 (and the identity register 2 of 100 at each speed) |
| The same with a second ground wire | 13 of 50 | 22, 15, 15 |
| The same wires, the build with the spike filter (branch `exp/spi-filter`, the chip as it was before the store) | 0 of 50 | 0, 0, 0 |
| The same wires, the build of `main` again | 20 of 50 | 34, 31, 24 |
| The clock wire and the chip-select wire moved away from the data wires | not counted | 0, 0, 0 |

The first three rows are numbers the owner reported during the session;
their printouts were not kept. The last two are in
`witness/2026-12-11-spi-link.txt`. Earlier the same evening, with the
wires held together in a hand, three runs had counted nothing wrong; lying
on the table the same wires gave the first row. Nobody measured why.

Then, on the clean link:

| What | Result |
| --- | --- |
| `selftest.run(host)`, `la_demo.run(host)` | Correct, `True` |
| `talk_demo.run(host)`, twice | DMX512 and DALI correct. SPI wrong both times, one bit in the first three bytes each time: `\x0f\x80>` and `\x0f\xc0~` read where the target gave `\x0f\x80~` |
| `peer_demo`, the UART part: the Pico's own UART on two more wires | The chip sent 12 bytes and received 16, at 9,600 and at 115,200 baud: correct, `True` |
| `peer_demo`, the I2C part: the Pico's own I2C controller, two wires and two 2.2 kΩ pull-ups | Found at 0x42 and nowhere else; written, read, read as a sensor's register, read with nothing ready; at 100 kHz and at 400 kHz: correct, `True` |
| `store_demo.run(host)` | Memory, streams, look-up and pages each "correct", `True` |
| `pio_port.check(host)`, six more wires | "1 line: 0 of 200 words wrong", "4 lines: 0 of 200 words wrong", `True` |

What the session showed:

- **Two more protocols have met hardware that is not ours**: the UART and
  the I2C controller inside the Pico's own chip. Before this evening only
  USB had (the laptop of December 8); everything else on the board had
  the chip at both ends.
- **The spike on the SPI wires is not only the clock's.** The wrong reads
  were the status byte shifted by a bit or two, and writes were lost
  whole: the chip was beginning a transaction again in the middle of one.
  That needs a spike on the clock or on chip select, and moving both
  wires is what cured it. How fast the SPI clock ran made no difference:
  100 kHz was as bad as 3 MHz.
- **The filter does what it was proposed for.** On wires that made the
  chip of `main` fail about one program read in three, the build that asks for two looks
  alike failed none, and `main` failed again when it came back. That is
  one board and one evening, and the filter build is the chip of
  December 10, before the store; it was the reason to put the filter
  into the chip, where [it is now](../../../docs/registers.md).
- **An example program was wrong, and its test could not see it.** The
  SPI target of `talk_demo` is late with a bit when the controller starts
  a byte at certain moments. The test on the model started every byte at
  one moment, a good one; the pass of December 8 was luck. With the
  host's writes moved by 6 and by 10 clocks the model gives the board's
  two wrong lines exactly, and it is wrong at 7 of the 24 moments a byte
  can start at (`sw/tests/test_witness.py`, which keeps that program).
  The chip does what the model says in both cases: the fault was the
  program's. It was corrected the next day, and the tests of the target
  now try every length of pause and every moment
  (`sw/tests/test_spi_target.py`).
- **The store ran outside simulation for the first time.** On an FPGA the
  memory itself is the FPGA's, not the IHP block of the chip, so this is
  the engine around the memory and the host's way to it: streams with the
  host silent, a program looking words up, a program asking for its next
  page.

### December 13, 2026

The same board, Pico and owner; `main` with the four changes of
December 12 (the host write that waits, the pin comparator, the spike
filter in the host port, a program writing the store). Three builds were
loaded in turn: 24 MHz, 20 MHz for sending Ethernet, 40 MHz for
receiving it (3.658 ns of setup slack in Quartus's slow model, of 25).
The printouts are in [witness/](witness/README.md).

| What | Result |
| --- | --- |
| `wire_test.py` with the five wires lying together and one ground, the filter on (it is on from reset in this chip) | no value wrong, at 100 kHz, 1 MHz and 3 MHz |
| The same wires, the filter switched off | 4 values wrong of 1,800 the first time; none of 9,000 the second |
| The data wire twisted round the clock wire, filter off and on | none wrong either way |
| `selftest`, `la_demo`, `talk_demo` twice, `store_demo` | every line correct, `True`. **The SPI part of `talk_demo`, wrong twice on December 11, was right twice** with the corrected program |
| `peer_demo`: the Pico's own UART and I2C | correct at 9,600 and 115,200 baud and at 100 and 400 kHz, after two UART wires were put on their pins |
| `pio_port.check`: FIFO data on four lines | none of 200 words wrong on one line or on four, after one wire was put on its pin |
| `window_demo`: the four changes | host writes during a page swap: none of 200 lost. The pin comparator: three combinations of pads, each seen when it came and at no other time. A program writing the store: 24 addresses on each of two machines. The comparator on the board's switches: `LEDR9` on at `10101` and off again |
| Step 3 again, with 33 Ω in each data line, 1.5 kΩ and a powered hub | the laptop found the device at once: one address, no starting over. Twelve settings of the switches went to the lights, all five switches among them |
| Step 4: Ethernet sending, 20 MHz, to a USB gigabit adapter (ASIX AX88179) on the laptop | the adapter reported a link at 10 Mbit/s; it counted 15 more broadcast frames in some seconds and none in error; a UDP socket on the laptop printed `Hello from Mimic, packet 265` to `269` |
| Step 5: Ethernet receiving, 40 MHz, the circuit as drawn | of fifteen frames the chip took in, the ten that fit its queue of 100 bytes had a good CRC; the other five were longer than the queue |
| Step 5: `ping` from the laptop | **69 of 70 answered**, then, in a run of five minutes, **299 of 300**; 63 to 76 ms each, 65 on average |

What the session showed:

- **Ethernet works on a real cable, both ways.** A network adapter of
  the ordinary kind took the chip's link pulses for a link, its frames
  for frames and its answers for answers, through two resistors one way
  and a divider, a capacitor and two resistors the other, with no
  transformer and no Schmitt trigger on our side. That is one adapter,
  one two-metre cable and one evening. The 65 ms of a ping are the
  Pico's: it reads the frame out over SPI and writes the answer.
- **The four changes of December 12 do on the board what they do in
  simulation.** Three of them had never run outside it.
- **The day could not show what the spike filter is for.** On December 11
  these wires gave a wrong read in three. This time they gave four wrong
  values in 1,800 with the filter off, once, and after that none in
  18,000, also twisted together. No value was wrong with the filter on,
  in 28,800; but with so few wrong without it, that is the
  record of a clean link and no more. The record of the filter at work
  is still the one of December 11, made with an earlier build.
- **The scripts name a loose wire.** Two runs failed first, each for one
  wire in the wrong place, and each printout said where to look: "the
  Pico's UART received nothing" in both directions with every I2C line
  correct; and on four lines, every half byte back with its top bit set,
  which is the pattern this page gives for an open input.
- **A resistor was not what its strip said.** The receive circuit rested
  at 2.73 V, not 1.0 V, and the chip heard nothing: its pin read high
  2,000 times of 2,000. The meter found a 220 Ω where 2.2 kΩ belonged.
  The two I2C pull-ups of the same afternoon came from that strip, so
  they were 220 Ω as well; I2C was correct all the same, pulled up ten
  times as hard as this page asks.
- **A fault in the USB driver.** Started with the USB plug not yet in the
  hub, the script ran the Pico out of memory before any request came:
  with D+ connected to nothing the chip's receiver hands on what it takes
  for packets, a new word for every one read, and the driver went on
  reading. With the plug in first there was no trouble. The driver now
  takes sixteen words at a look and keeps no more
  (`sw/tests/test_usb_device.py`).

### December 21, 2026

The same board, Pico and owner, with `main` at commit `c4a25626`. The
printouts are in [witness/](witness/README.md).

| What | Result |
| --- | --- |
| Quartus, revision `de10_mimic_48` | 2.188 ns of setup slack and 0.120 ns of hold slack in the worst of four corners, none negative. The fastest clock of this layout is 53.63 MHz |
| Link count and self-test at 48 MHz, one ground wire | none of 900 values wrong, `True` |
| `experiment_demo`: capture history, watchdog, FIFO peek, wide TX words, CRC-24 | all five lines correct |
| `keyboard_demo`: the chip as a full-speed USB keyboard on a Windows laptop | found at once: one address, no starting over. Windows lists the device and its keyboard as working. The switches typed `a`, `b` and `c` into an editor one at a time and stopped when lowered. Then A, C and E were held together, twice |
| `eth_ping` with `store=True` at 40 MHz | 5 pings of 5, then **299 of 300**, 99 to 114 ms each, 106 on average |

What the session showed:

- **Full-speed USB works on real wires.** The chip answers packets at
  12 Mbit/s fast enough for a real computer, through a hub, 33 Ω in each
  data line and one 1.5 kΩ pull-up. It is one laptop, one hub and one
  evening. Nobody looked at the signal with an oscilloscope, so this
  does not show that the levels and edges meet the USB specification,
  and an FPGA's pins are not the chip's.
- **The store path works on a real cable.** The chip kept listening while
  it sent, as it does [in simulation](../../reports/ping-second-reply-2026-12-17.md).
  One ping a second does not show that overlap by itself. A reply takes
  about 40 ms longer than on December 13, because the Pico now works out
  the outgoing checksum.
- **We do not know why one ping was lost.** It was in the middle of the
  run. Another frame from the computer may have taken the one free place
  in the store. There is no recording of the cable to show it.

**A trial version of the chip received Ethernet at 48 MHz.** `main`'s
receiver needs 40 MHz and full-speed USB needs 48 MHz, so `main` cannot do
both at one clock setting. The trial, on a branch of its own, changes the
receiver. Quartus gave it 1.973 ns of setup slack and 0.120 ns of hold
slack. Over the same wires it answered 5 pings of 5 and then **300 of
300**. One lost ping in 300 is too few to call either version better.
The USB keyboard has not been tried on the trial.
This is [a separate record](witness/2026-12-21-trial-ethernet-fast-clock.txt) and
says nothing about the chip that was in `main` that day.

*Since December 25 the chip in `main` has this receiver, chosen with
[MRX_CLOCK](../../../docs/registers.md#line-coder). It has run in simulation
only, not on a board.*

*Not run that evening:* I2C at 400 kbit/s, the debugger and the VGA picture.

## Tried in simulation

`sim/` holds a test bench for this directory (cocotb with Icarus Verilog,
the tools the rest of the repository uses):

```
source ~/mimic-tools/env.sh
make -C flow/fpga/de10_standard/sim        # about twenty minutes
```

| Test | What runs | What it shows |
| --- | --- | --- |
| `selftest_through_the_header` | `sw/board/selftest.py`, unchanged, over SPI on `GPIO[0]` to `GPIO[3]` | Reset, clock, the four SPI pins and their directions are wired as this page says |
| `la_demo_through_the_header` | `sw/board/la_demo.py`, unchanged, over the same four pins | The chip's Verilog records a UART it sends itself, and the script reads the eight bytes back from the recording |
| `talk_demo_through_the_header` | `sw/board/talk_demo.py`, unchanged but for DALI's speed (sixteen times faster, to keep the simulation short) | The chip's Verilog plays both ends of SPI, DMX512 and DALI through its loopback, and each end gets what the other sent |
| `usb_demo_meets_a_computer` | `sw/board/usb_demo.py`, unchanged, with `attach=6`; a modelled computer on `GPIO[12]` and `GPIO[13]`; `SW9` up and a pattern on `SW0` to `SW4` | The pads are released and driven through the header as they should be; the pull-up pad switches; the computer reads this device's descriptors, gives it an address and configures it; asks what Windows asks and is told "WinUSB"; reads the switches, sets the lights, and `LEDR5` to `LEDR9` show them |
| `eth_demo_sends_udp` | `sw/board/eth_demo.py`, unchanged; what leaves `GPIO[14]` and `GPIO[15]` decoded as a network card would | Two frames with preamble and a right CRC-32, each a UDP packet with a right IP checksum and the expected text; the pair let go in between |
| `eth_ping_answers_a_computer` | the FIFO path of `sw/board/eth_ping.py` at 40 MHz; a modelled computer on the receive line that leaves only the standard's gap between frames | The computer's question for the chip's address is answered, and then its ping |

What is real in it: `de10_mimic.v`, the chip's Verilog, the header's pin
numbers, the SPI framing, the scripts. What is not: the PLL (replaced by
a 24 MHz clock), Quartus and its timing, the Pico, the cable, and the
computer. The modelled computer keeps USB's rules, but it is not a real
one: the owner's laptop used a new address sooner than this one does, and
that was enough to show a fault this bench had passed ("On the board").

Two of the first three tests failed on their first run, each for a fault
in a program or driver that every earlier test had missed. The USB one:
with every register access taking
as long as it does over SPI, the driver mistook two ends of packet for a
bus reset ("An end of packet taken for a reset" in
[docs/architecture.md](../../../docs/architecture.md)). The fix has one
consequence for the wiring: keep the Pico's SPI clock at 100 kHz or more
(`pico_fpga.connect()` uses 1 MHz).
The Ethernet one: the second packet came out as nonsense, because the
unsent rest of the first frame's last word led it ("Ethernet, sending" in
the same document).
