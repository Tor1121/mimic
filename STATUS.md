# Status

Last updated: 2026-12-06, 21:30 UTC (session 3); the box below on Dec 7.

> **Dec 7: Ethernet receiving is in `main`.** Branch `eth-rx` was merged
> after its complete build passed every job (`gds` run 47745599249: layout,
> precheck, all sixteen whole-chip tests on the routed circuit). Density
> 40. Since the table below was written, programs were added too (SPI
> and I2C targets, the logic analyser): see
> [docs/protocols.md](docs/protocols.md). `main`'s run 47836804872 passed
> every job. **Then the clock went to 40 MHz:** with timing-driven
> placement the complete build at 25 ns passed every job (`gds` run
> 47836899335, commit 8245324; 0.77 ns to spare in the slow corner, 108 ps
> of hold slack, 556,300 um^2, no overflow), and it was merged the same
> day. **Dec 8: one rule changed to what a real RP2040 does** (an IN with
> autopush that waits for room in the RX FIFO takes nothing and runs
> again; measured on a Pico by the project's owner). The complete build
> of that change passed every job (`gds` run 47966528228, commit b164134;
> 0.36 ns to spare in the slow corner, 166 ps of hold slack, 556,500 um^2,
> no overflow) and it was merged. That run is the sign-off of record. The
> tables below are older.

## Where it stands

| Area | State |
| --- | --- |
| Architecture and ISA | PIO-compatible core plus what a chip with no CPU next to it needs. Redesigned this session around what the block can route: one 32-word program memory per machine, all host-written state in latches |
| Toolchain | Assembler identical to `pioasm` on the official examples; reference model; host library; desk-top bench with waveform output (`mimic.sim`); the SPI bus class shared by the simulations and the board; I2C, JTAG and DMX512 drivers; board code for the demo board's MicroPython (connection, self-test), run under MicroPython against recorded traffic but not on hardware |
| RTL | 4 machines, FIFOs, program memories, write sequencer, watchdog, loopback, pad overrides, SPI host with narrow FIFO words, FIFO links (a chain, machine 0 to 3), CRC unit, and the units for USB: a clock divider that follows the line's edges and a line coder in each machine. `EXTCTRL.STATIRQ`, STATUS held by an IRQ flag (one AND and one OR per machine), and `CODER_CTRL.MANCH`, a Manchester setting of the line coder, with which the chip sends 10BASE-T Ethernet frames (both signed off on Dec 6); and `CODER_CTRL.LEVELS`, stuffing on equal levels of either kind, for CAN (on `main` since Dec 6) |
| Is the model PIO? | Compared with rp2040js on random programs and the 34 official ones: every difference explained (`docs/verification.md`) |
| Is the RTL the model? | Lockstep clean with flip-flop storage and with the real IHP latch cell; whole-chip tests pass in RTL and on a gate-level netlist; FIFO pair, write sequencer and SPI block proven formally (the SPI block against a description of the protocol written from the pins, for every master that keeps the timing rules) |
| Protocols demonstrated | **All 34 programs of the official pico-examples, unmodified**: UART TX and RX, SPI (both phases, with and without chip select), I2C master, WS2812 (serial and parallel), Manchester, differential Manchester, quadrature decoders (plain and sub-step), PWM, APA102 (both programs), ST7789 serial, clocked input, NEC infrared (transmit and receive), one-wire, HUB75. By other people: the Raspberry Pi Debug Probe's SWD program against a target model; Pico-PIO-USB sending and receiving a full-speed USB packet on three machines, checked by a separate line decoder; 22 third-party programs (Pico-PIO-USB, pico-extras audio, SD card and video) agree with the reference emulator instruction by instruction. Our own: JTAG master, PS/2 receiver, DMX512 transmitter (`docs/tutorial.md`: written from the timing diagram, run on the model, the RTL and the gate-level netlist); a DMX512 receiver and, with it, a lighting desk driving a WS2812 strip through two linked machines with no host (`sw/examples/dmx_rx.pio`, model, RTL, gate level) |
| Area | The signed-off build (aee6edc, with Ethernet sending): 440,300 um^2 synthesized, 565,500 um^2 of cells after the flow's buffers, 47% of the block. The sign-off before it (325aa3c, with the USB units and the status flag): 438,700 um^2 synthesized, 559,400 um^2 of cells, 46% of the block. The sign-off before it (ae78e72): 438,000 um^2 synthesized, 557,900 um^2 of cells. The sign-off before it (b485c77, without them): 428,000 um^2 synthesized, 545,900 um^2 of cells, 45% of the block. On the way there (Dec 4 and 5): three behaviour-preserving rewrites took 24,000 um^2 off the synthesized design (FIFO pair as two banks, one decrementer and one result value in the state machine, redundant rotate masks; `flow/ablate.py` measures what each part costs); the FIFO links added 4,300 and the CRC unit 12,600. The sign-off before it (dab4e59, without links and CRC unit) was 437,000 synthesized and 566,500 um^2 placed |
| Physical | **The current design, with `CODER_CTRL.LEVELS`, passed the complete build on Dec 6: `gds` run 47680974386** (made on branch `can` at d9a9f7c, whose `src/` is `main`'s; density 42): build with Magic DRC and LVS clean, no antenna, setup or hold violation, precheck, gate-level test 15/15 on the flow's netlist, latch check (2,726 latches), viewer. Cells 562,900 um^2 (46.6%), wire 3.11 m, overflow 552; paths 27.4 ns slow (36 MHz) / 20.1 typical / 15.8 fast; hold slack 125 ps fast (362 typical, 731 slow); slew 0, cap 1. **`main`'s own `gds` run of the merge, 47703655657 (commit 89159bf), is the sign-off of record:** every job passed (build, precheck, gate-level test 15/15, latch check, viewer), and every figure is the branch build's to the last digit. **The sign-off before it: commit aee6edc, `gds` run 47645219092** (Dec 6): four machines, FIFO links, CRC unit, the USB units, the status flag, and the Manchester setting of the line coder (Ethernet sending); density 42. Every job passed: the build (routing clean, Magic DRC, LVS, no antenna, setup or hold violations), the precheck, the gate-level test on the flow's netlist (13/13), the latch check (2,725 latches), the viewer. Global-routing overflow 664, wire 3.03 m. Every figure is that of the experiment build of the same sources (run 47622800547, Q2). `main`'s head differs from aee6edc in documents and in `sw/` only; the gate-level test was repeated on that netlist with the USB programs as rewritten later that day and with the fourteenth test, the DMX512-to-LED bridge (`gl_retest` run 47663469452, 14/14), and again after each later change to the programs that day (runs 47675976211, 47690415232 and 47692679000, 14/14 each). **The sign-off before it: commit 325aa3c, `gds` run 47596298458** (Dec 6): the same without the Manchester setting; density 54. Every job passed (gate-level test 12/12). Global-routing overflow 2, wire 2.93 m. **The sign-off before it: commit ae78e72, `gds` run 47524402088** (Dec 5): the same without the status flag; density 48. Every job passed: the build (routing clean, Magic DRC, LVS, no antenna, setup or hold violations), the precheck, the gate-level test on the flow's netlist (12/12, the USB control read among them), the latch check, the viewer. Global-routing overflow 822, wire 3.02 m. `main`'s head differs from ae78e72 in documents and in `sw/` only; the gate-level test was repeated on that netlist with the changed USB driver (`gl_retest` run 47544459234, 12/12). **Two cautions from the experiment builds next to it** (section 6 of the architecture notes): the same sources at density 50 do not build (the detailed router stops with an error), and the hold slack at 48 is 57 ps where density 52 has 159 ps, so build the next change to `src/` at 52 as well. **The sign-off before it: commit b485c77, `gds` run 47496124798** (Dec 5). Four machines, FIFO links, CRC unit; density 48, hold margins 0.15 / 0.10, design repair margin 80%. Every job passed: the build (routing clean, Magic DRC, LVS, no antenna, setup or hold violations), the Tiny Tapeout precheck, the gate-level test on the flow's netlist (11/11), the latch check on that netlist, and the layout viewer. Global-routing overflow 10 (the sign-off build before it had 4,102). **One build before it failed, and why matters:** the same design at density 50 (commit 9b677ef, run 47473309756) passed routing, antennas, LVS and timing, and Magic's design rule check then found one Metal2 shape under the minimum area that the router had not reported. It is a shape the router left, not a fault of the design; the flow repeats exactly, so another layout needed another setting. A build can fail this way after any change to `src/`; the experiment workflow now runs through Magic's check (`-f to=Magic.DRC`). **Until Dec 5, 13:00 UTC the experiment workflow used an older version of the flow than the sign-off build (LibreLane 3.1.0.dev4 against dev8), so its layouts were not the sign-off's**: its comparisons hold, its exact figures and its "clean" do not carry over (section 6 of the architecture notes). From explore run 47522634291 on it reads the version from the sign-off action, and that run's build of b485c77 matches the sign-off build at global routing to the last digit. Earlier sign-offs: dab4e59 (run 47248053275: without links and CRC unit), 2dcf754 (repair margin 70%), 3ee4b14 (the flow's default margin). A commit after b485c77 that touches only documents does not need a new sign-off: `git diff b485c77 -- src test` says whether it does |
| Timing | The signed-off build (aee6edc), after routing: 27.3 ns in the slow corner (36 MHz), 20.1 ns typical (49 MHz), 15.8 ns fast; hold slack 166 ps in the fast corner (371 ps typical, 741 ps slow); clock constraint 40 ns (25 MHz), met in every corner. Two pins over the slew limit, one over the capacitance limit. The sign-off before it (325aa3c, density 54): 25.6 / 19.1 / 15.2 ns, hold slack 167 ps. The sign-off before it (ae78e72, density 48): 26.7 / 19.6 / 15.5 ns, hold slack 57 ps. The slowest path starts on an input pad and assumes its signal 8 ns late; before the USB units it was 23.4 / 17.0 / 13.9 ns with 153 ps of hold slack. Nine pins over the slew limit, one over the capacitance limit; with the flow's default repair margin there were about 600, and the slow-corner path was 32 to 34 ns |
| Extensions beyond PIO | Built: per-machine program memories, watchdog, loopback, pad overrides, narrow FIFO words, debug registers, IRQ flags as pins, FIFO links between machines (host-free protocol bridges), a shared CRC unit (any width to 32, two parameter sets, checks and appends; `docs/registers.md`). Merged and signed off on Dec 5: a clock divider that follows the line's edges, a line coder in each machine (NRZI, bit stuffing), and with them a low-speed USB device in four programs that does a control read by itself (`docs/architecture.md`, section 7; 12,000 to 17,000 um^2 after routing). Next, in the order the project owner chose (Dec 4): pin lookup tables (USB turned out not to need them). Not planned: edge capture |

## Check first

1. **The design with the CAN setting passed the complete build (`gds` run 47680974386, branch `can`, Dec 6) and was merged into `main` the same evening; `main`'s own `gds` run of the merge, 47703655657 (commit 89159bf), passed every job and is the sign-off of record.** Before it: aee6edc (Ethernet sending, density 42), `gds` run 47645219092. **The design now routes well only at densities 42 and 44** (46, 52 and 54 stop in the router; table in section 7 of the architecture notes, "Ethernet, sending"): before any further change to `src/`, run quick builds to global routing (`-f to=OpenROAD.GlobalRouting`, twenty minutes) at several densities, and expect to have to pay for what is added. Before the next change to `src/` goes to
   `main`, build it as an experiment at densities 48 and 52 through
   Magic's check (`gh workflow run explore.yaml --ref exp/report -f
   to=Magic.DRC ...`); since Dec 5 an experiment build is the build the
   sign-off will do. Prefer the density with more hold slack. If a later change to `src/`
   makes a build fail, the settings that were signed off before are the
   places to go back to: repair margin 70% (commit 2dcf754) and the flow's
   default (commit 3ee4b14); section 6 of the architecture notes has the
   fourteen experiment builds around them. To read the figures of any
   finished `gds` run: `gh workflow run explore.yaml --ref exp/report -f
   run_id=<run> -f cases='[{"name":"none"}]'` (the `gds` log truncates its
   own timing table).
2. A full build takes three and a half to four hours and every push starts
   one. After a change that does not touch `src/`, `test/` or
   `src/config.json`, `gl_retest.yaml` and the earlier build are enough;
   before submitting, the newest commit needs its own passing `gds` run.
3. Housekeeping: the experiment branches and the status branch (`exp/*`,
   `ci/explore-status`) can be deleted when no longer wanted.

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

## Reading order for someone new to the code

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

## Next steps, in order

1. **Done: the slew warnings.** Two pins remain, 0.5 ns over the limit.
2. **Done: margin.** Three rewrites that change no behaviour took 5.4%
   off the synthesized area, and the global router's overflow fell by two
   thirds; with the FIFO links as a chain it is near zero (section 3 and
   section 6 of the architecture notes).
3. **Features, in the order the project owner set on Dec 4.** Done: FIFO links, CRC
   unit, the line coder and what else a low-speed USB device needed (a
   clock divider that follows the line's edges, a counting jump that waits
   for stuff bits, a pin for "the pair is driven"; `docs/usb-notes.md` has
   the route there). A whole enumeration runs on the model
   (`usb_device.Control` against a modelled host), with STALL for
   requests it does not know, and a token for the device now ends the
   transfer before it in hardware (`EXTCTRL.STATIRQ`). Since Dec 6 the
   programs take a line as bad as the USB tables allow (edges 75 ns off,
   the last bit 300 ns long, the first 60 ns wide or narrow) and a driver
   that looks only every few milliseconds; before that they did neither
   (`docs/architecture.md`, "How much a real line may wobble" and "A driver
   as slow as a real one"). Also Dec 6: a fault as old as the sending
   program, found and fixed: a payload ending in six ones went out one CRC
   bit short ("A stuff bit between the data and its checksum"); and the
   driver's test for a bus reset, which ends of packet could fool ("An end
   of packet taken for a reset"; found by simulating the FPGA wrapper with
   the board's scripts, `flow/fpga/de10_standard/sim`). Open on
   USB: OUT data that is not a multiple of four bytes, a
   second endpoint; it has not met a real host.
   Pin lookup tables (once next on the list): postponed by the owner on Dec 5,
   USB turned out not to need them.
   **Order agreed with the project owner on Dec 5 and 6, and where it stands:**
   (a) Ethernet sending: done, signed off. (b) FPGA kit for a
   DE10-Standard: written, not built (item 8). (c) CAN: **done Dec 6, as a node on three machines**
   (`docs/can-notes.md`). The plan's premise was wrong: the line coder
   stuffed after a run of ones (USB's rule), and CAN stuffs after five
   equal levels of either kind. The owner was shown two ways (framing in
   software and a listen-only receiver; or one more coder setting,
   `CODER_CTRL.LEVELS`) and the trial builds of the second (explore runs
   47667305184 and 47669276994: clean at densities 42 and 44, one hold
   violation at 40), and decided for the setting if the complete build was
   clean. Transmitter, receiver with ACK, and an arbiter; 54 tests against
   a second node written from the specification; whole-chip test
   `can_node`. Not done: error frames, 29-bit identifiers, a filter; no
   real transceiver yet.
   (d) A host-free bridge, DMX512 to an
   LED strip: done Dec 6 (`sw/examples/dmx_rx.pio`, "FIFO links" in the
   architecture notes). (e) Ethernet receiving: merged Dec 7 (see the top). Then: the remaining documents in the plain style
   (`verification.md`, `registers.md`, `isa.md`, this file), a walkthrough
   page for the judges.
4. **Speed, after the features.** 42 MHz in the slow corner at the last
   sign-off; with the USB units the slowest path starts on an input pad
   and is 2 to 5 ns longer in experiment builds (section 7). Fetching the next instruction from both possible addresses in
   parallel with execution would take the memory multiplexer out of the
   longest loop; look at the newest build's timing report first.
5. **Silicon check:** run `verif/silicon/pio_corner_cases.py` on a Raspberry
   Pi Pico (any RP2040 or RP2350 board with MicroPython; nothing to wire).
   It asks real silicon the five questions where the model rests on a
   reading of the datasheet, and prints where they differ. It was written
   without hardware to try it on, so the first run may need a small fix.
   Not yet run. Then any model change it forces.
6. **Write-up**, after a feature freeze around Jan 4.
7. **Formal:** pad merge, watchdog bound (the FIFO pair, the write
   sequencer and the SPI block are proven).
8. **On the board:** `sw/board/` is written and runs under MicroPython
   against recorded traffic; the lines that touch the demo board's SDK are
   untested until there is a board. An FPGA prototype would test them, and
   the SPI timing, months before the chip returns.
   **The FPGA kit is written (Dec 6) and has never been built or run:**
   `flow/fpga/de10_standard/` wraps the chip for a DE10-Standard (a
   Quartus project, pins from the board's manual), `sw/board/pico_fpga.py`
   connects a Pico as the host, and `sw/board/usb_demo.py` is a USB device
   to plug into a real computer. The README there has the wiring and the
   steps. A first try on the board is planned for mid-December.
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
- `SpiModel` in `sw/mimic/spi.py` reproduces transactions, not clocks. The
  RTL's SPI block is covered by its proof (`verif/formal/spi.sby`) and the
  fourteen whole-chip tests; what neither covers is metastability and pad delay
  on the SPI pins.
- The SPI proof is included into `src/mimic_spi.v` by three lines inside
  `ifdef FORMAL`, which no build defines. The signed-off build is of a
  commit that has them, and its figures are identical to the build before
  them.
- `sw/board/tt_demo.py` has never met a board.
