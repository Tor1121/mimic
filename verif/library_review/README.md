# Python library review

**Hold the freeze.** A second full-width Wiegand message can disappear.
A partial page selection can reuse a previous script's high bits.
Reading program memory can consume TX data or change a pad. The assembler accepts IN STATUS
but the disassembler calls its source reserved.

Reviewed the software at `94d107f6` and the repairs below. For register
effects and timing I used the corresponding paths in `src/mimic_sm.v`,
`mimic_core.v`, `mimic_store.v` and `mimic_spi.v`, then
[registers](../../docs/registers.md) and [ISA](../../docs/isa.md).
This is a review of callers, with selected RTL checks. It does not repeat
the hardware line review.

## Reproduce

From the repository root with pytest and Verilator available, run

```sh
make -C verif/replay
export PYTHONPATH=sw:verif/replay
python3 -m pytest -q -p recorder sw/tests/test_library_review.py verif/library_review/checks.py
python3 -m pytest -q sw/tests/test_docs.py
```

Run the following two commands separately. Both **should fail** until
the open cases are resolved. The filenames keep the red cases out of
ordinary discovery. No assertion is marked as an expected failure.

```sh
python3 verif/library_review/roundtrip.py
REPLAY_LOG=$(mktemp) python3 -m pytest -q -p recorder verif/library_review/cases.py
```

Replay compares core bus replies and pad outputs clock by clock. It
cannot verify serial framing before the core bus. The SPI tests also
check the bytes or FIFO result, and the whole-chip tests drive the pins.
For a failing pytest assertion, check the recorder log independently.
A mismatched replay need not replace a prior assertion failure.

## Repairs and regression evidence

Tests below live in [test_library_review.py](../../sw/tests/test_library_review.py)
unless otherwise specified. Each was run against the faulty call first.

| Regression | Observation before repair | Change |
| --- | --- | --- |
| `test_clear_after_refused_bank_switch` | With lookup active, requesting bank zero left RX on bank one. Even after clear, STORE_BANK read 4 on both buses. | Remember the accepted bank mask. Reset selectors after stopping the engines. |
| `test_clear_during_page_queue` | Four page requests left PAGE_LOAD at 15 after clear. A swap can replace instructions after an upload. | Stop machines and drain swaps before forcing instructions. Fail on a bounded poll timeout. |
| `test_driver_lookup_does_not_consume_next_program` | The I²C memory driver starts lookup directly. A new program on machine 3 lost its pushed 17 to the old lookup. | Cancel streams through Host, including the plain Host used on a board. Check machine 0 as a control. |
| `test_program_bounds_before_bus`, `test_full_instruction_memories` | Selecting [0, 0] carried into machine 1. Bad offsets, lengths, forced words and PCs could wrap or truncate. | Validate the complete selection, span and 16-bit instructions before the first transfer. Exercise all 32 locations on all four machines. |
| `test_machine_selection_before_bus` | Machine 4 addresses other registers. Enable mask 16 reaches the restart field. | Check the machine or mask before addressing or updating the cached enable bits. |
| `test_spi_stream_remembers_generator_width`, `test_spi_stream_checks_four_lines_before_transfer` | A consumed iterator left HOSTW stale, so a byte became four FIFO writes. Streams could enable four lines with no exchange callback. | Validate while packing once, remember the final setting after sending. |
| `test_pin_mask_before_iteration` | A negative mask never shifts down to zero. A 33rd bit spills beyond the pin field. | Check the mask before the first read. The test traps access so it cannot hang. |
| `test_no_host.py::test_loader_matches_routed_spi[i2c]`, `test_spi_clear_after_direct_lookup` | Unconditional cleanup added SPI transfers after capture had already stopped. | Track start and stop writes in SpiBus. Skip idle work on an unused SPI path. The original recorded loader traffic remains the oracle. |
| `test_spi_address` | Address 128 changes the W bit. A read could write zero to CTRL, stopping a running machine. | Reject addresses outside 0..127 before sending any of the four transaction types. |

## Open cases

[checks.py](checks.py) contains positive controls. [cases.py](cases.py)
contains the following counterexamples. The 58 failures count inputs, not
distinct root causes.

* **Two 32-bit cards.** `test_wiegand_two_full_words` queues alternating
  bits and then 32 zeros through WiegandReader and listens through
  WiegandController. Only the first card arrives. Replay matched all
  14,146 clocks. Autopull already took the next length on the last bit.
  The unconditional trailing `out null, 32` discards it. The example
  program and any preassembled copies need a compatible fix.
* **Partial page selection.** `test_partial_page_after_clear` selects
  page 16, clears, then writes zero to only pin 27. Word zero reads
  `0xe030` (page 16) instead of `0xe020` (page 0). Replay agreed for
  686 clocks. The merge with page_pins in `mimic_store.v` is documented.
  Should clear guarantee reset page pins? For now the first request
  must supply all five bits. Writing them itself causes a swap.
* **Instruction text.** [roundtrip.py](roundtrip.py) tries every canonical
  argument of every opcode with all delay and side data, optional enable,
  and both destinations for side-set. It skips ignored data when optional
  side-set is disabled and excludes reserved aliases. Of 721,518 cases,
  703,150 round-trip. All 18,368 failures are IN STATUS. For example,
  `0x40a1` prints `in <rsvd5>, 1`. The assembler accepts `in status, 1`
  and `checks.py::test_in_status` reads 1 from DBG_ISR as predicted by
  source 5 in `mimic_sm.v`. Separately, `test_text` covers a raw reserved
  word (`0x8101` gains an illegal delay suffix) and compatibility MOV
  operation 3 (`0xa0f9` prints an unparseable operator). Should these use
  a bare raw word? No change to asm.py, isa.py or model.py.
* **Encoding.** `test_directive` accepts an unknown PIO version and a
  two-word program at origin 31. The loader now rejects an explicit
  offset of 31 for that length. `test_fields` shows seven low-level
  instruction helpers mask bad arguments before the checked packer.
  Decide whether raw-bit packing is an intended public contract.
* **Host settings.** `test_config` shows thresholds 33 and −1 wrapping,
  out-of-range dividers rounding back into range, watchdog exponent 24
  saturating to 23 in hardware, an unknown join silently disabling joins
  and a 24-bit host width getting a dictionary KeyError.
  `test_host` covers store address, data and count overflow, invalid
  pages and machines, CRC selection and field widths, coder fields
  spilling into neighbors and pad level 2 becoming high. Narrow stream
  count 1,024 encodes equal addresses and moves nothing. Only wide TX
  uses equal addresses for a full bank.
* **Reading stopped program memory.** `test_read_program_preserves_fifo`
  and `test_read_program_preserves_outputs` read one NOP. The forced
  jump runs background autopull (TX depth 1 becomes 0) and required
  side-set (pad latch 4 becomes 0). Should this call refuse those
  configurations, or explicitly document those side effects? The
  existing description already implies that PC changes.
* **I²C target setup.** `test_target` accepts address 128 or repeats a
  machine number, installing another program over the watcher.
* **Driver inputs.** `test_i2c` traps the first bus access for a bad
  address, byte or negative read length. A negative remainder decreases
  away from zero while the peer keeps answering. `test_usb` queues ACK
  or nine bytes with retry off. `test_driver` covers DMX value 256,
  empty Modbus and HDLC frames (negative counts), an unrepresentable
  low pulse, MIDI note 128 and RC5 address 32. `test_fields` also checks
  DALI, Wiegand, LIN, 1-Wire, PS/2 and USB field truncation.

## Call paths and remaining state

I followed the public calls through their helpers to the bus and grouped
the results by shared operation. These distinctions matter when switching
programs.

| Calls | What runs and what survives |
| --- | --- |
| Assembler, Program, ISA, paths and pins | Pure packing, listing, control-flow estimates and pad ownership checks issue no transfers. A fit check cannot prevent later changes to a configuration. Wrap and side-set are copied by for_program. Load takes its own explicit offset. |
| SMConfig setters | Update local fields. The optional enable consumes a side bit. A threshold encoded as zero means 32. Divider integer zero means 65,536. Pin counts saturate in hardware at 32, 5 and 5 for OUT, SET and side-set. Existing tests exercise the larger raw fields. |
| Host load, read and exec | IMEM_PTR selects the write mask and auto-increment address before IMEM_DATA. No implicit stop, relocation or erase of the unused tail. Read uses forced jumps with a read between the jump and fetch. An exec write is a request, and execution can still be stalled. |
| Configuration, init, start and restart | Init disables only its target, writes divider, execution, shift, pins, optional exact limit and extensions, toggles FIFO join twice, clears debug flags, restarts machine and divider, then forces a jump. Synchronized enable combines the enable and divider restart masks. Restart alone does not flush FIFOs. |
| Clear and reuse | Stop, cancel streams, drain pages, release checksum units via their owners, reset shared controls, reinitialize machines, drop output enables, clear pad levels and IRQs. StoreHost also restores bank and fairness selections it tracked. X, Y and OSR data survive. ISR and its count clear, OSR count becomes 32. Programs must initialize scratch values they depend on. RAM, instruction contents, CRC parameters and dormant exact limits can survive. |
| Pads, match, compatibility and coder | Pin helpers temporarily disable sticky output and install SET windows of up to five bits, restoring configuration while leaving latch changes. Only pads 0–7 have output enables. Match is sampled one clock late. Set the Manchester clock while its receiver is disabled. Coder controls are global, run lengths per machine. |
| Checksum and flags | Configure polynomial and residue high-aligned, optional seed, then shared control flags. Routing is read back because an active owner can deny a move. Disabling a machine alone leaves its unit claimed. IRQ and debug clears are write-one, with a simultaneous set winning. |
| FIFO, interrupts and timeouts | Raw get pops and can set underflow. Raw put can set overflow. Blocking calls poll status and time out in host polls. The exact watchdog compares against ticks minus one. The log watchdog tests the old counter bit, so it vectors on stalled tick 2^n + 1. Neither watchdog bounds a host loop waiting for a peer. |
| Bus, simulator and debugger | SPI command is MSB first, payload low byte first. Narrow TX repeats, RX selects low or high bytes. Fast writes do not refresh status. The direct bus accounts for sequenced writes. Sim records pad samples and PCs, peers provide input. Halt affects one enable bit. Debugger steps spend real bus clocks and cannot reproduce uninterrupted external timing. |
| Store operations | Select a bank before setting the pointer. Pairs write low half first and wrap within one bank. Pages are padded with JMP 0. Grants hold a machine through the final jump. A narrow TX word can still be pending after RUN falls. Lookup consumes RX and answers via TX, or writes when enabled in word mode. |
| UART, DMX, MIDI, LIN, S.BUS, PS/2, T=0, RC5, DALI, Wiegand and pulse drivers | Set the idle latch or release open-drain pads before traffic. Watch shift direction and whether the count precedes data. A queued send can return before the last edge. Readers drain RX and may retain a partial message in Python. Framing markers and timeout vectors differ by program. |
| I²C, SPI, MDIO, JTAG, scan, 1-Wire, ADB and Joybus | The command programs alternate output and input or release directions. Target and watcher machines coordinate by flags. Start and repeated start are distinct. Capture reserves stream space before the transaction and stops streams before reading memory. Restore shared pins and queues before changing roles. |
| CAN, HDLC, Modbus, Ethernet and USB | Configure shared coding and CRC before use. CAN raises ready after data and restarts after arbitration loss. HDLC and Modbus send counts before payload. Ethernet links FIFO relays or streams to memory, then arms via flags. USB queues the count and packet before advertising readiness. Sending, observing completion, cancelling and handling retry have distinct effects. |
| Analyzers, sensors, displays, memory targets, register devices and wire profiles | Arm before traffic, then drain, stop or acknowledge according to the program. A store image and the address it uses survive stopping the consumer. Packing and decoding helpers alone do not touch hardware. Wrappers that delegate to an existing bus inherit that driver's queue and timeout behavior. |
| Examples and no-host | The listener finishes capture before replacement, validates observations, fills unknown bytes with FF, clears and installs the memory target. Ethernet preloads fixed requests and replies. The bench records SPI before cutover and verifies replies and silence afterward. Board code needs physical pins and the corresponding clock. |

Use one host and bus from reset. Cached enable, compatibility, CRC,
bank and width state cannot generally describe changes made behind
their backs by another controller. Reusing the same Python driver
instance can also preserve its private parser state across hardware
cleanup. The review did not establish a universal reset for that state.

## Coverage

* `checks.py` passed 79 tests with 74,192 replayed clocks. It assembles,
  loads, reads back and starts 104 programs from 60 PIO files. The
  64-clock run is a smoke check, with no peer or driver-specific setup.
  Interrupted programs use every machine and either the same machine
  or its neighbor for replacement. Other cases cover 8/16/32-bit host
  widths in both directions, the divider endpoints and fractional steps.
* The wider replay run passed 538 tests with five skips across assembler
  and register claims, program limits, wires, combinations, buses,
  pulses, drivers, timing, CRC, coder and SPI tests. Replay compared
  4,503,281 clocks, excluding 64 models modified away from the chip.
  This run covered intermediate revisions. Both DMX tests passed via
  SPI pins on RTL. The full 68-test pin suite and local gate simulation
  were started separately. Their complete results are outside these
  totals.
* The public example commands ran from `sw`. Both DMX scripts, the
  assembler listing and Python output, all six demos individually,
  USB plus CAN, the default set and the VCD option ran. The README UART
  and debugger sessions ran. The three resource-fit commands included
  the expected conflict. The wire replay matched the checked-in TSV.
* Seven no-host tests passed, including the exact loader transactions.
  Ran bench.py, assemble_demo.py and audit.py on generated and tracked
  traces. Ethernet and I²C respectively had 421 and 572 SPI transactions
  before cutoff and zero afterward. The two whole-chip no-host cases
  passed on RTL before the last SPI guard changes. The local routed netlist did not match the digest in
  docs/no-host.md, so no fresh routed-gate comparison is claimed.
* The board-limit, I²C margin and device batch passed 142 tests with
  53 optional decoder checks skipped. The decoder build prerequisites
  included autoreconf and libsigrok, unavailable here. No board,
  external electrical timing, physical controller or silicon checks.
  No sealed material used.

## Files read

Every line of the following 149 tracked source files was read. The two
compressed CSVs were processed in full by the audit and replay checks,
not manually inspected sample by sample.

### `sw/mimic`

`__init__.py`, `asm.py`, `debugger.py`, `host.py`, `isa.py`, `model.py`, `paths.py`,
`peers.py`, `peers_can.py`, `peers_eth.py`, `peers_usb.py`, `pins.py`, `program.py`,
`regs.py`, `sim.py`, `spi.py`, `store.py`

### `sw/mimic/drivers`

`__init__.py`, `_capture.py`, `adb.py`, `am2302.py`, `can.py`, `can_errors.py`,
`can_extended.py`, `can_mixed.py`, `cjtag.py`, `dali.py`, `dcf77.py`, `devices.py`,
`dht11.py`, `dmx.py`, `em4100.py`, `ethernet.py`, `hd44780.py`, `hdlc.py`,
`heldout_formats.py`, `hx711.py`, `i2c.py`, `i2c_clone.py`, `i2c_memory.py`,
`i2c_target.py`, `joybus.py`, `jtag.py`, `jtag_store.py`, `jtag_target.py`, `lin.py`,
`logic_analyser.py`, `mdio.py`, `midi.py`, `modbus.py`, `onewire_device.py`,
`onewire_memory.py`, `onewire_search.py`, `passive.py`, `pdi_ram.py`,
`peripheral_frames.py`, `ppm_sum.py`, `ps2.py`, `pulse_pair.py`, `rc5.py`,
`register_targets.py`, `reserve_i2c.py`, `reserve_serial.py`, `reserve_spi.py`,
`sbus.py`, `scan_registers.py`, `sda2506.py`, `sent.py`, `spi_target.py`,
`spi_write.py`, `st7920.py`, `swd_target.py`, `t0.py`, `usb_device.py`,
`usb_keyboard.py`, `usb_panel.py`, `usb_reports.py`, `wiegand.py`, `wire_links.py`,
`wire_trials.py`, `z80_ram.py`

### `sw/examples`

`adb.pio`, `address_match.pio`, `am2302.pio`, `bridge.pio`, `can.pio`, `can_dlc.pio`,
`can_errors.pio`, `can_extended.pio`, `crc.pio`, `dali.pio`, `dali_rx.pio`, `demos.py`,
`dht11.pio`, `dmx_demo.py`, `dmx_leds_demo.py`, `dmx_rx.pio`, `dmx_tx.pio`,
`em4100.pio`, `ethernet_duplex.pio`, `ethernet_rx.pio`, `ethernet_store_rx.pio`,
`ethernet_tx.pio`, `fall_period.pio`, `hd44780.pio`, `hdlc.pio`, `hx711.pio`,
`i2c_48.pio`, `i2c_clone.pio`, `i2c_target.pio`, `joybus.pio`, `jtag.pio`,
`jtag_target.pio`, `lin.pio`, `lin_rx.pio`, `logic_analyser.pio`, `maple_tx.pio`,
`mdio.pio`, `modbus.pio`, `modbus_rx.pio`, `onewire_device.pio`,
`onewire_discovery.pio`, `onewire_search.pio`, `parts_bench.pio`, `passive_rx.pio`,
`ps2_rx.pio`, `ps2_tx.pio`, `pulse_pair.pio`, `rc5.pio`, `readouts.pio`, `sbus_rx.pio`,
`sbus_tx.pio`, `spi_mode0.pio`, `spi_target.pio`, `spi_write.pio`, `square.pio`,
`st7920.pio`, `store_ram.pio`, `t0.pio`, `uart_rx.pio`, `uart_tx.pio`, `usb_device.pio`,
`wiegand.pio`

### `sw/no_host`

`answer.pio`, `assemble_demo.py`, `audit.py`, `bench.py`, `demo.py`, `pico_demo.py`

### `sw/no_host/traces`

`ethernet.csv.gz`, `i2c.csv.gz`
