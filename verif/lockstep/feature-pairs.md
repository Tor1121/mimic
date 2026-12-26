# What happens within three clocks?

The [pair table](pair-matrix.csv) compares two samples of lockstep traffic.
Each row names two actions. For the default mixed run, `together` gives the first case
and the later clock of a witness. `separate` gives a case for each action, possibly
the same case with a larger separation. `incompatible in one mode` covers the three
mutually exclusive receive clocks and the four conflicting uses of one STREAM_RX
configuration (normal capture vs lookup, byte lookup or addressed write, and byte
lookup vs addressed write). This does not rule out changing modes between operations.

| Run | Pairs within 0–3 clocks | Additional evidence |
|---|---:|---|
| Existing random_lockstep, seeds 1 and 2, 4,000 cycles each plus setup | 59 | Last column of the table |
| feature_pairs, default seed 0x66b | 482 of 666 | 177 separate, 7 incompatible in one mode |
| Union | 486 | 427 found only in the mixed sample, 4 only in the original sample |

The four original-only pairs are debug reads near IRQ, CRC, coder and divider activity.
Keep the original test. A shared clock establishes proximity. It cannot show whether
the two actions affected each other. Some events are nested, e.g. a wide fetch
also counts as TX. Pair counts do not distinguish every parameter value.

## Reproduce

Run in this directory with Icarus and cocotb. The default Makefile also includes the
new module. The report is optional and records first hits only.

```sh
PAIR_REPORT=/tmp/witness make COCOTB_TEST_MODULES=feature_pairs
PAIR_SEEDS=2 make COCOTB_TEST_MODULES=feature_pairs
make COCOTB_TEST_MODULES=test_lockstep COCOTB_TEST_FILTER=random_lockstep SEEDS=2 CYCLES=4000
```

The first command is the short run. The second is a longer local option.
The third reproduces the original workload. For the last CSV column a temporary
observer wrapped Lockstep.step in that workload, saving the same pre-edge values
as tick in [feature_pairs.py](feature_pairs.py), calling events after each step and
clearing recent hits on every reset. The original workload also makes arbitrary
bus accesses, so a hit there need not reflect deliberate configuration.

Each new case resets the core. The store persists. Programs only consume initialized
words. A host access is spaced at least six core clocks from the next one, leaving
the bus stable through a deferred write. These are register-bus tests, with no
physical SPI timing claim. On every step the normal lockstep comparison checks
architectural state, FIFO contents, pins, host interrupt and selected bus data.
The additional comparison checks both 1,024-word vectors, four instruction memories,
sequencer state, SM configuration, held outputs and wait state, both CRC units and
configuration, MRX phase, match B, bank and arbitration settings, input stages,
virtual pins and host outputs. This checks the backing state of registers.
It does not issue simultaneous reads at all addresses or compare unused FIFO slots.
Power-up SRAM is zero in this simulator. No reliance on that value is intended.

## Extension inventory and action definitions

Settings follow the [register map](../../docs/registers.md) and
[ISA differences](../../docs/isa.md). Names in the middle column index the CSV.
The last column names another focused test or a case in the new module.

| Feature and settings | Action counted | Test |
|---|---|---|
| Per-SM instruction memories, IMEM_PTR mask and address, IMEM_DATA, sequenced configuration | Program on page word sent, Deferred on host write held | independent_page |
| Host bus, SM_INSTR force and delay, CTRL enable, restart and divider restart, SM_DBG_X/Y/ISR/OSR/STATE | Host on transfer, Debug on debug read | independent_page, measured_lockstep |
| SM_CLKDIV integer/fraction, EXTCTRL.EDGESYNC, IN_BASE and pad drive | Divider on instruction evaluation with counter change, Edge on realignment | s0m0 |
| IRQ flags, IRQ_FORCE, clear, relative index, INTR/INTE, FDEBUG, SYSCFG.IRQ_PIN_EN, virtual pins 16–23 | IRQ on flag change | s0m1 |
| EXTCTRL.STATIRQ and STATIRQ_SEL, EXECCTRL STATUS_SEL/N | Status on flag alone holding STATUS high | irq_status |
| WDT_EN, WDT_VEC, WDT_LOG2 or WDT_EXACT with SM_WDT_LIMIT, sticky timeout | Watchdog on fire, Exact on exact fire | s0m0, test_lockstep.exact_watchdogs |
| EXTCTRL.TXLINK, FIFO joins and host priority, TX_PEEK | Link on word moved, Peek on completed pull peek | link_peek |
| PIN_MATCH and PIN_MATCH_B masks and levels, virtual pins 26 and 30, INPUT_SYNC_BYPASS | MatchA and MatchB on result transitions | both_matches, test_two_matches |
| EXTCTRL.CRC, CRC_ROUTE and owner, control outputs EN/SEND/SET, POLY/RES/INIT A and B, CTRL INIT_ONES/USE_INIT/SEND_INV, REG/AUX, virtual inputs 24–25 and 28–29 | CRC and Aux on owner data or send steps | dual_polynomial, test_dual_crc |
| EXTCTRL.CODER, one-bit shifts, NRZI, STUFF, IDLE, LEVELS, counting jumps, differential pair | Coder on coded activity except waiting, Stuff on insertion/drop | s0m3 NRZI, s0m4 levels |
| CODER_CTRL MANCH, PAIR_EN, PAIR, virtual pin 27, MRX_CLOCK 0/1/2 | Flip on transmit second half, RX40/RX48/Track on SM taking decoded bit | s0m0/1/2 respectively |
| STORE_PTR/DATA, STORE_BANK bits host/TX/RX/page, busy locks and read ahead | Bank on selector change | lookup_bank_lock, page_bank_lock, address_refetch |
| STREAM_TX machine/start/end/run, WIDE, STREAM_RX machine/start/end/run, HOSTRX_TOP | TX and Wide on fetch, RX on SRAM capture | wide_peek, rx_top |
| STREAM_RX LOOK, BYTES, WRITES, pushed bit 26 | Lookup and Byte on fetch, Write on addressed commit | byte_lookup, address_refetch |
| PAGE_LOAD machine/page, EXTCTRL.PAGES and SET or side-set on 27–31, PAGE_ORDER | Page on fetch, SelfPage on program request, Rotate when a higher pending SM actually beats the lowest | independent_page, s0m0 |
| PIO_COMPAT OUTPUTS with OUT_STICKY, INLINE_OUT_EN, OUT_EN_SEL, MOV operation 3, V0 gating MOV PINDIRS and WAIT JMPPIN | Sticky on mapped sticky MOV, Mov on operation 3, V0 on suppressed direction MOV | independent_page, test_output_controls, test_isa_claims |
| PIO_COMPAT INPUT_STAGE, PAD_INPUTS, IGNORE_DELAY, MEASURED for IRQ WAIT, force, pending EXEC and instruction readback | Stage on extra sample changing, Measured on issuing IRQ WAIT 1 | s0m0, measured_lockstep, test_output_controls |
| Physical pad mapping and overrides PAD_IN_INV/OUT_INV/OE_INV, SYSCFG.LOOPBACK, DBG_PADOUT/OE | Pin state checked, no separate pair bin per override | s0m0, output_lockstep |
| SPI status byte, EXTCTRL.HOSTW and HOSTRX_TOP, SYSCFG.HOSTNIB_R/W and HOSTFILT_OFF | Serial framing is outside the core. Tested separately, no pair credit | test_spi_four_lines, test_spi_fast_writes, test_spike_filter_rule |

The ten [bus scripts](pair_cases.py) and their literal expected values were written
from the two documents before inspecting the model or RTL. They target order of
wide halves and nondestructive peek, locked lookup bank, byte lane, same-address
prefetch, high-half capture, active page bank, linked peek, IRQ-only status, both
match results and distinct simultaneous CRC polynomials. The ten checks use
non-destructive bus observations. The mixed runs use the model as their oracle.

In s0m0 through s0m4, SM0 receives with an exact timeout, SM1 sends from wide TX,
SM2 writes and asks questions or feeds SM3, and SM3 observes IRQ state. Register
traffic changes matches, input inversion, interrupt mask, bank and fractional
divider during execution. The page schedule creates a three-way queue during
traffic. The independent_page case keeps a separate lookup machine running
while the program on SM0 repeatedly replaces itself. All line samples come
from an in-process synthetic cable or seeded values.

## Runs and limits

The test branch starts at `8b25548ff59d13e4af67fe15834f899520faf104`.
Two separate detached worktrees started at main
`0b691ddd0e9c342b35c45b8a3b0cdff6c3ffa22e`. The second used only
`src/mimic_sm.v` and `sw/mimic/model.py` from
`bf48ab44373c0cdc97235d4d4bdaa23b83daa76c`. I checked the source and
model trees against those pins. Each RTL ran against its own model.

The two-seed option passed 15,903 clocks on each tree and reached 492 pairs each.
Both passed 8,685 mixed clocks and 8,928 original clocks including setup.
The CSV's mixed columns refer to main. The IRQ variant columns give the first
hit there, blank if absent. Both got 482 pairs, 481 in common. Page and Watchdog
met only on main (clock 7,643). Link and RX met only on the IRQ variant (7,511).
In the variant, a measured IRQ wait can release between divided ticks. Identical
stimuli need not produce identical instruction schedules. Neither run tests which
release rule matches external hardware.

The following simulation-only software selection also passed on each tree,
149 tests per tree, from the repository root in Bash.

```sh
PYTHONPATH=sw python -m pytest -q sw/tests/test_{spi_four_lines,spi_fast_writes,spike_filter_rule,output_controls,two_matches,dual_crc,isa_claims,store_banks,store_write,pull_peek,mrx_select}.py
```

No FPGA, external traffic, synthesis or full repository run. The comparison
cannot establish correctness where both implementations share a mistake.
The ten independent checks cover only their specific observations.

## Faults planted in disposable copies

For each row I copied the relevant source tree, changed one line, and passed the
copy as SRC with separate SIM_BUILD and COCOTB_RESULTS_FILE to the short run.
Times are the simulator's first failing assertion, including resets. A build
error or a harness error does not count. The original clean runs are the controls.

The first pass missed fault 14 on both trees. Paging the lookup machine first
stopped its requests. With independent_page, a different machine asks questions
during a page load. Both copies then diverged from their model at clock 8,449.
The final rerun caught 34 of 34 faults on each tree. No fault survived.
No mutated source or model is included here.

| ID | Single change | RTL line on main | Main ns | IRQ variant ns |
|---:|---|---|---:|---:|
| 1 | Page fetch takes TX bank | mimic_store.v:383 | 13201 | 13201 |
| 2 | RX writes and lookups take TX bank | mimic_store.v:384 | 3341 | 3341 |
| 3 | RX writes and lookups follow host bank | mimic_store.v:384 | 5261 | 5261 |
| 4 | TX fetch follows page bank | mimic_store.v:384 | 1381 | 1381 |
| 5 | Allow bank change between lookup questions | mimic_store.v:350 | 2921 | 2921 |
| 6 | Allow bank change between page words | mimic_store.v:351 | 13301 | 13301 |
| 7 | Invert RX versus host bank test on prefetch invalidation | mimic_store.v:285 | 7161 | 7161 |
| 8 | Select lookup byte using address bit one | mimic_store.v:293 | 89801 | 89801 |
| 9 | Use a byte address as word index | mimic_store.v:200 | 5261 | 5261 |
| 10 | Use SM0 top selection only for lookups | mimic_store.v:296 | 8921 | 8921 |
| 11 | Suppress addressed write recognition while TX active | mimic_store.v:298 | 32361 | 32361 |
| 12 | Repeat high half of wide TX in low lane | mimic_store.v:170 | 1421 | 1421 |
| 13 | Ignore round-robin page preference | mimic_store.v:259 | 41221 | 41221 |
| 14 | Block lookup throughout page busy | mimic_store.v:141 | 170321 | 170321 |
| 15 | Block TX fetch while RX active | mimic_store.v:142 | 32001 | 32001 |
| 16 | Route primary CRC controls to auxiliary clients | mimic_core.v:475 | 15801 | 15801 |
| 17 | Route auxiliary controls to primary clients | mimic_core.v:483 | 15801 | 15801 |
| 18 | Acknowledge receiver only from SM1 | mimic_core.v:448 | 37941 | 37941 |
| 19 | Bypass input stage for match B | mimic_core.v:145 | 32461 | 32461 |
| 20 | Use first comparator mask for second | mimic_core.v:145 | 32401 | 32401 |
| 21 | Disable link in measured mode | mimic_core.v:203 | 60981 | 60981 |
| 22 | Complement linked FIFO data | mimic_core.v:254 | 13941 | 13941 |
| 23 | Drop tracking select at receiver | mimic_core.v:446 | 90301 | 90301 |
| 24 | Drop fixed 48 MHz select at receiver | mimic_core.v:446 | 61541 | 61541 |
| 25 | Consume peek under measured mode | mimic_sm.v:524 | 32261 | 32261 |
| 26 | Suppress checksum step on coded input | mimic_sm.v:588 | 37941 | 37941 |
| 27 | Suppress checksum step on coded output | mimic_sm.v:588 | 32321 | 32321 |
| 28 | Suppress timeout on missing Manchester bit | mimic_sm.v:767 | 32401 | 32401 |
| 29 | Acknowledge coded input only when held | mimic_sm.v:591 | 37941 | 37941 |
| 30 | Disable edge sync in measured mode | mimic_sm.v:781 | 32481 | 32481 |
| 31 | Ignore TX stuffing on counting jump | mimic_sm.v:356 | 119421 | 119421 |
| 32 | Disable status IRQ in measured mode | mimic_sm.v:247 | 32941 | 32941 |
| 33 | Forget measured IRQ phase on force | mimic_sm.v:407 | 33201 | 33201 |
| 34 | Take checksum data from SM0 regardless of owner | mimic_crc.v:150 | 16641 | 16641 |
