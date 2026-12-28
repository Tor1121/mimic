# Status

Last updated: 2026-12-25.

Where the project stands today, what is next, and what is known to be
missing. [The log](docs/verification-log.md) records selected checks. The reasons for the
design are in [docs/architecture.md](docs/architecture.md).

## Where it stands

For the frozen chip, see [the memory waiver](docs/memory-waiver.md),
[timing at each corner](docs/timing-margins.md) and
[what runs together](docs/running-together.md).

| Area | State |
| --- | --- |
| The design | Four state machines with the Raspberry Pi Pico's PIO instruction set, a 32-instruction program memory each, and what a chip with no processor beside it needs: FIFO links between machines, a stall watchdog, two CRC units, a line coder (NRZI, two kinds of bit stuffing, Manchester), a Manchester receiver for Ethernet, a clock divider that follows the line's edges, loopback and readable state for testing. Beside the machines, a memory of 2,048 words of 16 bits in two halves ("the store", one macro from the process's library): it holds further 32-instruction pages that a machine can swap in by itself, and streams of data that the chip feeds to a machine's queue or collects from one ([docs/store-study.md](docs/store-study.md)). An SPI port is the only way in |
| Can it be made? | The complete build of this source passed on December 28 (`gds` run 52214099703, commit `bd4c4ca`). The build used LibreLane 3.1.0 and Yosys 0.72. The checks of the memory's power were then [repeated with 3.1.0.dev4](docs/two-step-check.md) on the same layout and passed. Verilog replay passed on the same Verilog. No LVS or antenna error, none of the router's design rules broken; Tiny Tapeout's precheck, which runs the process's own design-rule check, passes; the whole-chip tests pass on the routed circuit. **Magic still checks the whole layout.** Its errors alone no longer stop the flow. The [replacement check](docs/memory-waiver.md) found all 229,419 boxes inside the foundry memory and none naming the power stripe layer. **Since December 14 the chip is placed, routed and written out with the foundry's outline file of the memory block as it comes.** That file calls some gaps in the block's supply columns occupied, where its layout has no metal, and three of the flow's checks stop on them. For those three checks only, a step of the build makes a temporary copy with those rectangles cut out, and refuses if the layout has metal in any of them; the checks keep their settings ([docs/store-study.md](docs/store-study.md), "The foundry's outline throughout the build"). Before, the whole build read such a copy |
| Clock | The 48 MHz build (20.833333 ns period) passes all three corners. The smallest setup margin is 0.704743 ns at 1.08 V and 125 °C. The smallest hold margin is 201.714 ps at 1.32 V and −40 °C. [The reports](docs/timing-margins.md) include 0.25 ns of clock uncertainty. We chose 48 MHz because our [full-speed USB implementation](sw/tests/test_usb_full_speed.py) uses four clock cycles per bit at 12 Mbit/s. The competition sets no clock target. |
| Size | 671,660 µm² of cells occupy 55.59% of the core (54.82% of the die). Memory takes another 140,183 µm² (11.60% of the core). [area report](https://github.com/Tor1121/mimic/actions/runs/52267500810/job/161636006307). 3.301477 m of wire |
| Violations | Setup / hold 0 / 0, slew / capacitance / fanout 0 / 0 / 0, routing / antenna / LVS 0 / 0 / 0 |
| Protocols | **64 wire families**, **24** read by sigrok, and **39** [device protocols](docs/protocols.md#device-trials-on-december-18), all read by sigrok. We chose these devices and the [latest wire trials](docs/protocols.md#wire-trials-on-december-19) here, unlike the held-out rounds. 34 programs of the official pico-examples and 22 by other people run unchanged. |
| Is the model a PIO? | Checked against the official assembler, [an emulator](verif/oracle/differential.py) on the compared steps of 100,000 random programs (about 42% stopped early at known differences), and six questions put to a real RP2040, one of which changed a rule on December 8, and 300 random programs run on one, all as the model says. When an IN instruction waits for room in the receive queue, it reads the pin when space opens. Release 1.4.4 of rp2040js fixed this on the emulator too. With [bits 4 and 6 of PIO_COMPAT](docs/registers.md#pio_compat) set, the model also keeps a Pico W's timing in all 14,414 cases run on one. With them off, the chip is [the one of December 25](docs/off-is-main.md) on every clock, by proof |
| Is the circuit the model? | [Verification](docs/verification.md) separates random core comparison, eligible protocol replay, ten formal proofs and routed equivalence for every input and state at the cut boundary. Both storage modes use 20 seeds of 5,000 cycles in CI. The replay of this source compared 128,049,506 clocks, with 46 models left out because a test had altered them. The 66 pin tests passed on RTL and the routed netlist |
| Would the tests notice a fault? | **10 planted faults changed documented behaviour and went unnoticed until we added pin tests.** Time limits hid 9 of them. The old tool counted a timeout as a catch. The last fault passed every old check. Of 1,900 hardware faults, 14 do not build. Standing checks now catch 1,814. The other 72 cannot change behaviour. Machine-checked proofs cover 72 verdicts and 0 rely on reading the code. [Results](verif/mutation/unnoticed/results.md). Those counts are for the chip before December 25. In the chip of December 25 we planted a sample of 240: 225 were caught, 13 were not and 2 were not counted. [One of the 13 mattered](verif/mutation/e2double/README.md) and has a check now. The lines changed since then took 48 more, and every one is caught ([30](verif/formal/off/faults.txt) and [18](verif/formal/program/refill/results.txt)) |
| Witnesses nobody here wrote | Sigrok reads all device rows, from the first [19 distinct device protocols](docs/protocols.md#device-roles-and-replies) through the latest [device trials](docs/protocols.md#device-trials-on-december-18), and the wire families in the [decoder table](docs/protocols.md#read-by-a-decoder-nobody-here-wrote). The Linux kernel pings the modelled chip over Ethernet |
| Real hardware | The chip has not been manufactured. An FPGA version runs on a DE10-Standard board (December 8, 11, 13 and 21). Driven by a Raspberry Pi Pico over SPI, it passes its self-test, records its own pin as a logic analyser, and plays both ends of DMX512 and DALI (and of SPI, where one of our example programs turned out to be wrong at some timings). As a USB device it was found by a Windows laptop, and a program on the laptop then read the board's switches and set its lights through it. It talks UART and I2C with the Pico's own UART and I2C controller, the store's four parts run on it, and it takes FIFO data on four lines. On December 13, the FPGA version did all of that again, with the four changes of December 12 tried from the Pico as well, and Ethernet met a real cable: an ordinary network adapter took the chip's frames, and the host composed ping replies. The earlier linked queues carried 299 of 300. On December 21 it ran at 48 MHz as a [full-speed USB keyboard](flow/fpga/de10_standard/README.md#december-21-2026) on a Windows laptop, and at 40 MHz the store path carried 299 of 300 pings. On a real RP2040, 300 random programs came out as the model says |

<details>
<summary>Protocol counts through the second batch</summary>

Wire protocols span **42 protocol families** at this milestone. The
35 protocol families tested against the protocol itself by December 14
grew by [seven on December 15](docs/protocols.md#seven-families-added-on-december-15).
The first batch covered **15 device protocols** and the second brought
the count to **19 distinct device protocols**. By December 17 we had
**34** device protocols.

</details>

## What is next

1. **The held-out round: done** (December 10). A public random number
   picked eight protocols from sigrok's list of decoders, and each got a
   program in one try. The same AI model that wrote the chip's code wrote
   rounds one and two in fresh sessions, one per protocol. Each got the
   frozen checkout with docs, examples and tests, a brief and one public
   specification. It could run the pinned decoder but was told not to
   read its source. No working history or sibling sessions were supplied. Four speak the protocol (a humidity sensor's bus, multi-channel
   audio, an 8048's memory bus, a 125 kHz identity card), three speak part
   of it (a debug port, infrared remotes, the PC's LPC bus at 20 of its 33
   MHz), and one row does not count because the organising session named
   a specification that could not be opened. None was shown not to fit.
   What the sessions missed in the chip is listed there, and is the next
   list of work. [docs/held-out.md](docs/held-out.md), "Results".
   **A second round was run on December 11** on the design of that day,
   with eight other protocols drawn from the 32 the first round left
   (a Siemens memory chip, radio tags, the Dreamcast's controller bus,
   GPIB, FlexRay, the German time signal, the Z80's bus, Atmel's
   programming interface). Seven speak the protocol and one speaks part
   of it (the Z80's bus has more lines than the chip has pads). Seven of
   the eight sessions used the store. The brief named it. The sessions could read
   the first round's runs, so the two results are not to be compared as
   if nothing else had changed. What they missed this time: a program
   cannot write the store at an address (three sessions), and a machine
   can wait for one pin only (three):
   [docs/held-out-2.md](docs/held-out-2.md), "Results".
   A program can now write to the store. A word a
   program pushes with bit 26 set is written to the store at the address
   it names, two clocks later, and `sw/examples/store_ram.pio` is a
   memory of 16 words that whoever is at the pins reads and writes with
   the host silent ([docs/registers.md](docs/registers.md), "The store",
   writing at an address). The complete build includes the two new flip-flops.
   The model and Verilog agree on every clock tested.
   At 48 MHz the first item, a faster way in for data than SPI at 6 Mbit/s,
   has a first answer that changes nothing in the chip: a transaction that
   only writes may run at a sixth of the chip's clock, 8 Mbit/s, and at
   a quarter, 12 Mbit/s, with the port's spike filter switched off, which
   is proven and tested but not yet measured on a board
   ([docs/registers.md](docs/registers.md), "SPI framing"). The chip also moves
   FIFO data on four lines at 24 Mbit/s at the ordinary SPI clock. Even at a 40 MHz chip
   clock, the audio stream that the
   round's session could feed at a third of its rate runs unbroken at the
   full rate, 8 channels of 32 bits at 48,000 frames a second, with that
   session's program unchanged and sigrok's decoder reading every sample
   (`sw/tests/test_heldout_followup.py`, on the reference model). A host
   for the four lines exists: a PIO program for a Raspberry Pi Pico
   (`sw/board/pio_port.py`), run pin to pin against the chip's Verilog
   with the reference model playing the Pico. On the FPGA board it moved
   200 random words on one line and 200 on four with none wrong
   (December 11; [flow/fpga/de10_standard/README.md](flow/fpga/de10_standard/README.md),
   "On the board"). How fast it can go there has not been measured.
   Another item on that list, "no memory a program can look into", is
   answered as well: a program pushes an address and pulls the store's
   word there, four clocks later ([docs/registers.md](docs/registers.md),
   "The store", looking up). The session that showed the chip cannot be an
   8048's program memory is answered by it: with a program of 12
   instructions the chip is that memory, 2,048 bytes of it, on the
   reference model, by that session's own test (an 8049, which is faster,
   only while the host leaves the bus alone). The Verilog agrees with the
   model clock for clock and passes through the pins on the routed
   netlist. In the layout it cost next to nothing: the cells are 633,017
   um² against 632,955 without it.
2. **The FPGA board, the rest.** The build is loaded, and the self-test,
   the logic-analyser demonstration and the script in which the chip
   plays both ends of SPI, DMX512 and DALI pass on it. So does the USB
   device: a Windows laptop found it, and a program on the laptop read
   the board's switches and set its LEDs through it (the first try showed
   a fault in the driver, since fixed). On December 11 the chip talked
   UART and I2C with the Pico's own UART and I2C controller, the store
   ran its four parts, and FIFO data went over four lines, all correct;
   the same session found the SPI example of that script wrong at some
   timings, since corrected (below, "Known gaps and risks"). On December 13
   all of it ran again on the chip with the four changes of December 12,
   the corrected SPI example right both times; a script tried the four
   changes themselves; and Ethernet went onto a real cable: packets to a
   network adapter on a laptop and 299 of 300 host-composed ping replies
   over the earlier linked queues. Next:
   a logic analyser on the wires. [flow/fpga/de10_standard/README.md](flow/fpga/de10_standard/README.md)
   has the steps. Whatever this finds comes before everything else.
3. **The current design meets 48 MHz.** Each clock period lasts
   20.833333 ns. The [design changes](docs/codex-experiment.md) let the
   chip share logic for writing the queues and reading the X and Y
   registers. It now lines up outgoing bits while routing them to the
   pins. The build measures the wires and adds buffers or uses stronger
   gates where needed. This speed supports digital full-speed USB tests.
   Those tests cannot tell us whether the pads meet USB electrical limits.

   **The December 10 attempt failed.** Eight trial builds on December 8
   took at least 21.3 ns. On December 10 we tried fetching each
   instruction one clock early. All three versions matched the model
   clock for clock. The extra registers and reads added 8 to 15% more
   cells and more wiring. The three versions missed the deadline by 4
   to 7 ns, compared with 1.6 ns before the change. We dropped that idea
   and kept the chip at 40 MHz [at the time](docs/verification-log.md).
4. **Freeze** of the hardware in early January, then the final build and
   the write-up.
   **Round three covered 23 eligible protocols on December 14.**
   The first two draws left 24. MDIO had since been tried here.
   A different tool took one task per protocol and could read both
   earlier rounds. Nineteen speak the protocol
   and three speak part of it. One was not done, because the organising
   session named a document that describes another format than the
   decoder reads. None was shown not to fit.
   [docs/held-out-3.md](docs/held-out-3.md), "Results".

## Known gaps and risks

Hardware:

- **The [memory waiver](docs/memory-waiver.md) covers only Magic markers
  inside the foundry block.** A marker that crosses the edge fails the
  build. Tiny Tapeout's precheck passed on the final layout.
- **The 48 MHz build includes the pin comparator.** Since December 12,
  a program can wait for a combination of pads using `PIN_MATCH` and
  input pin 26 ([registers.md](docs/registers.md)). It is one
  register, one comparison and one flip-flop. A second one, `PIN_MATCH_B`,
  reports on input pin 30. The Verilog is compared
  with the model on every clock with random programs aimed at it, its
  tests run on the model and on the Verilog, three faults planted in it
  are noticed, and one whole-chip test uses it through the pins. The
  earlier 40 MHz trial layout had 0.33 ns to spare.
- **The store was added on December 9 and 10.** It
  is compared with its model on every clock, proven in six properties,
  and tested by planting faults. The December 9 study caught 285 of
  299 edits to the store and judged the other 14 harmless. On the FPGA board its memory, its
  streams, looking up and pages ran correct on December 11; the memory
  there is the FPGA's own, so the IHP block itself has only been
  simulated and checked in the layout.
  **None of that had found a fault that was in the chip from the day the
  store went in:** while a machine swapped pages, a host write to a
  configuration register or a program memory could be dropped without a
  sign (15 of 30 through the pins, with one machine swapping without
  pause). A review by a second AI tool found it on December 12. The host
  write now waits a clock or two and goes through.
  [docs/verification.md](docs/verification.md), layer 5, has the fault,
  why every check had missed it, and what checks the cure. The complete
  48 MHz build includes this fix.
  **The held-out round of December 10 was run on the chip as it was
  before the store**: its frozen sources are the ones named on
  [that page](docs/held-out.md).
- **The timing margin changes with placement and tools.** At 48 MHz,
  [three layouts](docs/codex-experiment.md) requested 40%, 47% and 48%
  placement density. The two unused trials gave the smallest margins,
  +0.6223 ns for late arrival (setup at 47%) and +0.0291 ns for early
  arrival (hold at 48%). The build uses 40% because it gave the
  largest hold margin. A hardware change may need a different density.
  Repeat the complete build after each change and for final submission.

  The [earlier 40 MHz chip](docs/eth-rx-notes.md#the-same-question-after-the-flow-changed)
  shows why. The same sources gave 0.36 ns to spare on December 7 and
  2.81 ns on December 8. One trial met 23 ns with 0.29 ns to spare,
  yet asking for 21 ns gave a slower result than asking for 25 ns.
  Back then the router stopped at densities of 42% and above.
- The timing analysis treats the latches as transparent and reports paths
  through them that are in fact still by then. They have not been
  excluded. For the December 13 build that changes no figure: its slowest
  path runs from one flip-flop to another (out of the CRC unit, through
  the pin that says "CRC right", into a state machine) and has no latch
  on it.
- Metastability and pad delay on the SPI pins are not covered by
  simulation or proof; the inputs go through two flip-flops (three for the
  SPI clock).
- **The SPI filter needs a board test with noisy wires.**
  Without a filter, one look at the SPI clock or at chip select that
  differs from the look before counts as a change. On the FPGA board,
  with those two wires lying side by side, that made about one program
  read in three wrong until the wires were moved apart
  ([the board page](flow/fpga/de10_standard/README.md), "On the board").
  The chip now requires two matching samples on both wires
  ([docs/registers.md](docs/registers.md), "SPI framing"; why and at what
  cost: [docs/architecture.md](docs/architecture.md), section 5). What
  says it works: the proof of the port with spikes allowed on every wire,
  30 planted faults that the proofs catch, and a whole-chip test with
  78,840 spikes that fails with the filter switched off
  ([docs/verification.md](docs/verification.md), layers 5 and 6). The earlier
  [filter build](https://github.com/Tor1121/mimic/actions/runs/49012409936)
  passed all 33 tests on its routed netlist. It had 1.76 ns of setup
  margin in the slow corner and 105 ps of hold margin in the fast one.
  The FPGA board gave no wrong values with the filter on December 13,
  but the wires were quiet that day: with it off, four values were wrong
  in 1,800 once and none in 18,000 after. An earlier
  build with a filter of the same kind was on the board on December 11:
  no read wrong with it on the wires that gave one in three without it.
  The price: a transaction that only writes runs at a sixth of the clock
  with the filter on, where the port without it took a quarter; one bit
  (`SYSCFG.HOSTFILT_OFF`) switches the filter off. Its limits, found by a
  review that tried the edges: chip select must stay high for three clocks
  between transactions, and on wires that put spikes on SCK itself each
  level of SCK needs five clocks, a tenth of the clock, because a shorter
  level with a spike in its middle is lost
  ([docs/registers.md](docs/registers.md), "What the filter promises"). Not covered by the
  proof: the clock at which that bit changes (the tests change it dozens
  of times).
- **The example SPI target was late at some timings; corrected, and right
  on the board since (December 13, twice).** When a controller started a byte while the
  target's watchdog was looking at chip select, the target put out the
  second bit of that byte too late, and a controller at a sixteenth of
  the chip's clock read the first bit again. Found on the board on
  December 11 and reproduced on the model, where it happened at 7 of the
  24 moments a byte can start at; the test had tried one moment. The
  program stated a twelfth of the chip's clock and in truth needed a
  twentieth. The program of December 12 goes back to its wait in two or
  three instructions where the old one took six, is 19 instructions
  where the old one was 22. The [later timing proof](flow/reports/spi-target-deadline.md)
  requires 12 clocks between rises inside a byte and 14 across a byte
  boundary with arbitrary pauses. Allow 16 with this chip as controller.

### What the chip does not do

The [review of program limits](docs/program-limits.md) separates the limits
of the loaded programs from those of the hardware.

- `OUT_STICKY` and `INLINE_OUT_EN`, two rarely used PIO settings, work only
  after the host sets bit 0 of [PIO_COMPAT](docs/registers.md#pio_compat).
- Two hardware CRCs at a time, one per [CRC unit](docs/registers.md#two-crc-units).
  After reset every machine uses the first. The ping driver uses one, for the
  receiver, and the host computes the frame check sequence (FCS) of its reply.
- **I2C depends on the loaded program.** At 48 MHz the
  [I2C48 controller](sw/mimic/drivers/i2c.py) clocks data and ACK at
  400 kbit/s (65 clocks low, 55 high) or 100 kbit/s (228 low, 252 high).
  After a modelled 1 µs rise there are 12 spare high clocks at 100 kbit/s.
  At 40 MHz `I2C40` gives both rates, with no spare low time at 400 kbit/s.
  Both lines float during setup. The driver reports a final write NACK
  and still ends a read with a NACK. The [wire tests](sw/tests/test_lift_limits.py)
  cover one controller with pull-ups and a modelled target. Host stalls
  can lengthen a transfer. The unchanged Pico program still drives high
  briefly at setup and its shortest low lasts only 15 of 32 ticks.
  Its standard-mode driver uses 96.2 kbit/s at 40 MHz.
- The shipped USB device takes all four machines. The standard 11-bit
  CAN node takes three. [Concurrent tests and smaller trials](docs/running-together.md)
  show what can share the chip and which features the trials left out.
- **Ethernet reception needs a 40 or 48 MHz board clock.** 40 MHz is the
  setting after reset, and [MRX_CLOCK](docs/registers.md#line-coder) selects
  48. A [trial version](flow/fpga/de10_standard/README.md#december-21-2026) of the
  receiver answered 300 of 300 pings on the board at 48 MHz. This chip's own has
  done it in simulation only. The [ping driver](sw/board/eth_ping.py)
  can receive one frame into the store (1,518 bytes including FCS) while
  replying (100 bytes before FCS). New frames pass by until the host reads
  and rearms. [Model and Verilog results](flow/reports/ping-second-reply-2026-12-17.md)
  cover this overlap. For short bursts, [BurstEthernet](docs/program-limits.md#ten-more-limits-in-priority-order)
  kept 15 minimum frames without host service at the minimum gap. It
  cannot hold a full-size frame. The FPGA answered 299 of 300 pings
  through the store on December 21. The trial of December 13 used linked FIFOs
  (100 bytes in and 104 out before FCS). Send-only mode allows 144 bytes
  before FCS.
- **USB.** The [low-speed device](docs/usb-notes.md#december-8-why-a-keyboard-does-not-fit)
  uses one endpoint to read switches and set lights. It worked through
  a hub on one laptop on two days. The full-speed device needs a 48 MHz
  board clock. Its [keyboard](sw/tests/test_usb_keyboard.py) worked
  on the FPGA with the same laptop [on December 21](flow/fpga/de10_standard/README.md#december-21-2026).
  Its electrical signal has not been measured. The driver keeps up to 16 sampled switch changes behind a
  pending report. Pulses between samples can still disappear.
  **The stock program can miss a USB request completely** if the chip
  sees one wire change one clock before the other. Repeating the same
  request at that split can fail again. The [optional registered input](verif/usb_registered/README.md)
  needs a spare grounded pad. It passed the fixed-mask enumeration tests.
  With random edge delays, four of 96 full-speed runs per simulated
  core needed one host SETUP retry. All four then completed.
  Some IN tokens still went unanswered at addresses 125 and 126. The
  option is off by default and has no bench result.
- **CAN.** Classical CAN handles 11-bit and 29-bit identifiers. With
  `full_dlc=True` the four-machine 11-bit node supports all remote
  DLCs and caps data at eight bytes. The mixed-ID node still expects
  remote DLC zero. Error handling is [partial](docs/protocols.md#what-is-missing).
  The error node can retry a missing ACK while error-active if the host
  polls it and specifies a retry count. No CAN FD.
- **DALI.** The lamp retains three ordinary queries and five commands.
  The [host can commission an unaddressed lamp](sw/mimic/drivers/dali.py)
  by search. The address is volatile.
- **1-Wire.** READ ROM with `fast_recovery=True` allows a 1 µs recovery
  on two machines. With three, the [discovery program](sw/examples/onewire_discovery.pio)
  supports SEARCH ROM and conditional search using a host-set alarm.
  The discovery program supports neither overdrive nor device-specific
  commands. Separate [1-Wire targets](docs/protocols.md#device-trials-on-december-18)
  handle scratchpad and register commands.

What has not been checked:

- A manufactured chip. The FPGA runs so far used earlier versions of the
  design, listed above. The modelled lines are digital:
  no slow edges, no reflections. Ethernet has met one network adapter
  over one two-metre cable; nothing on the board has been looked at with
  a logic analyser or an oscilloscope.
- "Runs PIO programs unchanged" rests on the official assembler, an
  emulator, official programs behaving correctly, six questions to a
  real RP2040 and 300 random programs run on one. The one question that
  differed was a case the emulator had wrong as well; the random programs
  do not drive pins or use IRQ flags, so those rest on the other three.
- The whole-chip tests on the Verilog run with flip-flop storage; the latch
  build is covered by the lockstep comparison with the cell's model and by
  the gate-level tests.
- **Reading the code can miss a fault.** In the December 8 study, one
  of the 61 changes first judged harmless altered the watchdog timeout
  for a setting outside its range. A later proof caught it. Proofs now cover all
  [72 current verdicts](verif/mutation/unnoticed/results.md). None depends
  on inspection alone.

## For whoever continues the work

- **Checks before any change to `src/` is proposed:** `make lint`,
  `make lockstep SEEDS=20 CYCLES=5000`, the same with `STORAGE=latch`,
  `make chip`, `make gl`, `make formal`, and `cd sw && python3 -m pytest -q
  tests`.
- **Trial builds, several at once:** `gh workflow run explore.yaml -f
  cases='[...]'` (the header of `.github/workflows/explore.yaml` has an
  example). Each case is the real flow with keys laid over
  `src/config.json`. To read the figures of a finished `gds` run:
  `gh workflow run explore.yaml --ref exp/report -f run_id=<run> -f
  cases='[{"name":"none"}]'`.
- **A complete build** takes about three and a half hours, and every push
  starts one: cancel those not needed. After a change that touches only
  tests, `gl_retest.yaml` repeats the whole-chip tests on the netlist of
  an earlier build.
- **Locally, in six minutes:** `flow/local/run.sh <name> <density>` places
  and globally routes the Yosys netlist with OpenROAD, and
  `flow/local/map.py` draws where the overflow is. Good for "where and
  why"; its numbers are not the flow's.

## Reading order for someone new to the code

1. [docs/tutorial.md](docs/tutorial.md): one protocol from timing diagram
   to netlist. Run `sw/examples/dmx_demo.py`, open the waveform, then
   change the program and watch the tests react.
2. [docs/architecture.md](docs/architecture.md): the whole design and the
   reasons. Section 6 is the story of making it fit.
3. The RP2040 datasheet, chapter 3 (PIO). Mimic's core is that chapter.
4. `sw/mimic/model.py`, `_execute()`: the function that defines what every
   instruction does.
5. `src/mimic_sm.v`: the same function as hardware, written in the same
   order on purpose.
6. `src/mimic_cfg.v` and the write sequencer, `src/mimic_seq.v`: why a
   latch is safe here.
7. `verif/lockstep/test_lockstep.py`: how model and circuit are held
   together.
8. [docs/verification.md](docs/verification.md): each layer of checking,
   and the table of differences from the emulator, where each row is a
   small story about reading a datasheet carefully.
