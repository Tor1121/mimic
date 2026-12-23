# A new protocol from nothing: DMX512

> **[E1 rehearsal](adopting-e1.md) · Do not merge.** Examples assume reset settings unless stated otherwise. Earlier build and board results belong to their recorded revisions. [E1 physical record](adopting-e1.md#physical-record).

*New here? [start-here.md](start-here.md) explains the ideas first, and the [glossary](glossary.md) defines the terms.*

The claim of this project is that a new protocol is a short program, not new
hardware. This page tests the claim on a protocol that none of the example
sets we run contains: DMX512, the bus that stage lights listen to. It goes
from the timing diagram to a frame on the pins of the gate-level netlist, and
every step can be repeated from the repository.

What it took: an 8-instruction program, a driver of some thirty lines, and one mistake that
the test caught (section 4).

## 1. What the protocol asks for

DMX512 is one-directional, 250 kbit/s, on an RS-485 pair. A frame is:

| Part | Level | Length |
| --- | --- | --- |
| Break | low | at least 88 us |
| Mark after break | high | at least 8 us |
| Slot 0 (start code, 0 for dimmers) | start bit low, 8 data bits LSB first, 2 stop bits high | 44 us |
| Slots 1 to 512 (one byte per channel) | the same | 44 us each |
| Idle between slots or frames | high | 0 to 1 s |

So it is a UART with two stop bits, plus a break that no UART byte can
produce (nine bit times is the longest a byte keeps the line low; the break is
twenty-two). That break is why a plain UART peripheral cannot send DMX512 and
why it makes a fair test.

![The frame as the reference model produces it](img/dmx.svg)

(The figure is drawn from the reference model by `docs/img/make_dmx_svg.py`.)

## 2. The program

A bit is 4 us. With the clock divider set to f_clk / 1 MHz, one state machine
cycle is 1 us and a bit is four cycles; every length below is a count of
cycles. This is `sw/examples/dmx_tx.pio`:

```
.program dmx_tx
.side_set 1 opt

public frame:
    nop              side 1 [7]  ; the stop bits of the slot before, in full
    set x, 21        side 0      ; break: 1 + 22 * 4 = 89 cycles low
break_loop:
    jmp x-- break_loop      [3]
    nop              side 1 [3]  ; mark after break: 4 cycles here, 8 in the pull
.wrap_target
public slot:
    pull             side 1 [7]  ; two stop bits, and idle until there is a byte
    set x, 7         side 0 [3]  ; start bit
bit_loop:
    out pins, 1                  ; eight data bits ...
    jmp x-- bit_loop        [2]  ; ... of four cycles each
.wrap
```

How to read it:

- `side 1` and `side 0` set the data pin in the same cycle as the instruction
  they are attached to; `[n]` holds the machine for n more cycles. Those two
  features carry all the timing.
- The lower half is a UART transmitter. `pull` takes a byte from the TX FIFO
  into the output shift register; if the FIFO is empty the machine waits
  there with the line high, which is the idle state of the bus. Because the
  two stop bits are the delay on `pull`, they are also the idle time: nothing
  extra is needed.
- The upper half runs only when the host makes the machine jump to `frame`.
  It ends by falling into `slot`, so the start code is simply the first byte
  sent after the jump.

The cycle count of a slot: 8 (`pull`) + 4 (`set`) + 8 x (1 + 3) = 44, which is
eleven bits at four cycles.

The program uses 8 of the 32 words of one machine's memory. The other three
machines and their memories are untouched.

Both assemblers produce identical words for [the local example files](../sw/tests/test_asm_vs_pioasm.py).
From the root run `cd sw` once. Stay there for the computer commands
on this page. The dollar sign marks the shell prompt.

```
$ python3 -m mimic.asm examples/dmx_tx.pio
.program dmx_tx   ; wrap_target=4 wrap=7 side_set=2 opt
 0: bf42  mov y, y side 1 [7]
 1: f035  set x, 21 side 0
 2: 0342  jmp x-- 2 [3]
 3: bb42  mov y, y side 1 [3]
 4: 9fa0  pull block side 1 [7]
 5: f327  set x, 7 side 0 [3]
 6: 6001  out pins, 1
 7: 0246  jmp x-- 6 [2]
```

## 3. The driver

The host side is `sw/mimic/drivers/dmx.py`. The set-up is what any PIO
program needs (which pins, which way to shift, the divider), written with the
same calls as the pico-sdk. To run this excerpt, first load the program
as [the driver](../sw/mimic/drivers/dmx.py) does. Machine 0 drives pin 13.

```python
from mimic.asm import assemble_one
from mimic.host import SMConfig
from mimic.sim import Sim

sim = Sim()
host = sim.host
sm, pin, clk_hz = 0, 13, 40_000_000
prog = assemble_one(open("examples/dmx_tx.pio").read())
host.load_program(prog, sm)
```

```python
c = SMConfig.for_program(prog)                 # wrap and side-set, from the assembler
c.set_out_pins(pin, 1).set_sideset_pins(pin)
c.set_out_shift(True, False, 32)               # shift right: least significant bit first
c.set_fifo_join("tx")                          # eight slots of slack for a slow host
c.set_host_width(8)                            # one byte on SPI per slot
c.set_clkdiv(clk_hz / 1e6)                     # one cycle per microsecond
host.sm_init(sm, c, initial_pc=prog.public["slot"])
host.sm_set_pins(sm, 1 << pin, 1 << pin)       # idle level before driving
host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
host.set_enabled(1 << sm)
```

Sending a frame is: wait until the last one has left, jump to `frame`, write
the bytes (in outline; the file adds a timeout and a length check).

```python
def idle(self):
    return (self.host.tx_empty(self.sm)
            and self.host.bus.read(R.sm_reg(self.sm, R.SM_ADDR)) == self.slot)

def send(self, slots, start_code=0):
    while not self.idle():
        pass
    self.host.sm_exec(self.sm, isa.encode_jmp(isa.JMP_ALWAYS, self.frame))
    for byte in [start_code] + list(slots):
        self.host.put_blocking(self.sm, byte)
```

`sm_exec` writes an instruction into the machine from outside; a machine
waiting on `pull` executes it instead. That is how the host says "new frame"
without a second program or a spare pin.

Two things here are Mimic's and not PIO's: `set_host_width(8)`, so a slot
costs one byte on SPI instead of four, and reading the machine's address
directly. Neither changes the program.

## 4. Trying it on a PC, and the mistake

`mimic.sim.Sim` is the reference model with a host attached and a recording of
the pads. `sw/examples/dmx_demo.py` is the whole experiment:

```
$ python3 examples/dmx_demo.py
...
received: [[0, 255, 128, 0, 64, 32]]
break 89 us, mark after break 12 us
waveform written to dmx.vcd
```

`received` comes from `mimic.peers.decode_dmx`, a receiver written separately
from the transmitter: it looks for a break of at least 22 bit times, a mark of
at least 2, and checks both stop bits of every slot. The VCD file opens in
GTKWave or Surfer and shows the pin next to each machine's program counter.

The first version of the program did not have its first line. The test in
`sw/tests/test_dmx.py` sends two frames back to back, and the first time it
ran the decoder stopped at the last slot of the first frame: "stop bits
missing". The driver starts a new frame as soon as the machine is waiting in
`pull`, which is the first cycle of the stop bits, so the break cut them from
8 us to 1. The fix is the `nop side 1 [7]` at `frame`. A single-frame demo
would never have shown this, and a real dimmer could have dropped the last
channel of every frame.

One more thing the simulation shows that is easy to overlook: pins 8 to 15
are driven by the chip all the time (they have no input side of their own
on these pads), low from reset until a program or the host sets them.
(Seven of the eight come out of the package: pin 11's output pad is the
host's MISO, and pin 10's can be lent to the host's interrupt.)
A receiver on such a pad sees one long low before the first real frame. It
does no harm in DMX512 (it reads as a break with nothing after it), but it is
why the demo starts decoding after the driver's set-up. On a bidirectional pad
(pins 0 to 7) the line is not driven until `sm_set_pindirs`, so a pull-up
keeps it high.

## 5. Through the SPI port, on the RTL and on the netlist

`Sim(spi=True)` puts the chip's SPI port between the driver and the model: the
host library produces the bytes it would send to the real chip, and time
passes as it would on the wire. With the chip's 40 MHz clock and SPI at
clk/8, a look at the FIFO status and one byte into the FIFO take 480
clocks, 12 us, against the 44 us of a slot. So the host keeps a
250 kbit/s frame fed with room to spare; `test_over_spi_at_the_real_clock`
checks that, and also that a host which goes quiet in the middle of a
frame only stretches the idle time between two slots.
(`Sim(spi=True, write_clk_per_bit=6)` sends the writes at a sixth of the
chip's clock, which the chip also takes; the reads stay at an eighth.)

The same driver, unchanged, then runs against the Verilog. `dmx512_frame` in
`test/test.py` loads the program over SPI into machine 3, sends two frames and
decodes `uo_out[5]` with the same receiver. That test is part of the
whole-chip suite. With [the build tools](check-it-yourself.md#more-checks)
set up, stay in `sw/`. Run `make -C .. chip` for the RTL and
`make -C .. gl` for local gates with the foundry’s cell models.
The [routed job](https://github.com/Tor1121/mimic/actions/runs/50136308829/job/154742780025)
uses the netlist after placement and routing.

| Where | What ran | Result |
| --- | --- | --- |
| Reference model, direct bus | [Transmitter tests](../sw/tests/test_dmx.py) for timing to the cycle, a full 513-slot frame | pass |
| Reference model behind SPI | same driver at the real clock ratio | pass |
| RTL, through the pins | [dmx512_frame](../test/test.py) | pass |
| Gate-level netlist (Yosys, IHP cells) | the same test | pass |
| The netlist that came out of place and route | the same test, in the `gds` workflow | pass |

## 6. On the chip

There is no chip yet, so this part is untested; it is what the pieces above
were arranged for. The board that carries the chip runs MicroPython, and the
assembler uses parts of Python that MicroPython does not have, so programs are
assembled on the PC. Still in `sw/`, inspect the generated
module with `python3 -m mimic.asm -f py examples/dmx_tx.pio`.
This prints to the terminal. Leave the collected programs in
`sw/board/programs.py` intact. The host library,
the SPI bus and the driver run on the controller.
[The self-test](../sw/tests/test_board.py) produces identical traffic
under both interpreters. For the next block follow [board setup](first-day.md)
and enter the lines at the controller prompt. Return to the computer's
`sw/` shell for section 7.

```python
>>> import tt_demo, programs
>>> from mimic.drivers.dmx import DmxTx
>>> tt, host = tt_demo.connect(clk_hz=10_000_000)
>>> dmx = DmxTx(host, 0, programs.dmx_tx, 13, clk_hz=10_000_000)
>>> dmx.send([255, 128, 0, 64, 32])
```

Electrically, `uo_out[5]` then needs an RS-485 driver (a MAX485 or similar)
between it and the lights.

## 7. The other direction, and no host at all

The receiver is `sw/examples/dmx_rx.pio`, written the same way: from the
timing diagram, against the line model that tested the transmitter. It
finds the break, reads the start code and passes on the levels of frames
whose start code is 0. Put a four-instruction LED-strip program on the next
machine and join the two with a FIFO link (`SMx_EXTCTRL.TXLINK`), and a
lighting desk drives an LED strip through the chip with nobody in between:

```
$ python3 examples/dmx_leds_demo.py
the desk sent (start code first): [[0, 0, 255, 0, 255, 0, 0, 0, 0, 255], [0, 0, 32, 0, 32, 0, 0, 0, 0, 32]]
the strip was sent:               [[0, 255, 0, 255, 0, 0, 0, 0, 255], [0, 32, 0, 32, 0, 0, 0, 0, 32]]
```

The host loads the two programs and then has nothing to do. The break
between two DMX512 frames turns out to be exactly the pause an LED strip
needs to show what it was sent, so the bridge needs no frame logic of its
own. "FIFO links" in [architecture.md](architecture.md) says what its limit
is.

## 8. What this says about the design

- The break, the awkward part, cost three instructions, because timing is
  what the instruction set is made of: a level and a number of cycles on
  every line.
- Nothing about DMX512 is in the hardware. The same machine ran a UART, a
  JTAG master and a USB transmitter in other tests.
- The tools carried the work: a second, independent description of the
  protocol (the decoder) found the bug the first time the test ran, on a PC,
  with no chip and no logic analyser.
