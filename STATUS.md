# Status and handoff

Last updated: 2026-12-02 (end of session 3). Deadline: 2027-01-18.

## Where it stands

| Area | State |
| --- | --- |
| Architecture and ISA | PIO-compatible core plus what a chip with no CPU next to it needs. Redesigned this session around what the block can route: one 32-word program memory per machine, all host-written state in latches |
| Toolchain | Assembler identical to `pioasm` on the official examples; reference model; host library; I2C and JTAG drivers |
| RTL | 4 machines, FIFOs, program memories, write sequencer, watchdog, loopback, pad overrides, SPI host with narrow FIFO words |
| Is the model PIO? | Compared with rp2040js on random programs and the 34 official ones: every difference explained (`docs/verification.md`) |
| Is the RTL the model? | Lockstep clean with flip-flop storage and with the real IHP latch cell; whole-chip tests pass in RTL and on a gate-level netlist; FIFO proven formally |
| Protocols demonstrated | **All 34 programs of the official pico-examples, unmodified**: UART TX and RX, SPI (both phases, with and without chip select), I2C master, WS2812 (serial and parallel), Manchester, differential Manchester, quadrature decoders (plain and sub-step), PWM, APA102 (both programs), ST7789 serial, clocked input, NEC infrared (transmit and receive), one-wire, HUB75. By other people: the Raspberry Pi Debug Probe's SWD program against a target model; 22 third-party programs (Pico-PIO-USB, pico-extras audio, SD card and video) agree with the reference emulator instruction by instruction. Our own: JTAG master, PS/2 receiver |
| Area | 435,000 um^2 synthesized (was 512,000 with half the program memory); 520,600 um^2, 43% of the block, after the flow's buffers |
| Physical | **The flow passes.** Four machines, density 50, hold margin 0.1: the `gds` run on `main` finished with routing clean, Magic DRC passed, LVS passed, no antenna violations, no setup or hold violations. Four more builds with neighbouring settings (density 55, hold margin 0.15, post-route timing repair, three antenna rounds) passed too. The latch check passed on the flow's own netlist. Not yet passed: the Tiny Tapeout gate-level test (its first run failed on the testbench, which connected power pins the IHP netlist does not have; fixed, rerun pending) and the precheck (still running when this was written). The viewer job fails because GitHub Pages is not enabled on the repository |
| Timing | Four machines, after routing, five passing builds: 32.2 to 34.2 ns in the slow corner (about 30 MHz), about 21 ns typical; hold slack 62 to 170 ps in the fast corner. Clock constraint 40 ns (25 MHz), met in every corner. About 550 to 760 slew and 80 to 120 capacitance warnings in every build |
| Extensions beyond PIO | Built: per-machine program memories, watchdog, loopback, pad overrides, narrow FIFO words, debug registers, IRQ flags as pins. Not built: CRC, line coder, pin LUTs, capture |

## Check first

1. **The gate-level test on the flow's netlist.** `gh workflow run
   gl_retest.yaml -f run_id=<gds run>` tests an existing build in minutes;
   the `gds` run on the newest commit does it as part of the four-hour build.
   Locally the same test passes 7/7 on the Yosys netlist.
2. **The precheck job** of the `gds` run: it had not finished.
3. Slew and capacitance warnings: find out which nets they are before
   deciding whether they matter (`runs/wokwi/*-openroad-stapostpnr/*/checks.rpt`
   in a build). Post-route repair made them worse, not better.
4. Delete the experiment branches and the status branch when no longer
   wanted: `exp/*`, `ci/explore-status`.

## Things only you can do

0. **Enable GitHub Pages** for the repository (Settings, Pages, Source:
   GitHub Actions). The `viewer` job of every build fails without it; see
   https://tinytapeout.com/faq/#my-github-action-is-failing-on-the-pages-part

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

## How to iterate on the physical design

- **On GitHub, several at once:** `gh workflow run explore.yaml -f cases='[...]'`
  (the header of `.github/workflows/explore.yaml` has an example). Each case
  is the real flow with keys laid over `src/config.json`; a report appears on
  the `ci/explore-status` branch every few minutes while it runs
  (`git fetch origin ci/explore-status && git show FETCH_HEAD:<run id>/<name>.txt`).
  About 13 jobs run at once; global routing is done after 20 minutes, detailed
  routing takes 30 to 90.
- **Locally, in six minutes:** `flow/local/run.sh <name> <density>` places and
  globally routes the Yosys netlist with OpenROAD, and `flow/local/map.py`
  draws where the overflow is and which block sits there. Good for "where and
  why"; its numbers are not the flow's.
- Every push to any branch starts a full `gds` run; cancel the ones you do
  not need.

## Suggested reading order (to own the design)

1. `docs/architecture.md`: the whole design and the reasons. Section 6 is the
   physical-design story and the most useful thing to be able to tell.
2. RP2040 datasheet, chapter 3 (PIO). Mimic's core is that chapter.
3. `sw/mimic/model.py`, `_execute()`: about 200 lines that define what every
   instruction does. If you understand this function you understand the chip.
4. `src/mimic_sm.v`: the same function as hardware. Compare the two side by
   side; they are written in the same order on purpose.
5. `src/mimic_cfg.v` and the write sequencer in `src/mimic_core.v`: why a
   latch is safe here, in forty lines.
6. `verif/lockstep/test_lockstep.py`: how model and RTL are held together.
7. `sw/tests/test_official_examples.py` and `test_i2c.py`: what running
   someone else's PIO program on this chip looks like.
8. `docs/verification.md`, the table of differences from rp2040js: each row is
   a small story about reading a datasheet carefully.

Questions worth being able to answer in an interview, all answered in the docs:
why did a design at 52% utilization not route; why does lowering the placement
density help, and why not always; what does a held flip-flop really cost in
this library and why does it need a hold buffer; why is a latch safe behind
the write sequencer and what goes wrong with an inferred latch that resets to
1; why four small memories beat one large one; why is nothing pipelined; why
does a set beat a clear on IRQ flags; what does lockstep not prove and what
covers that gap; what is k-induction and what did the FIFO proof need to
assume.

## Next steps, in order

1. **Close the physical build** (see "Check first"): DRC, precheck, gate-level
   test, timing numbers into the docs. Then look at the slew and
   capacitance warnings (93 and 11 in an earlier three-machine build).
2. **Margin.** The four-machine build routed at both densities that were
   run to the end (50 and 55), but the global router reports overflow at
   every setting. Cheap area that is
   left: the FIFOs (a quarter of the placed design; the TX side could be
   latches, the 8-deep joined mode costs two 8-to-1 read multiplexers per
   machine), the per-machine read-back multiplexer, and a daisy-chained read
   bus. `flow/local/` shows that most wires crossing the block belong to one
   machine's own datapath.
3. **Speed.** 32 MHz worst case is the fetch, decode, rotate, FIFO-decision
   loop. Fetching the next instruction from both possible addresses in
   parallel with execution would take the memory multiplexer out of it.
4. **Silicon check** (item 2 above) and any model change it forces.
5. **More protocols:** run Pico-PIO-USB's programs against a USB bus model
   (they are already compared with the emulator); CAN framing needs the
   extensions.
6. **Extensions:** virtual output pins, pin LUTs, CRC unit, line coder; timer
   and edge capture. Each costs area the block does not have to spare: decide
   after item 2.
7. **Formal:** the write sequencer (no latch enable while its data moves),
   SPI interface, pad merge, watchdog bound.
8. **On the board:** MicroPython driver for the demo board's RP2 (the host
   library is written to port directly); FPGA prototype if a board is at hand.
9. **Write-up** for the submission; this is weighted heavily by the judges.
   Most of its raw material is already in `docs/`.

## Known gaps and risks

- The Tiny Tapeout gate-level test and precheck have not yet passed on a
  flow-built netlist (see "Check first").
- Routing margin is thin: global routing reports 1,377 overflowing cells
  that the detailed router then resolves, and that count moved a lot between
  neighbouring density settings. A change to the RTL may need the density
  tried again.
- The latch enables are checked structurally on the netlist
  (`verif/netlist/check_latches.py`, also a job in the `gds` workflow), but
  that the sequencer holds address and data still around `sw_go` rests on
  lockstep, not on a proof.
- Static timing treats the latches as transparent and reports a path from
  the sequencer's data register through a latch into the datapath. It is a
  false path (the data is still by then) and it has not been excluded, so
  reported slack is pessimistic if that path is the worst one.
- "PIO-compatible" rests on identical encodings (pioasm), agreement with an
  independent emulator except where the datasheet backs Mimic, and official
  programs behaving correctly. It does not yet rest on silicon.
- Writes to configuration and program memory land one clock later than they
  did, and need two clocks each. Invisible over SPI; visible to anyone who
  drives the core's bus directly.
- Program memory cannot be read back directly (only through the machine).
- `OUT_STICKY` / `INLINE_OUT_EN` are not implemented.
- The chip-level RTL tests run the flip-flop build; the latch build is
  covered by lockstep with the cell model and by the gate-level tests.
- The SPI interface has no model of its own; it is covered by the seven
  whole-chip tests only.
