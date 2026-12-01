# Status and handoff

Last updated: 2026-12-01 (end of session 1). Deadline: 2027-01-18.

## Where it stands

| Area | State |
| --- | --- |
| Architecture and ISA | Decided and documented: PIO-compatible core plus extensions for a CPU-less chip |
| Toolchain | Assembler identical to `pioasm` on the official examples; reference model; host library |
| RTL | Core feature set complete: 4 machines, FIFOs, windowed memory, watchdog, loopback, SPI host, top level |
| Verification | Lockstep RTL vs model clean over 200k random cycles; whole-chip tests pass in RTL and on a Yosys gate-level netlist |
| Area | 508,800 um^2 of cells in a 1,225,000 um^2 block (42%) |
| Physical | **Nothing run yet.** No timing analysis, no place and route |
| Protocols demonstrated | UART TX, UART RX, SPI mode 0 (in simulation) |
| Extensions beyond PIO | Built: program windows, watchdog, loopback, debug registers, IRQ flags as pins. Not built: CRC, line coder, pin LUTs, capture |

## Things only you can do

1. **Sign up** for the competition if you have not: the form is linked from the
   blog post. It is not a commitment.
2. **Create the GitHub repository.** Easiest: "Use this template" on
   `TinyTapeout/ttihp-verilog-template`, then replace its contents with this
   tree (the workflow files here are the template's). Enable GitHub Actions and
   Pages. The first push runs the real flow and tells us timing and
   congestion, which is the biggest unknown left.
3. **Top module name.** It is `tt_um_tor1121_mimic`. Tiny Tapeout wants your
   GitHub user name in it; if `Tor1121` is not the account you will submit
   from, rename it in `info.yaml`, `src/`, `test/tb.v`, `test/Makefile`,
   `flow/` and the `Makefile` (one search and replace).
4. **The name "Mimic"** is a working title. Change it if you like.
5. Read `docs/ai-usage.md` and keep it true. The competition requires the
   write-up to say how AI was used.

## Suggested reading order (to own the design)

1. `docs/architecture.md`: the whole design and the reasons, 15 minutes.
2. RP2040 datasheet, chapter 3 (PIO). Mimic's core is that chapter.
3. `sw/mimic/model.py`, `_execute()`: about 200 lines that define what every
   instruction does. If you understand this function you understand the chip.
4. `src/mimic_sm.v`: the same function as hardware. Compare the two side by
   side; they are written in the same order on purpose.
5. `verif/lockstep/test_lockstep.py`: how the two are held together.
6. Run `make lockstep DUMP=1`, open the waveform, follow one UART byte.

Questions worth being able to answer in an interview, all answered in the docs:
why is nothing pipelined; why does a set beat a clear on IRQ flags; what does
the `phase` bit do; why does side-set fire on a stalled instruction; what did
the 64-word memory cost and why was it worth it; what does lockstep not prove.

## Next steps, in order

1. **Physical flow** (needs the repository): run the Tiny Tapeout action, read
   the timing and congestion reports, fix what they find. Decide the clock
   (50 MHz target). If congestion is a problem: share shifters, 32-word
   memory, or density settings, in that order.
2. **Independent oracle:** differential test of the model against rp2040js;
   resolve or document every difference.
3. **Formal:** SymbiYosys properties on the FIFO, program counter window, pad
   merge and watchdog.
4. **Protocols:** I2C master (with watchdog recovery), SPI modes 1 to 3, JTAG,
   SWD, PS/2, WS2812; sigrok decoders as oracles; run the official
   pico-examples programs unmodified where they apply.
5. **Extensions:** virtual output pins, pin LUTs, CRC unit, line coder, then
   USB low-speed and CAN framing on top of them; timer and edge capture.
6. **On the board:** MicroPython driver for the demo board's RP2 (the host
   library is written to port directly); FPGA prototype if a board is at hand.
7. **Write-up** for the submission; this is weighted heavily by the judges.

## Known gaps and risks

- No static timing analysis yet. The state machine is a long combinational
  path (fetch, decode, 32-bit shift, FIFO decision, next state); 50 MHz at the
  slow corner is not guaranteed.
- Four routing layers. 42% cell area should route, but that is an expectation,
  not a result.
- The model is the specification, and the model was written from the RP2040
  datasheet and one reading of it. Until the rp2040js comparison is done,
  "PIO-compatible" is verified for encodings (against pioasm) and for the
  example programs' behaviour, not exhaustively for semantics.
- `OUT_STICKY` / `INLINE_OUT_EN` are not implemented.
- Parameters other than 4 machines and 4-word FIFOs are not tested.
