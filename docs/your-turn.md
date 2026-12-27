# Your turn: make the chip speak something

**You can write a program for Mimic in your browser in ten minutes. Nothing to
install. What runs is the model of the chip, not the chip itself.** Three small challenges say PASS when your
program is right, and tell you what is wrong when it is not. After that, pick
a protocol of your own.

A *protocol* is an agreement about when a wire goes high and low, and what
that means. Mimic is a chip whose pins you program one tick at a time, so a
new protocol is a short program.

| You | Start with |
| --- | --- |
| Never programmed a chip | [Challenge 1](#start). Stopping after it is fine |
| Know some electronics or code | Challenges 1 to 3 |
| Have written PIO, firmware or Verilog | [A protocol of your own](#a-protocol-of-your-own), and try to find what the chip cannot do |

## Start

1. Open [the playground](https://tor1121.github.io/mimic/play/). The first
   visit loads about 13 MB.
2. Choose **Challenge 1** under *Example* and press **Run**.
3. Read what it printed, change the program in the upper box, run again.

Copy your program somewhere before you close the page. It is not saved.

| Challenge | What you build | About |
| --- | --- | --- |
| [1. Your first pulse](https://tor1121.github.io/mimic/play/?example=challenge-1) | A pin that is high for 3 microseconds and low for 5 | 10 minutes |
| [2. A television remote](https://tor1121.github.io/mimic/play/?example=challenge-2) | A Sony remote's message, 12 bits as long and short pulses | 30 to 60 minutes |
| [3. A distance sensor](https://tor1121.github.io/mimic/play/?example=challenge-3) | A trigger pulse, then a measurement of the answer | 30 to 60 minutes |

The times are guesses. Yours will tell us better.

## What you need to know

The upper box is the **program**, which one of the chip's four machines runs.
The lower box is the **script**: Python that plays the computer beside the
chip. In the challenges you only change the program.

Each instruction takes one tick. `[5]` after it waits five more.

| Write | It does |
| --- | --- |
| `set pins, 1` | Makes the pin high (`0` makes it low) |
| `set x, 11` | Puts a number from 0 to 31 in the counter `x` (there is also `y`) |
| `jmp x--, again` | If `x` is not 0, jumps to the line named `again`. Counts `x` down either way |
| `jmp !y, is_zero` | Jumps to `is_zero` if `y` is 0 |
| `jmp pin, high` | Jumps to `high` while the input pin is high |
| `wait 1 pin 0` | Waits until the input pin is high |
| `pull block` | Takes the next number the script has sent, or waits for one |
| `out y, 1` | Moves the next bit of that number into `y` |
| `mov x, ~null` | Fills `x` with ones |
| `mov isr, x` then `push` | Sends `x` back to the script |

A name with a colon, such as `again:`, marks a line to jump to. `zero`, `one`,
`next` and the names of instructions belong to the assembler, so call a line
`is_zero` instead. Lines after `;` are notes. The program starts again at
`.wrap_target` when it reaches `.wrap`.

**How a number becomes bits.** The script drops a number in a queue. `pull`
takes the whole number out, once. Each `out y, 1` after that hands you its next
bit. Neither one touches the pin: only `set pins` does.

**How long a pulse is.** The pin keeps its level until the next `set pins`, and
every instruction on the way takes a tick:

```
    set pins, 0 [3]     ; 4 ticks low
    out y, 1            ; 1 more, still low
    set pins, 1         ; high: it was low for 5 ticks
```

So take those extra ticks off the wait. If two paths through your program differ,
count each one. And `set x, 11` with `jmp x--` goes round 12 times, not 11.

These are the Raspberry Pi Pico's PIO instructions. Most of what you
find about "RP2040 PIO" applies here. [All nine instructions](isa.md) has the details.

## A protocol of your own

Anything with a drawing of its timing will do. Start from the example
*A square wave* and change both boxes. No idea yet? Take one of these.

| For | Try | What makes it interesting |
| --- | --- | --- |
| A first own program | **A hobby servo**: a pulse of 1 to 2 milliseconds, every 20 | Two angles, one program |
| | **An old telephone dial**: 3 short breaks for a 3, 10 for a 0, ten a second | Dial a whole number, with a pause between digits |
| | **Morse**: a dash is three dots long | Send your name |
| Some experience | [**A Super Nintendo controller**](https://www.nesdev.org/wiki/SNES_controller) | Three wires, sixteen bits in a row. Be the console, or the controller |
| | [**A four-digit clock display**, TM1637](https://akizukidenshi.com/goodsaffix/TM1637_V2.4_EN.PDF) | Nearly I2C, but not quite. It answers after every byte |
| | [**The Game Boy's link cable**](https://gbdev.io/pandocs/Serial_Data_Transfer_%28Link_Cable%29.html) | Both sides send at the same time |
| A lot of experience | [**The aircraft bus MIL-STD-1553B**](https://ibiblio.org/apollo/Shuttle/MIL-STD-1553B.pdf) | A megabit a second, a start mark that breaks the code's own rule, and an answer due within 12 microseconds |
| | [**Film timecode, LTC**](https://pub.smpte.org/doc/st12-1/20080207-pub/S012m-1-2008corr.pdf) | It should read at any speed, and backwards too |
| | [**The airbag sensor interface PSI5**](https://psi5.org/overview) | Manchester code with a checksum of three bits |
| | [**Microchip's programming wire, UPDI**](https://onlinedocs.microchip.com/oxy/GUID-BD668D46-A7E4-40CA-8B1D-4EB24BAA33C3-en-US-4/GUID-87D1FF13-EAB7-4B0E-8791-8297DE6A98D6.html) | One wire for both directions, and the first byte sets the speed |

We have not programmed any of the seven linked ones, so we do not know whether
they fit. Finding out is the point, and "it does not fit, because ..." is a
full answer. Tell us your choice **before** you start, so that we count it
either way. Only the signals matter here. Voltages and connectors do not.

- One program has room for 32 instructions. The chip runs four at once.
- One run may last 400,000 clocks. Set `sim.clk_hz` and `cfg.set_clkdiv` so
  that a tick is a useful length, as the challenges do.
- Decide first how you will know that it is right. Let the script measure the
  pin, as in challenge 2, or compare the picture with the data sheet.
- [Protocols we have done](protocols.md) shows what exists already. One that is
  not there tells us most.
  [A new protocol from nothing](tutorial.md) follows one from the timing
  diagram to a test.

**For experienced people, a stricter version.** Write down the protocol before
you start, and keep to it. Take the timing from its specification, not from
somebody's code. Write the receiver from the specification too, not from your
own program, so that one misreading does not hide in both. Then tell us what
fitted, what did not, and which instruction or setting you missed.
[The instructions](isa.md) and [the registers](registers.md) are all you
should need. If they are not enough, that is worth knowing too.

## On your own computer instead

You need Python 3.9 or later and an editor. The first line of these prints the
program to finish, so save it as `my.pio`. The second one checks it.

```sh
git clone https://github.com/Tor1121/mimic && cd mimic
python3 web/runner.py challenge-1
python3 web/runner.py challenge-1 my.pio
```

On Windows write `py` in place of `python3`.

## Tell us how it went

Please write back even if you gave up. Where you got stuck helps us most.

```
Challenges passed (1, 2, 3):
My own protocol, and did it work:
Minutes spent, roughly, for each:
Where I got stuck, or what was unclear:
Used PIO or assembly before (yes / a little / no):
Used an AI tool, and for what:
May you name me (no / yes, as ...):
My program:
```

**What we do with it.** We count every answer, also the unfinished ones, and
name nobody who did not say yes. Your program stays yours. We ask before any
of it goes into this repository.

Please do not look at `sw/tests/test_web.py` first. It has one solution of
each challenge.
