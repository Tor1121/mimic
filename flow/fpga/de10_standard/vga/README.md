# VGA from the store on the DE10-Standard

> **[E1 rehearsal](../../../../docs/adopting-e1.md) · Do not merge.** Keep the original clock and reset settings for this program. Repeat the display check on the rebuilt image.

The three [programs](vga.pio) generate a 640 × 480 raster with **80 × 48
independent four-bit colour cells**. The host first loads vertical bars.
Five seconds later it writes a picture into the same memory while the
machines keep scanning. The host can then sit idle indefinitely.

## What the pins draw

**Both images are drawn from the simulated VGA pins. Neither is a photograph.**

| Colour bars before the upload | Stored text after the upload |
| --- | --- |
| ![Eight vertical colour bars from white to black](bars.png) | ![White VGA lettering in a cyan frame above three coloured stripes](text.png) |

The [renderer](render.py) takes the first and last complete frames from the
checked wrapper trace, skipping the change between them. Falling VS marks
each frame and falling HS marks each line. After the sync pulses and back
porches, it samples the centre of each of 640 dots on 480 lines. It uses
the RGB and intensity pins for colour and shows black during blanking.
This models an ideal monitor with centred sampling.

## Try it

1. With power off, disconnect other header experiments, including any
   pull-ups. Plug a VGA monitor into the board's 15-pin connector. Select
   its VGA input. Use a Pico running MicroPython and short 3.3 V jumpers.
   Connect GP17, GP18, GP19 and GP16 (physical pins 22, 24, 25 and 21)
   respectively to GPIO[0..3] (header pins 1..4, CS, SCK, MOSI and MISO).
   Connect Pico GND to verified header grounds 12 and 30. Keep SCK away
   from the data wires. Leave both power pins alone. See
   [the header diagram notes](../README.md#the-header) before wiring.
2. Power the board, connect its programming cable and use Quartus Prime
   Lite with Cyclone V support. In `flow/fpga/de10_standard` run
   `quartus_sh --flow compile de10_mimic -c de10_mimic_vga`.
   Alternatively open `de10_mimic.qpf`, select `de10_mimic_vga` under
   Project > Revisions and start compilation.
3. **Before programming**, check that the fitter used the 29 VGA locations
   in [the revision](../de10_mimic_vga.qsf). Check the timing report for a
   50 MHz input, 48 MHz PLL output (20.833 ns) and the inverted forwarded
   clock VGA_DAC. Require positive setup and hold slack, including the
   constrained DAC paths. Data launched on the internal rising edge has
   about half a period (10.417 ns) before the rising edge of the inverted
   clock samples it. The actual timing report must include output delays.
   Stop if a constraint has no target, a clock is
   missing or a path fails. This fit is unverified. The earlier 40 MHz
   build reported a maximum of only 45.7 MHz.
4. In Tools > Programmer use Auto Detect, select the FPGA (5CSXFC6D6),
   Change File to `output_files/de10_mimic_vga.sof`, tick Program/Configure
   and press Start. LEDR0 and LEDR2 should light and LEDR1 blink.
   Press and release KEY0. The monitor may report no signal until step 6.
5. Connect the Pico by USB. From the repository root, with mpremote
   installed, run the following. Skip the mkdir if the directory exists.

   ```sh
   mpremote mkdir :mimic
   mpremote cp sw/mimic/__init__.py sw/mimic/isa.py sw/mimic/regs.py sw/mimic/program.py sw/mimic/host.py sw/mimic/spi.py :mimic/
   mpremote cp sw/board/pico_fpga.py flow/fpga/de10_standard/vga/vga_programs.py flow/fpga/de10_standard/vga/vga.py :
   mpremote
   ```

6. At the prompt run

   ```python
   import pico_fpga, vga
   host = pico_fpga.connect(spi_hz=1000000, clk_hz=48000000)
   vga.run(host)
   ```

   LEDR3 should light. Expect eight equal bars from left to right
   (white, yellow, cyan, green, magenta, red, blue, black), then white
   **VGA** on black with a cyan border and yellow, red and magenta stripes.
   The picture changes from the bottom up. A mix of both images during
   the write is normal. A monitor may round the refresh rate to 60 Hz.
   Run `vga.run(host, 20)` to allow more time for locking or auto-adjust.
   A readback error names the first bad store word. Check grounds and SCK
   routing, reset with KEY0 and try again. KEY0 alone stops the display.

## Signal budget

The reference is 25.175 MHz, 800 dots by 525 lines, negative sync on both
axes. Starting at falling HS, round each cumulative horizontal edge to
the nearest 48 MHz tick. The ideal line length is 1525.322741 ticks.
A constant 1525 ticks avoids line-to-line jitter.

| Interval, in scan order | Reference dots | Chip clocks | Vertical lines |
| --- | ---: | ---: | ---: |
| Sync low | 96 | 183 | 2 |
| Back porch | 48 | 92 | 33 |
| Visible | 640 | 1220 | 480 |
| Front porch | 16 | 30 | 10 |
| Total | 800 | 1525 | 525 |

- Line rate **48,000,000 / 1525 = 31,475.409836 Hz**, 6.659836 Hz above
  31,468.75 Hz.
- Frame rate **48,000,000 / 800625 = 59.953162 Hz**, 0.012685 Hz above
  25,175,000 / 420,000 = 59.940476 Hz. Both errors are **+0.021163%**
  assuming an exact oscillator.
- The DAC samples at 48 MHz. There is no 25.175 MHz pixel clock.
  One stored pixel spans eight nominal dots by ten scan lines. Groups of
  four take 15, 16, 15 and 15 ticks, placing edges within half a tick of
  the evenly divided visible interval.

| Machine | Instruction words | Work |
| --- | ---: | --- |
| 0 | 10 | HS on GPIO5 and one IRQ0 two clocks before each falling edge |
| 1 | 19 | VS on GPIO6, IRQ1 for each visible line, IRQ4 on every tenth one |
| 2 | 32 | RGBI on GPIO0..3, active video on GPIO4, store addresses and row repeats |
| 3 | 0 | Idle |

The [host](vga.py) writes and verifies **960 of 1024 16-bit words**
(1920 bytes at addresses 1 through 960, leaving 64 words free). The
instruction memories are separate. Each word holds four pixels, low
nibble first. Machine 2 counts down from 960 to 1 and rewinds 20 words
between repeated lines. On the tenth line it keeps the new address.
At zero after the last repeat it reloads 960.

A one-shot TX stream stops at its end address. Instead, STREAM_RX in
LOOK mode streams words back into machine 2's TX FIFO in response to
addresses it pushes, 20 per visible line, 9600 per frame. A PULL six
clocks after PUSH allows the usual four clocks plus a store write and
its read-ahead. Use the single-word SPI accesses in `vga.update` for live
changes. No host timing is needed to sustain either image.

The [wrapper](../de10_mimic.v) registers the seven pads together and
forwards the inverted chip clock to the DAC. GPIO0, 1 and 2 contribute
170 to red, green and blue respectively. GPIO3 adds 85 to all channels.
GPIO4 drives BLANK_N. HS and VS go directly to separate sync outputs
through the same register. SYNC_N stays low to omit sync on green.
The [constraints](dac.sdc) budget 3 ns setup and 2 ns hold including
skew. These are design allowances, pending a fitted timing report and
board measurement.

## Reproduce the checks

From the repository root with Python, pytest, Verilator, Make and a C++
compiler available, run

```sh
make -C flow/fpga/de10_standard/vga
```

- `make replay` checks the [assembled words](vga_programs.py) against
  the source and runs the model with the [Verilog replay](../../../../verif/replay/README.md).
  The [checker](test_vga.py) uses only sampled pin levels and enables.
  It derives the edges from the reference timing, aligns once on VS,
  and compares every clock for at least two frames of each image and
  throughout an in-place upload at a modelled 6 MHz SPI clock.
- `make board` sends the [host's SPI transactions](check_board.py)
  through the [simulated header](board.sv) at 1 MHz, checks read replies,
  reconstructs the colours at each rising DAC clock and applies the same
  checker. The stand-in PLL rounds half a period to 10.417 ns.
  The build renders both PNGs into `sim_build/` and compares them byte
  for byte with the files on this page. A [separate test](test_render.py)
  changes one colour sample in a synthetic trace and checks that exactly
  one displayed dot changes.
- To regenerate both images, run `make images` in this directory. It
  simulates the wrapper and checks the trace before writing the PNGs.
  To draw them again from the checked capture alone, run
  `python3 render.py sim_build/pins.bin`.
- To regenerate the board module from this directory run
  `PYTHONPATH=../../../../sw python3 -m mimic.asm -f py vga.pio > vga_programs.py`.

The model and Verilog agreed for 4,656,692 clocks. The wrapper check
passed on 11,924,015 DAC samples, including setup and the live change.
Six one-clock faults inserted in a copy of a trace were all caught
(HS, VS, blanking, colour, HS during upload and intensity after a wrap).

Simulation ends at the digital pins. The Quartus fit, analogue levels,
cable, DAC latency and monitor lock remain untested.
