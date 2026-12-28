# Verilog review before freeze

**Repaired since.** Both timing faults below are gone from the Verilog, the
model and the written reference. The [watchdog proof](../formal/wdt_props.v)
now covers MEASURED, and a new [divider proof](../formal/divider_props.v) says
that two ticks are never closer than the period set at the first. Both proofs
fail on the Verilog reviewed here. The first fault was wider than described:
it needs no delay on the IRQ instruction, only a divider above 1 and a flag
that falls between two ticks.

The seven entries under "Manual errors" are corrected in the manual. The open
questions are settled as rules for the user, without a change to the chip:
let one clock pass between two owners of a CRC unit, set a timeout before the
wait, and set the coder and `PIO_COMPAT` while the machine is stopped. The two
stale comments in the Verilog stay for now, because any change of those files
asks for a new layout. The text below is the review as written.

**Two timing failures showed up at the pins with MEASURED enabled.**
The watchdog can jump early with fixed settings. Changing a running
divider to its largest legal value can produce two ticks one clock apart.
Both also occur in Python. Comparing only the circuit with the model
would miss them. I found no confirmed RTL versus model disagreement in
the cases compared here.

Reviewed `ba3bdd9650e10821c013de82cd43e3fca9565198` with four machines.
Numbers after file names are lines in that revision. A clock is one rising
edge of the chip clock. A tick is a clock when the divider lets the program
run. A forced instruction can run even on a stopped machine.

## Faults shown by a test

### 1. A previous IRQ wait can spend the next wait's timeout

[Register rules](../../docs/registers.md#smx_extctrl) (lines 193–202)
count consecutive stalled ticks. In [watchdog()](pins.cpp), machine 0
ticks every four clocks. Its exact limit is 1, so a wait can stall once
and should jump only on a second stall. The program is `irq wait 0 [1]`,
`wait 1 gpio 0`, then write 1 to the pads on success. The watchdog vector
writes 2 instead. Read GPIO3:2 as a two-bit number. Machine 1 clears
IRQ0. No settings change during the run.

| Clock after enable | What happens with the clear on clock 6 |
|---|---|
| 1 | Raise IRQ0 and retire the instruction with one delay tick left. |
| 5 | Poll the still-high flag. The watchdog has counted one stalled tick. |
| 6–7 | Machine 1 clears the flag. Machine 0 notices between ticks and leaves the wait. |
| 9 | Spend the delay tick. The model still shows count 1. |
| 13 | GPIO0 is low. The **first** stall of the GPIO wait jumps to recovery. |
| 14, 17 | GPIO0 goes high in time for the retry, but the pad becomes 2 and FDEBUG.WDT0 is set. |

Moving just the clear to clock 4 or 8 gives 1 and no watchdog flag.
At 8 the next **active** poll sees the clear on clock 9. It resets the
count. At 6 the between-tick path clears only `phase`
([mimic_sm.v](../../src/mimic_sm.v) 840–865, 885–888).
The intervening delay leaves the count alone. See also
[model.py](../../sw/mimic/model.py) 741–769. The existing watchdog proof
uses the default `SUPPORT_COMPAT=0`, so this path is outside that proof.

### 2. A delayed carry turns a long period into one clock

[SM_CLKDIV](../../docs/registers.md#per-state-machine) (103) assigns
65,536 clocks to INT=0, FRAC=0. MEASURED delays the extra clock of a
fractional period (343). In `live()`, alternate SET 1 and SET 0 in a
two-word loop. Start at 3½ clocks per tick, restart the divider with
enable, then write **zero** to CLKDIV on clock 332. No nonzero fraction
is written with INT=0.

* The setting lands on 333. That tick uses the old setting. The next
  tick on 336 uses the new setting with an extra clock still owed.
* The pad changes on **333, 336 and 337**. A period of 65,536 clocks
  (or 65,537 including the carry) cannot end on 337.
* Move the write one clock earlier so it lands on 332. Only the change
  on 333 appears through clock 340.
* `div_m1` is 65,535. Adding the saved 1 gives 65,536, which becomes
  zero in the 16-bit countdown. Zero means tick immediately
  (mimic_sm.v 221, 780–781, 820–838, model.py 606–625).
  `divider()` checks a full 65,536-clock period after a divider restart.

The manual does not specify whether to discard a pending carry on a
live change. Either interpretation of that *extra* clock leaves a long
period. The one-clock pulse is the failure. This case requires a live
change, unlike the first one.

## Manual errors and missing qualifications

| Where | What the pins show and why the circuit makes sense |
|---|---|
| [Architecture](../../docs/architecture.md) 574–576, 612–615 and [registers](../../docs/registers.md) 168–170 | `cuts()` queues 5, 6. A command alone leaves both. Clock **one data bit** and abort, and the next read returns 6. The whole word is consumed at its first bit, even if the host never takes the rest. The hold for that copy ends then or on deselection, not at the next word's first bit. The next copy gets its own hold. See mimic_spi.v 167–216. |
| Registers 510–516 | `pages()` leaves SM0 disabled with autopull enabled, OSR empty and one TX word. PAGE_LOAD leaves TX empty and OSR = `81234567` hex. Loading the memory preserves the data, but the final forced `jmp 0` is an active instruction and can refill. See mimic_store.v 169, mimic_sm.v 222, 701–714. |
| Registers 374–376 and architecture 1548–1552 | `coder()` puts a word in TX after the last data bit reached threshold 1. Sending the stuff bit consumes no data bit, yet background autopull takes the queued word and resets the count. The exception already described for CRC_SEND at registers 276 applies here too. |
| [ISA](../../docs/isa.md) under Differences, HOST-DELAY | In `forced_delay()` a forced NOP [5] while stopped leaves delay 5 at reset settings, 0 with bit 2 alone and **0 with bit 6 alone**. MEASURED preserves the interrupted delay, here zero. The detailed compatibility description explains this. |
| Architecture 405–407, mimic_seq.v 14–18, mimic_core.v 74–76 | The sixteen-clock minimum is too broad. A one-byte FIFO word in four-lane unfiltered write mode takes two SCK periods of four clocks, or eight clocks. The pin-traffic grid exercises this. Only sequenced writes need the spacing guarantee. Even IMEM_DATA needs 64 clocks at that rate. |
| Architecture 515–520, 538–542 | Only pads 0–7 have direction inversion. Loopback sees the inverted GPIO outputs **before** the top-level host multiplexers. `pads()` sees GPIO10 low in PINS while the interrupt drives its package output high. See mimic_core.v 113–118 and top 89–95. |
| Registers 275, 292–295 | The CRC start value describes the calculation. The host reads the saved result. `crc()` still reads `20000000` hex after disable. This agrees with the register table and architecture 1457–1458. |

Two stale source comments could also mislead a reader. IMEM_DATA is
write-only and only an accepted host write advances IMEM_PTR (core
6–9 versus 533–534). The link comment at 163–165 describes a ring.
Line 209 excludes machine 0 as a destination, as the manual says.

## Open questions

These behaviours are reproducible. The intended rule at the boundary is
unclear or the manual advises against the sequence.

* **Should a new CRC owner start fresh on the release edge?** In `crc()`
  both machines first claim unit 0. SM0 wins, takes seed 1 to 2 and
  releases while SM1 claims B. SM1's next zero bit gives **4**.
  With a separate disable it gives **18** from B's seed 9 (decimal).
  The ascending loop allows a later machine to claim a released unit
  but EN never spends a clock low, so `was_en` carries the old result
  through (mimic_crc.v 111–125, 148–166, model.py 292–324).
* **How fresh must a simultaneous STORE_DATA read be?** In `streams()`
  a push on frame clock 62 commits at address 7 on 64. SPI copies on 65,
  just as the new fetch starts, and returns the old `dead` hex. Moving
  the push to 61 gives 7. A later read of address 7 gives 7 in both
  cases. The read-ahead path takes a clock (store 121, 138, 285, 360).
  Registers 610–640 describe refetching without defining this snapshot.
* **When should a shortened power-of-two timeout fire?** In `live()`,
  after 329 stalled ticks, changing LOG2 from 23 to 5 fires on wait
  353. Bit 5 first goes high again at 352. Exact mode instead compares
  the entire count and fires on the next stall after lowering the limit
  (`collisions()`, SM 773–777). Fixed limits are a separate case.
* **Should a pending Manchester half survive a mode change?** `coder()`
  turns MANCH off between ticks. The pair still changes from 1 to 2
  on the next tick. `flip_due` uses the saved flag, enable and tick
  (SM 356, 401, 900–905). The manual describes the second half with
  the mode left on.
* **What can a live compatibility change interrupt?** `live()` clears
  MEASURED during IRQ WAIT. The next SET runs with IRQ0 still high.
  Registers 332–335 prescribe stopping and restarting. Only the stopped
  configuration sequence is treated as a contract here.
* **Should an empty SPI copy delay a later arrival?** `live()` pauses
  SCK after the command, then pushes 7. The linked machine stays blocked
  until the first data edge and then gets 7. The host records underflow.
  The [traffic notes](../pin_traffic/README.md) say a miss reserves
  nothing. It consumes nothing, but `rd_hold` gates the queue even when
  `rd_got` is false (core 193–215, 412). No word was duplicated or lost.

## Line-by-line coverage

Every range was read. **Tested** means a named example exercised the
listed behaviour. It does not mean every branch toggled. **Proved**
means the stated property passed a local formal run under that harness's
assumptions. It says nothing about other properties of those lines.
Test names below refer to [pins.cpp](pins.cpp) unless qualified.
The proof files are in [formal](../formal/). SM means state machine.

| File in src | Lines | Mark | Check and evidence |
|---|---:|---|---|
| mimic_sm.v | 1–99 | read | Ports, widths, feature parameters and core connections. |
| mimic_sm.v | 100–146 | tested | Reset and field decode against model 58–135. `instructions`, `divider`, `longest`. |
| mimic_sm.v | 147–219 | tested | 5-bit rotations, full-width mask, 7-bit sums saturating at 32. `pads`, `instructions` and random lockstep. |
| mimic_sm.v | 220–280 | tested | Tick versus force, polling, reserved MOV and source defaults. `watchdog`, `instructions`, lockstep reserved encodings. |
| mimic_sm.v | 281–360 | tested | Coded IN stall, stuff, SEND, shifts and flip. `coder`, `crc`, `instructions`. |
| mimic_sm.v | 361–408 | tested | Modulo pin and flag selection, shared decrement, delayed inputs. `instructions`, `watchdog`, random lockstep. |
| mimic_sm.v | 409–479 | tested | Combinational defaults, JMP, WAIT, IN retry. `collisions`, `coder`, random lockstep. |
| mimic_sm.v | 480–591 | tested | OUT stall and destinations, PEEK, MOV, IRQ, SET. `instructions`, `cuts`, `collisions`, lockstep PEEK. |
| mimic_sm.v | 592–631 | tested | Replay, align, side-set priority, optional side bits. `pads`, `instructions`, latch collisions. |
| mimic_sm.v | 632–661 | tested | Restricted SET and side-set paths. `pages`, `crc`, latch collisions. |
| mimic_sm.v | 662–700 | tested | Qualification, release and sticky write. `instructions`, output lockstep. |
| mimic_sm.v | 701–717 | tested | Background refill independent of the foreground operation. `pages`, `coder`. |
| mimic_sm.v | 718–766 | proved | `fifo.sby scratch` checks exclusive X/Y loads and gated vs ordinary storage under stable inputs with default SM parameters. |
| mimic_sm.v | 767–778 | proved | `wdt.sby prove` checks counter, vector and fixed-limit bound in default compatibility mode. Also exercised the last tick in `longest`. |
| mimic_sm.v | 779–839 | tested | Clock priority, index, blocked child and reset. `divider`, `live`, latch collisions. |
| mimic_sm.v | 840–920 | tested | Stall and release, coder cleanup, force and restart order. `watchdog`, `collisions`, `forced_delay`, `coder`. |
| mimic_sm.v | 921–935 | tested | Read mux and count packing. `instructions`. |
| mimic_core.v | 1–109 | read | Bus ownership, distinct read address, sequencer and generate sizes. |
| mimic_core.v | 110–162 | tested | Pad path, pair 15 zero extension, match latency and virtual inputs. `pads`, `coder`, `instructions`. |
| mimic_core.v | 163–215 | proved | `one_taker.py` checks single RX taker and reservation gating for arbitrary core state. `collisions` checks link priority and join. |
| mimic_core.v | 216–258 | tested | Config masks, instruction multicast, five-bit pointer wrap. `pages`, `instructions`. |
| mimic_core.v | 259–315 | tested | FIFO and SM wiring, only SM0 receives Manchester. `coder`, `collisions`, latch tests. |
| mimic_core.v | 316–339 | tested | Per-machine read offsets, zero default, empty head. `instructions`, `collisions`. |
| mimic_core.v | 340–383 | tested | Mask merges, status, raw and enabled interrupts. `pads`, `cuts`, `collisions`. |
| mimic_core.v | 384–445 | tested | Target list, sequencer retry and global settings. `pages`, `pads`, `crc`. |
| mimic_core.v | 446–497 | tested | Clock write gate, route exclusion and shared CRC inputs. `coder`, `crc`. |
| mimic_core.v | 498–537 | tested | Reset, sticky set over clear, restart, accepted IMEM writes. `collisions`, `pages`. |
| mimic_core.v | 538–605 | tested | Global read packing and write-only zeros. `pads`, `crc`, `streams`, `instructions`. |
| mimic_core.v | 606–640 | tested | Direct compatibility strobe, mode discard and stage. `live`, `instructions`. |
| mimic_store.v | 1–135 | read | Host hold premise, widths, delayed memory outputs. Compared with [store.py](../../sw/mimic/store.py) 105–288 as the core model delegates this block. |
| mimic_store.v | 136–180 | proved | `store.sby prove` checks exclusive memory use, bus priority, held target, queue safety and TX packing. Assumes busy sequencer after a page word. |
| mimic_store.v | 181–203 | tested | Host data independent of engine address. `pages`, `streams`, traffic sweep. |
| mimic_store.v | 204–210 | read | Macro port, duplicated input and half masks. No macro simulation. |
| mimic_store.v | 211–221 | tested | Behavioural array only. Bank switch, wrap and overwrite in `streams`. |
| mimic_store.v | 222–277 | tested | Defaults, simultaneous page requests, rotating grants and jump release. `pages`. |
| mimic_store.v | 278–328 | tested | End equality, cancellation, refetch, writes by address. `streams`, `more_streams`. |
| mimic_store.v | 329–392 | tested | Bank locks, old read selector, retry, low half retained. `pages`, `streams`, latch collisions. |
| mimic_store.v | 393–490 | proved | Assertions in `store.sby prove` including hold, pointer bounds and replay. Cover statements only read. |
| mimic_fifo.v | 1–51 | read | Shared bank partition and depth assumptions, model 30–56. |
| mimic_fifo.v | 52–102 | proved | `fifo.sby prove` checks pointer/count consistency, storage separation and tracked word order with reset and join assumptions. |
| mimic_fifo.v | 103–139 | proved | `fifo.sby gates` compares each gated word with an enabled flop on half cycles. |
| mimic_fifo.v | 140–161 | tested | Old full/empty decisions and flush priority in `collisions`, including depth 0 and 8. |
| mimic_fifo.v | 162–262 | proved | FIFO assumptions and assertions used above. Covers only read. |
| mimic_spi.v | 1–83 | read | Timing assumptions, four-lane mapping, port widths. |
| mimic_spi.v | 84–144 | tested | Filter selection, widths and byte order. Traffic grid and `cuts`. |
| mimic_spi.v | 145–225 | tested | Snapshot versus read effect, status, partial word and new CS. `live`, `streams`, `cuts`, traffic grid. |
| mimic_spi.v | 226–233 | proved | `spi.sby` read/write and write-only tasks with filter on/off. Includes hold/copy assertions under the protocol assumptions. |
| mimic_crc.v | 1–77 | read | Left-aligned polynomial and ownership rules against model 241–324. |
| mimic_crc.v | 78–102 | proved | `crc.sby prove` checks bank writes and masks with flop storage. |
| mimic_crc.v | 103–126 | tested | Claim order, same-clock handoff and ignored route. `crc`. |
| mimic_crc.v | 127–193 | proved | `crc.sby prove` checks stored recurrence, initial fill, OK and SEND against a second calculation. No fresh-seed assertion on handoff. |
| mimic_mrx.v | 1–37 | read | Parameter and state widths against model 168–238. |
| mimic_mrx.v | 38–112 | proved | `mrx`, `mrx48`, `mrx_track` check decoder transitions at fixed rates, including midpoint windows and tracking phase bound. |
| mimic_mrx.v | 113–150 | tested | Two samples per clock, frame start and four data bits at each setting. `coder`. |
| mimic_mrx.v | 151–180 | tested | Clock edges, valid, consumption and off state. `coder` and receiver lockstep. |
| mimic_seq.v | 1–46 | read | Address hold premise and interface. |
| mimic_seq.v | 47–70 | tested | Page word versus host replay and pointer copy. `pages` and latch collisions. |
| mimic_seq.v | 71–120 | proved | `seq.sby prove` checks setup, go, accepted address/data and stability around enable. Covers only read. |
| mimic_cfg.v | 1–49 | read | Storage variants, mask and reset inversion. |
| mimic_cfg.v | 50–57 | tested | Library latch in latch collisions. |
| mimic_cfg.v | 58–87 | proved | `cfg.sby prove` compares simulated latch and flop to expected writes for representative reset/mask bits. |
| tt_um_tor1121_mimic.v | 1–43 | read | Package mapping, four machines, build options. |
| tt_um_tor1121_mimic.v | 44–88 | tested | Reset before cases, SPI to core strobes and GPIO paths. `cuts`, `live`. |
| tt_um_tor1121_mimic.v | 89–100 | tested | Pin priority, levels and enables. `pads` and traffic grid. |
| mimic_regs.vh | 1–174 | read | Address, offset, reset, bit and mask constants against register tables. |
| config.json | 1–245 | read | Build defines and macro choice. |
| librelane_plugin_mimic_repair.py | 1–115 | read | Probe and repair flow only. |
| mimic_repair.tcl | 1–227 | read | Buffer selection, load and gate handling only. |
| pdn_cfg.tcl | 1–204 | read | Stripe and macro boundary only. |

## Register inventory

Tables cover every piece of circuit state. A row applies separately to
each instance, array element or bit named. **Reset wins** over every
writer unless the row says there is no reset. After reset, alternatives
are listed **highest priority first**. Otherwise the register holds.
Readers and writers on one clock see the old state. A writer that
calculates its result from the previous value also reads it. Hexadecimal
addresses and masks omit the prefix. A dash in the reset column means
no reset, never an assumed zero.

### Package and SPI

| State | Reset | Writers and winner | Readers |
|---|---|---|---|
| `rst_meta`, `rst_ni` | 0, 0 | External reset asserts both asynchronously. Each rising edge loads 1, previous meta respectively. | Second stage, then SPI and core reset. |
| `sck_s`, `csn_s`, `mosi_s`, `dq_s` | 000, 111, 00, 0 binary | Shift package samples each clock, three stages for controls and two for data. | Filter and early low detection, command and byte assembly. |
| `sck_f`, `csn_f` | 0, 1 | New clean sample if filter off or two agree, else retain. | Edge detectors, selection and speculative output. |
| `bitcnt` | 0 | Deselect clears, else SCK rise adds 1 modulo 8 or toggles 0/4 for four lanes. | Byte end, first read edge and output shift. |
| `shift_in` | 0 | Selected rise shifts in one bit or four. Deselect leaves stale bits, overwritten before a full byte is used. | `rx_byte`. |
| `is_cmd`, `rw` | 1, 0 | Deselect restores command, else completed command clears `is_cmd` and takes bit 7. | Direction, width, strobes, output and quad enable. |
| `addr` | 0 | Completed selected command takes low seven bits. Survives CS high. | Bus address, FIFO and width decode, got index, waiting write. |
| `bytecnt` | 0 | Deselect, command end or word end clears, other data byte ends increment modulo 4. | Read byte, last byte, first read edge, write slices. |
| `bus_wdata` | 0 | Completed write bytes only. Byte 0 fills four copies, 1 replaces bytes 1 and 3, 2 and 3 replace themselves. Cases cover all four indices. | Host write and sequencer replay. Partial bytes cannot strobe a write. |
| `bus_we`, `bus_re` | 0 | Pulse on selected final write byte or first data rise of a read word respectively, otherwise clear. Directions exclude one another. | Store and core strobes. |
| `load_read` | 0 | Set on read command end or read word end, otherwise clear. | Next clock's snapshot. |
| `rword`, `rd_got` | 0 | Previous `load_read` copies bus data and the indexed RX nonempty bit together, even if deselect follows. | Byte selection and core miss check. Got only matters for RXF. |
| `rd_hold` | 0 | Deselect or first read rise clears. Command end sets for reads only, read word end renews. Even the shortest word needs two distinct rises. | Core gates link and store. |
| `tx_shift` | 0 | Deselect loads status, selected fall takes next shifted value or read byte. | Early and normal data outputs. |
| `rd_q` | 0 | Deselected status high nibble, else first low sample previews next nibble, else current high nibble. | MISO and three extra output wires. |

### Sequencer, global registers and machine configuration

A sequenced write below means `mimic_seq.accept` with the matching
address, followed by `sw_setup` for flop storage or `sw_go` for latch
storage. Both present the value for use on the same following edge.
Each writable bit has just this writer. In `mimic_cfg`, `r` resets to
RESET and loads D at setup. The latch cell or simulated `m` resets
internally to zero, loads D XOR RESET on go, and inverts those bits
again on output. Bits excluded by MASK are constants. All these bits
feed their respective Q consumers below. Addresses marked WO have
no host readback.

| State | Reset | Writers and winner | Readers |
|---|---|---|---|
| `sw_setup`, `sw_go` | 0 | Every clock take accept and previous setup respectively. A busy setup or go refuses the next request. | Accept gate, config, flush, store retry and page issue. |
| `sw_addr`, `sw_data` | 0 | Accepted request only. Host or retry beats page word on shared bus. | All sequenced decoders and D inputs, join compare, output modes and page enable. |
| `iw_addr`, `iw_mask` | 0 | Accepted IMEM_DATA only. Page uses its private word and one-hot machine, host uses pointer and mask. | Per-word enables. |
| 00 `sm_enable` | 0 | CTRL low four bits. Page hold masks issue without changing this register. | CTRL read, SM enable. Store input unused. |
| 04 `irq` | 0 | Per bit, machine IRQ set or 05 FORCE beats IRQ clear, successful WAIT 1 IRQ and host write-one clear. | Host, WAIT, phase polls, STATIRQ, virtual inputs, INTR low four IRQ flags. |
| 02 `dbg_rxstall`, `dbg_txstall` | 0 | Machine full PUSH/blocked auto-IN or empty PULL/blocked auto-OUT respectively beats write-one clear. Includes failed nonblocking transfers. | FDEBUG. |
| 02 `dbg_rxunder`, `dbg_txover` | 0 | Empty/missed RX read or full TX write beats clear. A single host strobe cannot also target 02. The store checks availability first. | FDEBUG. |
| 02 `dbg_wdt` | 0 | Watchdog fire beats write-one clear, including restart on same edge. | FDEBUG and INTR high nibble. |
| 06 `sync_bypass` | 0 | Sequenced low 16. | Input selector and readback. |
| `sync0`, `sync1`, `input_stage` | 0 | Always sample raw inputs, old sync0, and old bypass-selected sample respectively, including while bypassed or unused. | sync1, sampled pads and receiver, optional delayed physical pins. |
| 07 `pad_out`, 08 `pad_oe` | 0 | Per bit highest writing machine wins, side-set beats main write within it. Values and directions merge separately. | Debug reads before inversion, drivers and loopback. Driven enables also feed coder and edge sync. |
| 0B `inte`, 0C `syscfg` | 0 | Sequenced masks FFFF and 1F. | Readback, interrupt reduction, loopback, interrupt mux, host lanes and filter. |
| 0F `imem_ptr`, `imem_mask` | 0, F | Direct 0F sets both. Only accepted non-page 10 increments pointer modulo 32. Bus addresses exclude overlap. | Host, sequencer snapshots. |
| 10 `mem` per SM, 32 × 16 WO | 0 | Sequenced word, selected machines only. Separate accepted writes take effect in time order, even for same slot. | PC fetch, SM_INSTR via fetch. |
| 11 `out_inv`, 12 `oe_inv`, 13 `in_inv` | 0 | Sequenced low 16, 8, 16 respectively. | Host, output, direction and raw input XORs. |
| 1A `cod_ctrl` | 0 | Sequenced low 12. | Host, coder in each SM, physical pair, receiver input and on gate. |
| 60 `pin_match`, 67 `pin_match_b` | 0 | Sequenced 32-bit writes. | Host and respective comparator. |
| `match_q`, `match_b_q` | 0 | Every clock compare physical inputs under old nonempty mask, empty mask writes false. | Virtual 26 and 30. |
| 63 `crc_route` | 0 | Direct host low four only if both lanes off and no machine writes EN, even a write of zero. | Mask to each lane, bit choice, ROUTE and AUX visibility. |
| 69 `mrx_clock` | 0 | Direct write only with receiver off. Full word 2 selects tracking, else use bit 0. | Host and both sample steps. |
| 6A `pio_compat` | 0 | Direct host masked DF, never a replay. | Host, virtual and staged inputs, mode capture and four execution options. |
| +0 `r_clkdiv` | 00010000 | Sequenced FFFFFF00. Changing it leaves a running counter intact. | Host, divider reload and edge sync. |
| +1 `r_exec_base` | 0001F000 | Sequenced 7F01FF9F. | Host and SM wrap, status, jump, side-set. |
| +1 `mode` per SM | 0 | OUTPUTS off or being cleared wins over sequenced EXECCTRL bits 23–17 while enabled. | Host and SM sticky, qualifier and bit index. Bit 31 is computed. |
| +2 `r_shiftctrl` | 000C0000 | Sequenced FFFF0000. A changed join flushes queues on that edge. | Host, FIFO partition and flush compare, SM thresholds, shift directions and automatic transfers. |
| +5 `r_pinctrl` | 14000000 | Sequenced full word. | Host, all pin bases and counts, CRC/page controls, coder and edge sync. |
| +8 `r_extctrl` | 0 | Sequenced DFFFFF00. Bit 29 goes separately to the store. | Host, SPI width/top, link, status, coder, edge sync, CRC, PEEK, watchdog and RX source half. |
| +E `r_wdt_limit` WO | 0 | Sequenced low 24. | Exact watchdog comparison. |

There is no stored copy of CTRL restart bits, IRQ_FORCE, FSTAT, FLEVEL,
DBG_CFGINFO, INTR, PINS, ID, SM_ADDR, SM_INSTR read data or SM_DBG_*.
The status paths derive them from the registers here and below. ID is
4D494D43, CFGINFO is 01200404. Unimplemented reads default to zero.

### One machine and its queues

`CTRL.SM_RESTART` is selective. The current instruction can still
write pins, move FIFO data, update X or Y and change PC. A page hold
removes normal enable. A host or page force still runs. The two CTRL
pulses are independent. Where restart and a force are listed together
the RTL orders them, although one bus cannot issue both in one cycle.

| State | Reset | Writers and winner | Readers |
|---|---|---|---|
| `pc` | 0 | Watchdog vector on stalled wait, else successful taken JMP or MOV/OUT PC, else successful ordinary fetch wraps to bottom at top or adds 1 modulo 32. Injected non-jump leaves PC. | Fetch, wrap compare, +3. |
| `x`, `y` | 0 | One load per register from SET, MOV, successful OUT, or its own counting JMP unless stuffing holds it. Opcodes exclude overlap. Subtract wraps at zero even on fall-through. | JMP tests, IN, MOV, +9/+A. X also supplies failed nonblocking PULL. |
| `isr`, `isr_cnt` | 0 | Restart clears both. Completed automatic push clears after forwarding shifted word. Taken PUSH clears including full nonblocking drop. MOV ISR sets count 0, OUT ISR sets count n, ordinary successful IN shifts and saturates. Full blocking retry, dropped and absent bits keep state. | IN, MOV, PUSH, push threshold and +B/+D. |
| `osr` | 0 | Explicit MOV OSR, successful PULL or PEEK, or nonblocking empty fallback suppress refill. Otherwise eligible background TX head beats the post-OUT shift. CRC SEND and stuff skip the shift. Restart preserves resulting data. | OUT, IN, MOV, coder, inline gate, +C. |
| `osr_cnt` | 32 | Restart sets 32 even if data changed. Explicit load or refill sets 0, ordinary OUT adds n up to 32. | PULL barrier/ifempty, JMP !OSRE, autopull and +D. |
| `delay` | 0 | Non-measured force load or restart clears. Successful instruction loads delay except measured forces preserve it. Default EXEC parent and IGNORE_DELAY force load zero. Delay tick decrements. Poll and watchdog hold. | Issue and +D. |
| `exec_instr` | 0 | Host +4 or page jump replaces MOV/OUT EXEC child. Otherwise old bits can remain after invalidation. | Instruction select and +4 when valid outside MEASURED. |
| `exec_valid`, `forced` | 0 | Incoming host/page force sets both, then in priority restart or watchdog clears both, then success sets valid for child only. Only a measured forced parent passes forced permission. Failed attempt holds. | Issue, PC advance, delay, instruction read, +D, forced contributes to EXEC_STALLED. |
| `phase` | 0 | Default force load, restart or watchdog clears. Measured inactive clock with flag low clears. Poll copies flag. IRQ WAIT raises or retains phase, other evaluations clear except measured force preserves pending phase. | IRQ wait, poll arbitration, +D. |
| `wait_index` | 0 | Evaluated measured IRQ WAIT stores relative or absolute three-bit index, even if restart also invalidates phase. | Active and between-tick flag tests. |
| `child_blocked` | 0 | Restart or incoming force clears, else evaluation records valid injected stall without watchdog fire. | +1 EXEC_STALLED in MEASURED. |
| `wdt_cnt` | 0 | Incoming force, restart, fire, completed evaluation, non-wait stall or released active poll clears. Waiting poll or stalled wait increments to FFFFFF even if disabled. A delay or inactive clock holds. | Exact split comparison or selected LOG2 bit. |
| `div_cnt` | 0 | Divider restart clears, edge sync loads the wrapped 16-bit value of INT−1 shifted right once, tick loads INT−1 plus carry modulo 65,536, else decrements. | Tick enable. |
| `div_frac`, `div_late` | 0 | Divider restart or edge sync clears. Each tick saves low byte and carry of nine-bit sum, even stopped. | Next sum and measured reload. |
| `sync_prev` | 0 | Every clock takes first mapped IN bit. | Edge detector, gated by current driven enable. |
| `cod_rx_level`, `cod_rx_run` | 0 | Both pins low outside LEVELS or LEVELS wait stall restores IDLE/0. Otherwise accepted coded IN saves physical level and counts qualifying bits up to 7, resetting run on drop or break. | Decode, drop, counting jumps. |
| `cod_tx_level`, `cod_tx_run` | 0 | Undriven low-bank OUT_BASE restores IDLE/0. Automatic half inverts level when granted. Successful coded OUT stores level and run up to 7, clearing run for stuff or break. Main write excludes automatic half. | TX coding, second half, stuff and counting jumps. |
| `cod_tx_flip` | 0 | Undriven clears. New Manchester OUT arms only if allowed. Due tick without rearm consumes even if another main write wins. Other coded OUT clears. | Automatic half scheduling. |
| `held_valid` | 0 | Restart, sticky off or automatic half clears before a successful main pin/direction write can record qualification. | Sticky replay even when stopped. |
| `held_dir`, `held_set`, `held_data` | 0 | Sticky main write without stall stores direction choice, map choice and logical result even if valid clears. Side-set never writes them. | Replay through current mapping when valid. |
| `tx_wr`, `rx_wr` in FIFO | 0 | Flush clears before increment on accepted push. TX bus (host before stream before answer) excludes incoming link. RX producer is PUSH or automatic IN. | Bank write addresses. |
| `tx_rd`, `rx_rd` | 0 | Flush clears before increment on accepted pop. TX explicit pull or background refill, never PEEK. RX bus host or store excludes link. A held copy bars other takers. | Head selection for SM, host, link, store. |
| `tx_cnt`, `rx_cnt` | 0 | Flush clears, else old count plus accepted push minus accepted pop. Both can succeed inside limits. Old full blocks a push, old empty blocks a pop. | Full, empty, level, STATUS, interrupts, SPI, link and store arbitration. |
| `g_word[].word` | 0 | Per-slot gate. Bank A normally accepts TX, B RX. Joined RX owns A too, joined TX owns B too. Flush can leave a written slot unreachable. | Selected TX or RX head. |

Three-bit pointers use mask 3 or 7. Four-bit counts represent 8.
Both joins set give both sides depth zero, so both full and empty
are true. The unused head is masked on empty reads. A flush discards
arrivals but cannot undo an instruction's other effects.

### CRC and receiver

| State | Reset | Writers and winner | Readers |
|---|---|---|---|
| 14/16 `poly_a`, `poly_b` WO | 0 | Corresponding sequenced full word broadcast to both units. | Feedback, implicit width and initial equality test. |
| 15/17 `res_a`, `res_b` WO | 0 | Same broadcast by address. | CRC_OK comparison including first clock. |
| 61/62 `seed_a`, `seed_b` WO | 0 | Same broadcast by address. | Explicit initial value, first OK and BIT. |
| 18 `ctrl` | 0 | Sequenced low 11 masked 707 in both units. | Start selection, send inversion, primary readback. |
| `vpin` per unit | 0 | Attached routed SET PINS and side-set, side-set wins within SM. Process SM0 through SM3. While enabled only the current owner writes. While off, later writes can replace earlier bits until first enable. | EN, SEND, bank choice, primary 18 or routed auxiliary 63, route interlock. |
| `owner` | 0 | First allowed transition to enabled in ascending scan. A release can reopen selection for a later SM. | Control filter, step, sent and one-hot SEND. |
| `was_en` | 0 | Copies previous EN every clock. | Initial value versus saved result, first OK. |
| 19/64 `crc` | 0 | Old EN permits update. Start from seed if previous enable was low, else stored value. Owner SEND shifts zero on sent, suppressing data. Otherwise owner step shifts and XORs on feedback. No shift stores current calculation, disabled holds. | Calculation, BIT, OK, host result, auxiliary hidden without route. |
| `n0`, `n1` | 0 | Falling edge takes raw selected line, rising edge takes old n0. | n1 and decoder's second sample. |
| `prev`, `last`, `alt` | 0 | Process synchronized rising sample then falling sample. Save final input, midpoint level and saturated preamble alternations. First edge initializes last and resets alt. | Next transition, delimiter test. |
| `st` | IDLE | Off forces IDLE over final sample result. First edge enters PRE, delimiter enters DATA, timeout or bad preamble returns to IDLE. | Sample steps and frame pin. |
| `q`, `seen`, `phase_hi` | 0 | Second sample builds on first. Midpoint adjust or increment in mode 0, restart age at 1 on midpoint in mode 1, add 4/5/6 modulo 48 in mode 2. Upper bits cleared outside tracking. | Timing windows, timeout and next phase. |
| `valid` | 0 | Off clears, new bit wins over take or new frame clearing a held bit, else retain. | SM0 wait and take. |
| `bit_o` | 0 | New bit replaces old. First sample wins if both report a bit. Taking alone leaves old data invalid. | SM0 coded IN when valid. |

### Store

The memory port and core bus have different winners. A host write to
memory wins the port, followed by host refetch, page fetch, RX write,
lookup read, then TX fetch. A direct core access, retry or bank access
blocks the engine on the bus. Otherwise the order is page word, page
jump, queued TX, lookup answer, RX take. A host access to 1B–1F can
coexist with an engine bus transfer. A later assignment to the next
state cannot retract a transfer already made.

| State | Reset | Writers and winner | Readers |
|---|---|---|---|
| `ew` | 0 | Shift in each engine program write, retaining two clocks. | Host retry condition. |
| `wait_q` | 0 | New host access replaces a wait, setting it only for a sequenced write blocked by a page word. Otherwise retain while busy, clear on replay. | Bus arbitration and replay using live, held host address/data. |
| 66 `bank` | 0 | Valid host write with upper bits clear. Host always changes. TX holds if running or holding a word, RX if running, pages if any old hold. A simultaneous new request can use the new bank. | Readback, port selector, stale test. |
| 1B `ptr` | 0 | Host pointer write or host 1C read effect/write increments modulo 1024. Addresses disjoint. | Host readback, host memory address and stale comparison. |
| `refill` | 0 | Pointer write, data access, host bank change or RX write at matching bank and pointer sets over servicing the old fetch. | Host read-ahead request. |
| `mem[]`, `upper[]` | — | Host write beats RX stream or addressed write, one selected half. Simulation initializes both arrays to zero only at startup. | Synchronous memory reads for all clients. |
| `m_dout_q`, `read_bank` | — | Simulation read loads both halves on a read without write. Selector samples granted bank each clock. | Selected half meaningful only with a valid delayed tag. |
| `last_rd` | NONE | Tag granted read as ahead, page, TX or lookup, else NONE including writes. Port grants exclude overlap. | Four data bypass multiplexers. |
| `ahead_q`, `pg_data_q`, `tx_word_q`, `ans_q` | 0 | Each captures selected memory result on its matching previous tag, else feeds back itself. Consumers can take the bypass that same cycle. | 1C, page sequencer data, TX duplicate or pair, lookup reply respectively. |
| `pages_en` | 0 | +8 sequencer setup captures bit 29 per SM. | Page mask generation and store request gate. |
| `page_pins` | 0 | Enabled unheld SM SET or side-set based at 27, side-set wins overlapping bits. Host never changes this history. | Partial page number merge. |
| `pend_page`, `pend` | 0 | Host 1D overrides simultaneous SM number for the same slot. Requests set pending even during retirement. Selection then consumes the chosen pending bit, retaining its number. | Grant and page load status. |
| `hold` | 0 | Request or selection sets bit. Retiring jump leaves its bit equal to updated pending, so re-request stays held. | Normal issue, SM request inhibition, 1D and bank lock. |
| 6B `fair_pages` | 0 | Direct host bit 0. Same-edge choice uses old policy. | Readback and grant order. |
| `pg_busy`, `pg_sm`, `pg_page` | 0 | New selection starts busy with chosen index and pending page, beating old jump retirement clearing busy. Idle starts lowest. Rotating handoff starts above previous owner if possible. | Arbitration, word address, instruction mask, forced jump, retirement and rotation. |
| `pg_word` | 0 | Grant resets, issued page word increments to 32. | Low five bits select memory and instruction slot only below 32. Sixth bit permits terminal jump. |
| `pg_have` | 0 | Fetch sets, new grant or issued word clears. Fetch requires old busy, no word held and index below 32, excluding either clear. | Page fetch and bus issue. |
| `pg_jump` | 0 | New grant or retirement clears, jump issue sets only if clear. | Suppresses duplicate jump, schedules release. |
| 1E `tx_sm`, `tx_end`, `tx_wide` | 0 | Host stream load only. | Target FIFO, parity, packing, end checks and readback. |
| `tx_addr`, `tx_run` | 0 | Reload wins over advance. RUN needs unequal endpoints if narrow, equal parity if wide. Advance on narrow or low fetch and on wide delivery. Stop when next address equals end. | Port, pair phase, bank lock and 1E. |
| `tx_have`, `tx_low` | 0 | Reload drops pending entry. Otherwise delivery clears have, narrow or high fetch sets it. High fetch alone saves previous low half, ignored on cancellation. | TX arbitration, bank lock and paired data. |
| 1F `rx_sm`, `rx_end`, `rx_look`, `rx_bytes`, `rx_poke` | 0 | Host load only. Bytes requires LOOK. Poke requires LOOK without bytes. | Readback, FIFO selection, remaining space, request type and reply format. |
| `rx_addr`, `rx_run` | 0 | Host load wins. LOOK runs without end, ordinary RUN requires different endpoints. Addressed take replaces address. Ordinary memory commit increments modulo 1024 and stops at end. | Memory writes, capacity, bank lock, 1F. |
| `rx_word`, `rx_have`, `rx_wr` | 0 | Reload clears flags. New take wins over old commit clearing have. Save selected half, or force low 16 for bit-26 write and set write flag. Addressed commit clears write flag. LOOK only takes when no old question held. | Write data, address, memory choice and capacity. |
| `ans_have`, `ans_odd` | 0 | Reload drops answer validity. Lookup fetch sets valid and byte selector. Answer delivery clears valid. Cannot fetch behind old valid. | Lookup throttle, bus request and reply byte. |

### Widths, defaults and first use

* The shared ALU uses unsigned operands. X/Y decrement wraps at 32 bits,
  IRQ-relative addition wraps only the two low bits, and pin indices
  wrap at five. Bit count zero means 32, while rotating by zero is
  correct for a full word. Count plus width needs seven bits before
  saturation. A side-enable subtraction can wrap when count is zero,
  but `ss_active` is false then. Pair 15 has an explicit zero neighbour.
* Opcode, JMP, OUT, MOV and write-byte cases without a default enumerate
  all binary selector values. SET and source decode have explicit
  defaults. The store's read default is STREAM_RX inside its restricted
  window. The instruction decoder and the store's next-state block
  start with defaults. Verilog `reg` temporaries in
  functions and combinational blocks are wires here. They have no reset
  or independent write edge. The simulation latch in cfg is intentional.
* The memory output and bank selector have no reset. NONE after reset
  selects reset copies, then a read supplies both before use. Write
  STORE_PTR after reset to fetch even address zero. The physical store
  has no guaranteed initial data. All pages and values relied on in
  the new tests were written first. Simulation's zero-filled arrays
  cannot validate initial silicon contents.
* Test-only shadow state is outside the circuit. In SM and FIFO gate
  checks `f_x`, `f_y`, `f_word` reset to zero and mirror enabled writes
  for equality assertions. FIFO `f_past_valid`, `f_reset_seen` start
  low and latch history/reset for assumptions and assertions. `f_val`
  and `f_pick` are symbolic. `f_tx_in`, `f_rx_in` start low, clear on
  flush/reset or tracked removal and set on selected enqueue. Their
  unreset `f_tx_ahead`, `f_rx_ahead` load on selection and count down
  on valid pops for slot/order checks. Store `f_past` starts low and
  sets on the first clock. Sequencer `f_past_valid`, `f_live` and
  `f_*_prev` flags start low. They record clock history, reset validity
  and previous strobes. Unreset `f_prev`, `f_req_data`, `f_req_addr`
  capture the held tuple and request every clock before live checks.
  SPI's separate property include is verification code outside src.

## Accesses left open by pin traffic

I used the table at `origin/verify/pin-traffic` commit `261907cea39b12aba932a6a80375d8fe2b6bff4f`.
Each row below points to a new pin test. This includes the explicitly
open accesses and additional gaps described in the table. Addresses
are hex. Offsets refer to the machine window starting at 20, 30, 40 or 50.

| Address | Exercise and result |
|---|---|
| 00 | `collisions` moves PUSH one clock before, on and after disabling restart. Same-edge PUSH and PC advance survive. `pages` restarts during hold. |
| 01, 03, command | `cuts` makes RX nonempty mid-command. Status stays F0 then becomes F1. `collisions` fills both joined modes and disables both. |
| 02 | `collisions` checks watchdog against write-one clear, plus empty/full transfer flags. A host overflow or underflow cannot coincide with a host 02 write because SPI presents only one address. |
| 04, 05 | `collisions` offsets IRQ set against host clear and WAIT clear against host force by −1, 0, +1. Set wins both ties. |
| 06, 0D, 60, 67 | `pads` reads bypass mask, configurations and both virtual match bits as polarity changes. `instructions` checks delayed WAIT PIN versus GPIO. |
| 07, 08, 11–13 | `pads` checks raw latches against inverted outputs, enables, released inputs, side-set and machine priority. |
| 0A–0C | `pads` checks IRQ and watchdog high fields, INTE masking, routing, clearing, restoration of GPIO10 and loopback. |
| 0F, 10 | `instructions` multicasts at 31 then 0. `pages` aims a host word at 31 of a different machine with the first page word due on or one or two clocks before the host write. Readback ABCD and pointer 0. |
| 14–19, 61–64 | `crc` checks WO reads, both seeds, polynomials, residues, SEND inversion, busy route, competing owners and edge-aligned polynomial rewrite. First shift uses old polynomial, next uses new. |
| 1A, 69 | `coder` changes MANCH between halves, checks pair 15, stuff and refill, sends a preamble and 1011 to all three receiver settings, tries rate writes on and off and checks whole-word decode. |
| 1B, 1C | `streams` checks 1023 to 0, prefetch after a same-address overwrite and after switching host banks. |
| 1D, 6B | `pages` starts machine 1 first. With three more waiting it observes 1,0,2,3 by default and 1,2,3,0 rotating. Same-edge host request beats program. |
| 1E | `streams` cancels a blocked pair. `more_streams` stops during a high-half fetch, then restarts without mixing pairs. Equal endpoints deliver 512 wide pairs, checked by count and last word, zero narrow. |
| 1F | `streams` writes 0013 at 21 with top selection on, reads it back by lookup, masks WRITES in byte mode, and moves cancellation across five arrival times. A take on the stop edge is discarded, an already granted memory write survives. |
| 66 | `pages` changes bank one clock after a request (blocked) and on its edge (accepted). `streams` checks host refetch and TX lock. |
| +0, +1, +5 | `divider`, `live`, `pads`, `instructions` check fractional spacing, maximum period, edge sync, masks, wrap settings, output qualification and pin mapping. |
| +2 | `collisions` changes join around an arrival. Only a push after the flush remains. Two eight-word RX rounds and eight TX pulls check bank boundaries and order. |
| +3, +4 | `instructions` checks PC, forced WAIT versus memory readback in both modes and instruction memory after pointer wrap. `collisions` checks a forced jump arriving on watchdog fire. |
| +6 | `collisions` checks old empty/full versus PULL, and orders link word 7 against host word 8. Host wins the tie. |
| +7 | `streams` pushes on clocks 63, 64, 65, 68 and 74. Only 64 gives the host the question, other cases give TX the answer exactly once. `cuts` and `live` cover abort and miss. |
| +8, +E | `collisions` lowers an exact limit after more than 4096 clocks of waiting. `live` lowers LOG2. `longest` compares two machines on waiting tick 16,777,216, one with input arriving then. Only the other fires. |
| +9–D | `instructions` reads X, Y, ISR, OSR and packed counts, blocked forced execution and restart. Includes decrement from zero and 31+2 shifted bits. |
| 6A | `instructions`, `forced_delay`, `watchdog`, `live` cover the DF mask, sticky release, combined MOV, delay, input masking/staging, MEASURED, V0 WAIT, output mode discard and unsupported live switching. |

## Reproduce locally

Run from the repository root with Verilator, a C++17 compiler, Make and
Python 3. The pin driver uses only top-level ports. It never changes
internal state. The separate [Python cases](model_cases.py) use ordinary
model bus writes and clocks. The checks record the reviewed behaviour,
**including the two failures**. A successful run means the observations
were reproduced. It is not a clean bill of health.

```sh
LONG=1 verif/line_review/run.sh
```

The full run reproduced 456 pin checks and all four groups of model cases.
Omit LONG for a shorter run without the 24-bit watchdog endpoint.
The new SPI driver samples MISO before raising SCK, four chip clocks
per half period, filter on. Count the first low clock as 1. The last
command rise is at 61, data is copied on 65, and the first read effect
reaches the core on 73. A 32-bit write reaches it on 321 (16-bit IMEM
on 193). Normal sequenced settings land one later. Raising GPIO0 three
clocks before a target lets two synchronizer stages and a WAIT put the
following instruction on that edge. Timing is inferred from the RTL
and checked by moving events across boundaries.

Other local checks, using temporary build directories and the existing
expectations, were as follows.

* [Pin traffic](../pin_traffic/README.md) built on the reviewed revision.
  `101 1500000` ran its directed cases plus 87 random cases in 1,501,465
  clocks. `grid` ran 2,672 cuts in 13,031,176 clocks. Both reported zero failures.
* `make -C verif/lockstep` passed all 29 tests with Icarus and cocotb.
  A separate run with `STORAGE=latch MODULE=test_collisions COCOTB_TEST_MODULES=test_collisions`
  passed all 18 with functional library models. The default random comparison
  included 20 seeds. These tests compare selected state at the core boundary.
* In `verif/formal`, ran `sby -d <fresh-directory> NAME.sby prove`
  for cfg, seq, fifo, store, crc, wdt, mrx, mrx48, mrx_track and spi.
  Also ran fifo tasks gates and scratch, spi tasks prove_off, fastwrite
  and fastwrite_off and `python3 verif/formal/one_taker.py` from the root.
  All passed. The proofs cover the listed assertions only, including
  their reset, input stability, join and protocol assumptions.
* Verilator 5.049 development build, `--lint-only -Wall -Wno-fatal`
  on the ordinary top reported unused parameters and signals only.
  The manual comparison used [ISA](../../docs/isa.md), [registers](../../docs/registers.md)
  and the relevant machine, pin, host and protocol sections of
  [architecture](../../docs/architecture.md).

No RM memory implementation or layout abstract review, physical build,
gate-level timing, analogue pad behaviour, metastability, board test,
or exhaustive combination of live changes. No claim for machine counts
other than four. No repair or change to an existing expectation.
