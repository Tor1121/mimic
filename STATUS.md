# Status and handoff

Last updated: 2026-12-01 (end of session 2). Deadline: 2027-01-18.

## Where it stands

| Area | State |
| --- | --- |
| Architecture and ISA | Decided and documented: PIO-compatible core plus what a chip with no CPU next to it needs |
| Toolchain | Assembler identical to `pioasm` on the official examples; reference model; host library; I2C driver |
| RTL | 4 machines, FIFOs, windowed memory, watchdog, loopback, pad overrides, SPI host with narrow FIFO words, top level |
| Is the model PIO? | Compared with rp2040js on 100,000 random programs and the 34 official ones: every difference explained (`docs/verification.md`) |
| Is the RTL the model? | Lockstep clean over 200k random cycles; whole-chip tests pass in RTL and on a Yosys gate-level netlist; FIFO proven formally |
| Protocols demonstrated | From the official examples, unmodified: UART TX and RX, SPI (both phases, with and without chip select), I2C master, WS2812 (serial and parallel), Manchester, differential Manchester, quadrature decoder, PWM, APA102, ST7789 serial, clocked input (26 of 34 programs). Our own: JTAG master, PS/2 receiver |
| Area | 512,200 um^2 of cells in a 1,225,000 um^2 block (42%) |
| Physical | **First Tiny Tapeout build started on GitHub; result not known yet.** No timing numbers |
| Extensions beyond PIO | Built: program windows, watchdog, loopback, pad overrides, narrow FIFO words, debug registers, IRQ flags as pins. Not built: CRC, line coder, pin LUTs, capture |

## Things only you can do

1. **Sign up** for the competition if you have not: the form is linked from the
   blog post. It is not a commitment.
2. **Run `verif/silicon/pio_corner_cases.py` on a Raspberry Pi Pico** (any
   RP2040 or RP2350 board with MicroPython; nothing to wire). It asks real
   silicon the five questions where the model rests on a reading of the
   datasheet, and prints where they differ. It was written without hardware
   to try it on, so the first run may need a small fix; send back whatever it
   prints. This is the cheapest strong evidence the write-up can have.
3. **The name "Mimic"** is a working title. Change it if you like.
4. Read `docs/ai-usage.md` and keep it true. The competition requires the
   write-up to say how AI was used.

## Suggested reading order (to own the design)

1. `docs/architecture.md`: the whole design and the reasons, 15 minutes.
2. RP2040 datasheet, chapter 3 (PIO). Mimic's core is that chapter.
3. `sw/mimic/model.py`, `_execute()`: about 200 lines that define what every
   instruction does. If you understand this function you understand the chip.
4. `src/mimic_sm.v`: the same function as hardware. Compare the two side by
   side; they are written in the same order on purpose.
5. `verif/lockstep/test_lockstep.py`: how the two are held together.
6. `sw/tests/test_official_examples.py` and `test_i2c.py`: what running
   someone else's PIO program on this chip looks like.
7. `docs/verification.md`, the table of differences from rp2040js: each row is
   a small story about reading a datasheet carefully.
8. Run `make lockstep DUMP=1`, open the waveform, follow one UART byte.

Questions worth being able to answer in an interview, all answered in the docs:
why is nothing pipelined; why does a set beat a clear on IRQ flags; what does
the `phase` bit do; why does side-set fire on a stalled instruction; what did
the 64-word memory cost and why was it worth it; what does lockstep not prove
and what covers that gap; why does the official I2C program need an inverted
output enable; what is k-induction and what did the FIFO proof need to assume.

## Next steps, in order

1. **Physical flow:** read the result of the `gds` workflow run (timing,
   congestion, DRC, the gate-level test on the routed netlist) and fix what it
   finds. Clock target is 50 MHz. If timing fails, the long path is fetch,
   decode, 32-bit shift, FIFO decision, next state inside one state machine.
   If congestion is a problem: share shifters, 32-word memory, or density
   settings, in that order.
2. **Silicon check** (item 2 above) and any model change it forces.
3. **More protocols:** the other 8 official programs (IR NEC, one-wire,
   HUB75, apa102_rgb555, sub-step quadrature); then our own: SWD, CAN and USB
   framing (these need the extensions).
4. **Extensions:** virtual output pins, pin LUTs, CRC unit, line coder, then
   USB low-speed and CAN framing on top of them; timer and edge capture.
5. **Formal:** SPI interface, pad merge, watchdog bound.
6. **On the board:** MicroPython driver for the demo board's RP2 (the host
   library is written to port directly); FPGA prototype if a board is at hand.
7. **Write-up** for the submission; this is weighted heavily by the judges.
   Most of its raw material is already in `docs/`.

## Known gaps and risks

- No static timing analysis result yet. The state machine is a long
  combinational path; 50 MHz at the slow corner is not guaranteed.
- Four routing layers. 42% cell area should route, but that is an expectation,
  not a result.
- "PIO-compatible" now rests on three things: identical encodings (pioasm),
  agreement with an independent emulator except where the datasheet backs
  Mimic, and official programs behaving correctly. It does not yet rest on
  silicon. Two rules were changed this session after re-reading the datasheet
  (PULL under autopull; delay of a host-written instruction). The first is
  in the silicon check; the second rests on the official Manchester example
  using it.
- `OUT_STICKY` / `INLINE_OUT_EN` are not implemented.
- Parameters other than 4 machines and 4-word FIFOs are not tested.
- The SPI interface has no model of its own; it is covered by the six
  whole-chip tests only.
