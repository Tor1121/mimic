# See it work: six demonstrations, five minutes

Each demonstration below runs on your own computer with nothing but
Python 3.9 or later. Each one loads programs into the software model of the chip,
puts a model of *the other end of the wire* next to it (a computer, another
CAN node, a lighting desk), and prints what that other end made of the
chip's signals. [Tests](../sw/tests/test_demos.py) check the printed results and pictures.
[The six scripts](../sw/examples/demos.py) check specific exchanges.

Already cloned? From the root use `cd sw`. Inside `sw` go straight to the
demo commands. Only for a new checkout, run this first.

```sh
git clone https://github.com/Tor1121/mimic && cd mimic/sw
```

Run from `sw/`.

```sh
python3 examples/demos.py                 # all six, about fifteen seconds
python3 examples/demos.py usb can         # or some of them
python3 examples/demos.py --vcd out       # also write out/<name>.vcd for a waveform viewer
```

Three things to know before reading on:

- **The pictures are not drawn by hand.** [The picture generator](img/make_waves.py) runs
  these same demonstrations and draws what was on the pins. An automatic
  test fails if a picture in this repository no longer matches a fresh run.
- **The other end is written separately.** The computer, the CAN node, the
  lighting desk and the I2C controller and device are models written from each protocol's specification,
  in files apart from the programs they talk to (`sw/mimic/peers*.py`).
  They are still our own files. The last section names the checks made by
  tools that nobody here wrote.
- **A model is not a chip.** The last section says how far each of these
  has been taken towards the real circuit, and what has not been done.

*Words like state machine, tick and FIFO are explained in
[start-here.md](start-here.md).*

## 1. UART: the smallest program

```
python3 examples/demos.py uart
```
```
sent b'Hi'; a receiver at 1000000 baud read b'Hi'
```

![The UART line carrying the two letters, each with its start bit, eight data bits and stop bit](img/wave_uart.svg)

This is the four-instruction transmitter on the front page. Nothing in the
chip knows what a UART is: a bit lasts as long as the instructions that
send it, and the program is written so that they add up to eight ticks.
Change the program and the same pin carries something else, which is what
the other five demonstrations do.

Program: `sw/examples/uart_tx.pio`, 4 instructions, one machine.

## 2. USB: an answer that cannot wait for the host

```
python3 examples/demos.py usb
```
```
device, first packet:    12 01 10 01 ff 00 00 08
set address:             done
device, two packets:     12 01 10 01 ff 00 00 08 09 12 01 00 00 01 01 02
device:                  12 01 10 01 ff 00 00 08 09 12 01 00 00 01 01 02 00 01
configuration, 9 bytes:  09 02 12 00 01 01 00 80 32
configuration:           09 02 12 00 01 01 00 80 32 09 04 00 00 00 ff 00 00 00
string 0:                04 03 09 04
string 1:                0c 03 4d 00 69 00 6d 00 69 00 63 00
device qualifier:        STALL
set feature:             STALL
set configuration:       done
get configuration:       01
the computer read the name 'Mimic'; address 0x2c, configuration 1
answers began 2.9 to 4.2 bit times after the computer's packet (USB allows up to 6.5); the chip's host looked 168 times in 6844 bit times
```

A computer that finds a new USB device resets it, reads its *descriptors*
(tables that say what the device is), gives it an address and switches it
on. The modelled computer here does those twelve steps the way a real one
does, including two requests the device does not know (answered with
STALL, as USB asks) and two transfers it abandons halfway ("first packet",
"two packets").

![The computer's SETUP token and request on the two USB wires, followed 3.2 bit times later by the chip's ACK](img/wave_usb.svg)

Read the first string with text, `0c 03 4d 00 …`. Its length is 12
bytes, type 3 means string and `4d 00` encodes M with the low byte first.
The IRQ numbers below identify individual flags the programs share.

The USB host is the computer sending SETUP and the request. The SPI
host is the controller polling the chip’s registers. Measure the orange
gap from the end of the request data packet to the start of ACK. The
device must begin its answer within 6.5 bit times, about 4 microseconds.
Whether the answer is "got it" (ACK) depends on whether the packet was
addressed to this device and whether its checksum (CRC-16) is right. The
[polling loop](../sw/examples/demos.py#L128-L217) waits forty bit times
between checks. That interval exceeds the deadline. The same code offsets
the simulated computer’s clock by 0.25% and measures the pictured 3.2
bit times from the packet edges. The chip decides by itself. Its CRC unit checks the checksum as
the bits arrive, and the programs compare the address.

**What this example leaves out.** A packet begins with a byte that names
its type, and the CRC does not cover that byte. The program skips it, so a
request whose type byte is damaged still gets an ACK. USB asks a device to
ignore such a packet, and a finished product must. The limit is in the
example program, not in the chip.

[The program size test](../sw/tests/test_fresh_reader.py) checks both counts.
[Timing tests](../sw/tests/test_paths.py#L124-L209) check instruction paths
and 16 starting phases at three clock rates.
The source file `sw/examples/usb_device.pio` contains four programs of
17, 26, 32 and 16 instructions, one on each machine (91 in the source). For this low-speed
demo the driver uses the token machine’s wrap to free a slot and adds
five instructions to the data receiver (96 loaded in total). That machine uses 31 of its 32
slots. IRQ flag 3 tells the host that a checked token is ready. IRQ
flag 5 remembers a completed SETUP if the status packet also arrives
before the host reads the FIFO.

The chip handles the CRC, bit stuffing and clock recovery.
[Section 7 of the architecture notes](architecture.md#7-extensions-for-usb-ethernet-and-can) explains how and
what each costs.

## 3. CAN: one bit time to make up its mind

```
python3 examples/demos.py can
```
```
the other node sent identifier 0x123, data c0 ff ee
  the chip's host read  ['0x123: c0 ff ee']
  the other node saw its frame acknowledged: [True]
the chip sent identifier 0x456, data b'Mimic'
  the other node heard  [('0x456', b'Mimic')] and found nothing wrong with it
```

![A CAN frame on the bus, field by field, with its five stuff bits marked and the chip pulling the bus low in the acknowledge slot](img/wave_can.svg)

On a CAN bus every node that hears a good frame must say so by pulling the
bus low for exactly one bit, the *ACK slot*. One delimiter bit separates
the checksum (CRC-15) and ACK. At 1 Mbit/s that leaves one microsecond. The
bottom line of the picture is the chip doing it.

Two more things happen in this picture without a host. The sender inserts
a *stuff bit* after every five equal bits (marked **s**) so that receivers
never lose the rhythm, and the chip takes them out again. And the other
node's clock is half a percent off the chip's, as two real crystals would
be; the chip's receiver follows the edges it sees.

Programs: `sw/examples/can.pio`, three programs of 21, 10 and 30
instructions (transmitter, arbiter, receiver) on three machines. This original demo uses 11-bit identifiers.
[Later variants](protocols.md) handle 29-bit identifiers and some
errors. Overlapping error flags and overload frames remain outside the tests.

## 4. Ethernet: a ping, answered

```
python3 examples/demos.py ethernet
```
```
who has 169.254.77.77?  ->  169.254.77.77 is at 02:00:4d:69:6d:63
64 bytes from 169.254.77.77: icmp_seq=1
64 bytes from 169.254.77.77: icmp_seq=2
64 bytes from 169.254.77.77: icmp_seq=3
```

![The first eighty bits of an Ethernet frame from the chip: the alternating preamble, the start-of-frame pattern and the first address byte, on the two wires of the pair](img/wave_ethernet.svg)

This is 10 Mbit/s Ethernet (10BASE-T). [One adapter](../sw/tests/test_witness.py)
was used in the separate cable experiment. Here a simulated computer asks which device has the address
169.254.77.77, gets the host's answer through the chip, and pings it three times.

Three things about it are hard for a chip like this one, and each has its
own answer:

| Difficulty | What the chip does |
| --- | --- |
| A bit lasts 100 nanoseconds, four clocks at 40 MHz. A program cannot find the middle of a bit that short | A small fixed receiver (about 120 lines of Verilog) finds the bits by sampling on both edges of the clock; a 17-instruction program takes them from there. At 48 MHz a bit is 4.8 clocks long, and the same receiver has [settings for that](architecture.md) |
| The reply must leave in one burst. One ordinary transmit queue holds 16 bytes (four 32-bit words) | The queues of the machines are linked into one long queue |
| Every frame ends in a checksum (CRC-32) over all of it | The same CRC unit that serves USB and CAN makes it on the way out and checks it on the way in |

The host reads the request and composes the reply for the chip to send. This demo keeps the
original linked FIFO path in `sw/board/eth_ping.py`. A slow host can lose
the first ping after ARP with that path ([measurements](eth-rx-notes.md)).

The board default and Linux check (`verif/linux/tap_ping.py`) now use the
store for one incoming frame (up to 1,518 bytes including FCS). The host
composes the reply (up to 100 bytes before FCS) and supplies its CRC.
[One request can arrive during a reply](../flow/reports/ping-second-reply-2026-12-17.md).
Further arrivals pass by until the host reads the frame and rearms.

Programs: `sw/examples/ethernet_tx.pio` (25 instructions, plus a
2-instruction relay on the other machines) and `ethernet_rx.pio` (17).

## 5. No host at all: one protocol in, another out

```
python3 examples/demos.py bridge
```
```
the desk sent (start code, then nine levels): [[0, 0, 255, 0, 255, 0, 0, 0, 0, 255], [0, 0, 32, 0, 32, 0, 0, 0, 0, 32]]
the strip was sent:                           [[0, 255, 0, 255, 0, 0, 0, 0, 255], [0, 32, 0, 32, 0, 0, 0, 0, 32]]
register accesses by the host while this ran: 0
```

![A DMX512 frame arriving on one pin and, after each of its slots, a short burst leaving for the LED strip on another pin](img/wave_bridge.svg)

A stage-lighting desk speaks DMX512; an LED strip wants a quite different
signal (WS2812). Two machines do the translation: one receives the
lighting frame, a FIFO link inside the chip hands each brightness level to
the other, and that one sends it down the strip. The black bursts on the
lower line are the strip's bits, eight to a burst, each burst leaving as
soon as the level above it has arrived.

The last line of the output is the point. Once the two programs are
loaded, the host does nothing, and the script counts its register accesses
to show it. Mimic links the two queues directly. On a Pico,
[DMA](pico-dma.md) can move the words too. A channel watches one request
signal, so check that the other end can keep up.

Programs: `sw/examples/dmx_rx.pio`, two programs of 21 and 4 instructions.

## 6. Capture and clone: listen to a device, then be it

```
python3 examples/demos.py clone
```
```
the controller read from the device: de ad be ef | 01 02 03
the chip, driving nothing, took down 13 bytes in 4 transfers
learned: the device at 0x50 answers de ad be ef after 00; 01 02 03 after 10
the controller read from the chip:   de ad be ef | 01 02 03
START, byte, acknowledgement and STOP, one after another, the same both times: 20 events
```

![The two I2C wires while the chip answers in a device's place: the controller sends the address and a register number, then reads four bytes, and before each of those bytes the chip holds the clock low for a short time](img/wave_clone.svg)

I2C is the two-wire bus that small sensors and memories hang on. A
*controller* (some microcontroller) makes the clock and asks; a *device*
with an address answers. Here both are models, and the chip does two jobs
one after the other.

First it **listens**. Two machines watch the wires and hand the host the
bytes in the exchange, with the acknowledgement that followed it, and drive
nothing. From that the host makes a table: which bytes the device gave
after which bytes were written to it.

Then the device is unplugged and the same chip is given other programs: it
**stands in** for the device at its address. The controller does what it
did before and reads the same bytes.

The picture shows the trick that makes this safe. What the chip must
answer depends on what the controller has just written, so the answer
cannot be prepared: the host has to look it up. Under each bracket the
chip holds the clock wire low itself, asks the host for the next byte, and
lets go only when it has it. I2C allows this (slow devices do it), and a
controller that supports stretching waits until release or its timeout.
[The stand-in](../sw/tests/test_i2c_clone.py) stretches reads only.
Service the host between writes (about twenty bit times) and before
the four-byte queue fills.

The default replay returns 0xFF for an unknown read. Writes leave
the answers unchanged. With `registers=True` the driver instead maintains
a writable 256-byte image with a wrapping pointer. Neither mode models
the device's internal behaviour.

Programs: `sw/examples/i2c_clone.pio` (10 and 13 instructions), with the
target programs of `i2c_target.pio` unchanged. Driver:
`sw/mimic/drivers/i2c_clone.py`.

## How far each one has been taken

The demonstrations above run on the *model*: a Python description of the
chip, clock by clock. The model is what the Verilog is checked against
([architectural registers on each tested clock](../verif/lockstep/test_lockstep.py) at the core register bus), which checks agreement on those sequences. The [routed job](https://github.com/Tor1121/mimic/actions/runs/52417529541/job/162480851501)
checks the named pin tests below. See also [decoder assertions](../sw/tests/test_sigrok.py)
and [saved board observations](../sw/tests/test_witness.py).

| Demonstration | On the Verilog, and on the circuit after place and route | Read by a decoder nobody here wrote | On hardware |
| --- | --- | --- | --- |
| UART | yes (`uart_transmit`, `uart_loopback_two_machines`) | sigrok, for Raspberry Pi's own UART program | yes, on the FPGA board: one machine to another through the loopback |
| USB device | yes, one control transfer (`usb_control_read`); an enumeration on the Verilog too, in the simulation of the FPGA version, after which a modelled computer reads the board's switches and sets its LEDs | sigrok, the whole enumeration | yes, on the FPGA board: a Windows laptop found the device, and a program on it read the switches and set the LEDs. At full speed an earlier version of the chip was a USB keyboard on that laptop |
| CAN node | yes (`can_node`) | sigrok, both directions | not yet |
| Ethernet | yes, both ways (`ethernet_frame`, `ethernet_both_ways`) | the Linux kernel | yes, on the FPGA board, over a real cable to a laptop's network adapter: packets sent and read on the laptop, and its `ping` answered 299 times of 300, once on December 13 through linked queues and once on December 21 through the store. That evening a trial version with the receiver of this chip answered 300 of 300 at 48 MHz. Receiving during a reply is shown in simulation only |
| DMX512 to LED strip | yes (`dmx_to_led_strip`) | sigrok, for each of the two signals in tests of their own | DMX512 sent and received on the FPGA board; the bridge to the LED strip not yet |
| Capture and clone | no dedicated pin test. See the [replay checks](verification.md) for the separate core comparison | sigrok, the transfer from the device and the same one from the chip | not yet |

The names in the second column are whole-chip tests in `test/test.py`:
they drive the chip through its pins only, and they pass on the netlist
that came out of place and route. Selected historical runs appear in
[the log](verification-log.md).

"Not yet" in the last column is the gap that matters most. The chip has
not been manufactured. Its FPGA version runs on a DE10-Standard board,
where the scripts that need no wiring beyond SPI passed on December 8;
[flow/fpga](../flow/fpga/de10_standard/README.md) has what was seen there
and the plan for the rest.

## Next

- Write a protocol yourself: [tutorial.md](tutorial.md) builds one from
  its timing diagram.
- Every protocol and how far it was tested: [protocols.md](protocols.md).
- Why the chip is built this way: [architecture.md](architecture.md).
