# Status and handoff

Last updated: 2026-12-03, 19:50 UTC (session 3). Deadline: 2027-01-18.

## Where it stands

| Area | State |
| --- | --- |
| Architecture and ISA | PIO-compatible core plus what a chip with no CPU next to it needs. Redesigned this session around what the block can route: one 32-word program memory per machine, all host-written state in latches |
| Toolchain | Assembler identical to `pioasm` on the official examples; reference model; host library; desk-top bench with waveform output (`mimic.sim`); the SPI bus class shared by the simulations and the board; I2C, JTAG and DMX512 drivers; board code for the demo board's MicroPython (connection, self-test), run under MicroPython against recorded traffic but not on hardware |
| RTL | 4 machines, FIFOs, program memories, write sequencer, watchdog, loopback, pad overrides, SPI host with narrow FIFO words |
| Is the model PIO? | Compared with rp2040js on random programs and the 34 official ones: every difference explained (`docs/verification.md`) |
| Is the RTL the model? | Lockstep clean with flip-flop storage and with the real IHP latch cell; whole-chip tests pass in RTL and on a gate-level netlist; FIFO proven formally |
| Protocols demonstrated | **All 34 programs of the official pico-examples, unmodified**: UART TX and RX, SPI (both phases, with and without chip select), I2C master, WS2812 (serial and parallel), Manchester, differential Manchester, quadrature decoders (plain and sub-step), PWM, APA102 (both programs), ST7789 serial, clocked input, NEC infrared (transmit and receive), one-wire, HUB75. By other people: the Raspberry Pi Debug Probe's SWD program against a target model; Pico-PIO-USB sending and receiving a full-speed USB packet on three machines, checked by a separate line decoder; 22 third-party programs (Pico-PIO-USB, pico-extras audio, SD card and video) agree with the reference emulator instruction by instruction. Our own: JTAG master, PS/2 receiver, DMX512 transmitter (`docs/tutorial.md`: written from the timing diagram, run on the model, the RTL and the gate-level netlist) |
| Area | 437,000 um^2 synthesized (was 512,000 with half the program memory); 543,000 um^2, 45% of the block, after the flow's buffers |
| Physical | **Signed off, as far as Tiny Tapeout's own checks go.** Four machines, density 50, hold margin 0.1. The `gds` workflow passes every job on three successive states of the repository, the last being commit eec656d (write sequencer as its own module; `src/` is unchanged since, the commits after it, up to 3ee4b14, add tests and software, and the build of 3ee4b14 passed every job too): the build (routing clean, Magic DRC, LVS, no antenna, setup or hold violations), the Tiny Tapeout precheck, the gate-level test on the flow's netlist (7/7), the latch check on that netlist, and the layout viewer. Four builds with neighbouring settings passed the flow. **Since then `src/config.json` asks the flow for more buffering (repair margin 70%, see Timing), and the `gds` workflow passed every job on that commit too (2dcf754, run 47095477189). That is the signed-off state. The head has since moved the margin to 80% and waits for its own `gds` run** |
| Timing | The signed-off build (repair margin 70%), after routing: 26.6 ns in the slow corner (37 MHz), 19.4 ns typical (51 MHz); hold slack 101 ps in the fast corner; clock constraint 40 ns (25 MHz), met in every corner; 543,000 um^2 of cells (45%); 74 slew and 9 capacitance warnings (worst slew 4.68 ns against 2.51 ns), down from about 600 with the flow's default margin. With the margin at 80% (four experiment builds, not yet a signed-off one): 23 to 26 ns slow (39 to 43 MHz), 17.5 to 19 ns typical, hold slack 99 to 105 ps, 3 to 12 slew warnings, about 562,000 um^2 |
| Extensions beyond PIO | Built: per-machine program memories, watchdog, loopback, pad overrides, narrow FIFO words, debug registers, IRQ flags as pins. Not built: CRC, line coder, pin LUTs, capture |

## Check first

1. The sign-off of the 80% repair margin: the `gds` run of the commit that
   set it must pass every job (build, precheck, gl_test, latches). Four
   experiment builds at 80% (densities 45, 48, 50, 52) routed clean with 3
   to 12 slew warnings and a 23 to 26 ns slow-corner path; section 6 of the
   architecture notes has all fourteen builds. If the `gds` run fails, set
   the two `DESIGN_REPAIR_MAX_*_PCT` lines back to 70: that configuration
   is signed off (commit 2dcf754, run 47095477189).
2. A full build takes three and a half to four hours and every push starts
   one. After a change that does not touch `src/`, `test/` or
   `src/config.json`, `gl_retest.yaml` and the earlier build are enough;
   before submitting, the newest commit needs its own passing `gds` run.
3. Delete the experiment branches and the status branch when no longer
   wanted: `exp/*`, `ci/explore-status`.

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

0. `docs/tutorial.md`: one protocol from timing diagram to netlist. Run
   `sw/examples/dmx_demo.py` and open the waveform; then change the program
   (make the break longer, add a third stop bit) and watch the tests react.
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

1. **Confirm the sign-off with the 80% repair margin** (see "Check first")
   and put that build's own figures into the table above.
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
5. **More protocols:** a USB device model that answers (token, data,
   handshake) on top of the packet test; CAN framing needs the extensions.
6. **Extensions:** virtual output pins, pin LUTs, CRC unit, line coder; timer
   and edge capture. Each costs area the block does not have to spare: decide
   after item 2.
7. **Formal:** SPI interface, pad merge, watchdog bound (the FIFO pair and
   the write sequencer are proven).
8. **On the board:** `sw/board/` is written and runs under MicroPython
   against recorded traffic; the lines that touch the demo board's SDK are
   untested until there is a board. An FPGA prototype would test them, and
   the SPI timing, months before the chip returns.
9. **Write-up** for the submission; this is weighted heavily by the judges.
   Most of its raw material is already in `docs/`.

## Known gaps and risks

- Routing margin is thin: global routing reports 1,377 overflowing cells
  that the detailed router then resolves, and that count moved a lot between
  neighbouring density settings. A change to the RTL may need the density
  tried again.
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
- The SPI interface has no cycle-accurate model of its own: `SpiModel` in
  `sw/mimic/spi.py` reproduces transactions, not clocks. The RTL's SPI block
  is covered by the nine whole-chip tests only.
- `sw/board/tt_demo.py` has never met a board.
