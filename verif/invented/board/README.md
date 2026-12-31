# The invented protocols on the FPGA board

**Status: ready to run, not run on the board yet.** In a rehearsal with the
chip's model, wires that rise in 40 ns and the Pico's real code, one run of each
of the 11 programs passed.

These are all the programs that need no processor: 01 to 09, 11 and 12. None is
left out. One Pico loads the chip, then plays the other end of the wires with the
requests of the [scored round](../../../docs/invented.md) and records what happens. The computer
judges the recording with the original test.

## What is the same as in the simulation, and what is not

| | |
| --- | --- |
| The chip's program | The same. The bytes over SPI are those of the program's own `setup()` |
| The requests | The same 5 runs of 40, each time rounded to 8 ns. The original test still reads every one as before |
| The check | The original one, with the correction below |
| Pauses between requests | Longer: 64 µs and more, and not the shortest that the sheet allows |
| Rising edges of a request | The Pico pushes a wire high for 64 ns before it lets go. With a resistor alone the shortest pauses get too short |

**The correction, fixed before the first run.** A real wire needs a moment to
rise after the chip lets it go, and the sheets do not allow for that. Some programs make a
pause only 8 ns longer than the shortest legal one. So the Pico measures the rise time of
each wire before each program, and the judge counts a rise from the moment the
chip let go. A time may then be outside a limit by 16 ns, because the Pico looks only
every 8 ns. The judge also gives the result without the correction, and we publish both.
Above 60 ns the test refuses to start.

## Wiring

All power off. Take away the USB and Ethernet wires from header pins 13 to 20. SPI and
ground stay.

| Pico | Header pin | Wire of the sheet | Pull-up |
| --- | --- | --- | --- |
| GP2 | 13 | A | 1 kΩ to pin 29 (3.3 V) |
| GP3 | 14 | B | 1 kΩ to pin 29 |
| GP4 | 15 | C | 1 kΩ to pin 29 |
| GP5 | 16 | D | 1 kΩ to pin 29 |

Keep these wires short, and take the logic analyzer off. **Header pin 11 is 5 V: nothing goes there.**

## Run

The board has the image `de10_mimic_48`. In PowerShell, from the root of the repository:

```
py verif/invented/board/plan.py make bench-invented
copy verif\invented\board\requester.py bench-invented
py -m mpremote connect COM9 mount bench-invented exec "import requester; requester.main()"
py verif/invented/board/plan.py judge bench-invented
```

The first command takes about ten minutes, so do it before the evening. The third asks
for KEY0 before each program. Write down the first result of every run, also if it fails
and a second try works. Keep the whole folder.

If it says that a wire does not follow the Pico, that wire or its resistor is wrong. If the
wires are too slow, shorten them or use 470 Ω.

## Without the board

    python3 verif/invented/board/rehearse.py bench-invented 6 2 --rise 40
    python3 -m pytest verif/invented/board/test_board.py
