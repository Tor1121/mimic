# Verification

The plan has five layers. This file records what each layer checks, what has
actually been run, and what is still missing. Numbers are from the runs
recorded at the bottom; rerun with the `make` target shown.

## Layers

| Layer | Question it answers | Independent of our own code? | Status |
| --- | --- | --- | --- |
| 1. Assembler vs `pioasm` | Do we encode instructions correctly? | Yes: the official Raspberry Pi assembler is the oracle | Done: 28 files, identical output |
| 2. Reference model tests | Does the model run real programs correctly? | Partly: waveforms are decoded by separate decoders | 6 tests |
| 3. Lockstep, RTL vs model | Is the RTL the model, cycle for cycle? | n/a (equivalence) | 203,505 cycles clean; mutation-checked |
| 4. Whole chip through the pins | Does the SPI interface and top level work, in RTL and gates? | Same tests on a gate-level netlist with foundry cell models | 5 tests, RTL and gate level |
| 5. Model vs an independent PIO emulator, formal properties, protocol decoders from sigrok | Is the model PIO? Do invariants hold for all inputs? | Yes | Not started |

### 1. Assembler (`make sw`)

`sw/tests/test_asm_vs_pioasm.py` assembles every `.pio` file in the official
pico-examples tree (24 files, 34 programs) and our own examples with both
`pioasm` and `mimic-asm` and requires identical instruction words, wrap
points, origin, side-set settings and public symbols.

### 2. Reference model (`make sw`)

`sw/mimic/model.py` is a cycle-accurate model of the whole core, written
before the RTL. Tests run complete programs: UART transmit (waveform decoded
independently), UART transmit to receive across two machines through the
loopback, SPI loopback, the same binary at three window bases including one
that wraps, the stall watchdog, and the joined 8-deep FIFO.

### 3. Lockstep (`make lockstep`)

The RTL core and the model receive identical inputs every clock: random
instruction memory (including reserved encodings and pure noise), random
configuration, random pad activity, and random host traffic (FIFO reads and
writes, forced instructions, restarts, flag forcing, configuration and memory
rewrites while running). After every clock edge, every architectural register
must match: program counters, X, Y, ISR, OSR, both shift counters, delay
counter, pending-instruction state, watchdog and divider counters, FIFO
contents in order, IRQ flags, pad latches and sticky flags. The combinational
bus read data is compared every cycle for a random address.

The run also counts functional coverage and fails if any of these was never
seen: every opcode; a stall on each instruction that can stall; all 8 jump
conditions; all 4 wait sources; all 8 OUT and MOV destinations; autopull
refill; EXEC; a watchdog firing; a two-phase instruction in its second phase.

**Is the checker alive?** Four bugs were planted in the RTL one at a time.
Three were caught within 350 cycles. The fourth (dropping one term from the
autopull condition) survived, which showed that term to be redundant: it is
implied by another term in the same expression.

Honest limit: this proves RTL = model. It says nothing about whether the model
is right; that is what layers 1, 2 and 5 are for.

### 4. Whole chip (`make chip`, `make gl`)

`test/test.py` drives the pins only: a Python SPI master running the same host
library that drives the model. Tests: identity and reset values, instruction
memory round trip in one streamed transaction, UART transmit decoded from
`uo_out[4]`, UART loopback across two machines with 8-bit FIFO streaming, and
that an abandoned read pops nothing. `make gl` synthesizes the chip with Yosys
to IHP cells and reruns the same tests on the netlist with the foundry's cell
models.

## Not done yet

- Differential testing of the model against an independent PIO emulator
  (rp2040js is the candidate) on deterministic programs.
- Formal properties with SymbiYosys (FIFO pointers, program counter stays in
  its window, at most one write per pad per cycle after merge, watchdog
  terminates).
- sigrok protocol decoders as oracles for UART, SPI and I2C waveforms.
- I2C and the remaining protocol programs.
- Static timing analysis, place and route, DRC, LVS: nothing physical has run.
  The gate-level netlist here is Yosys output, not the sign-off netlist.
- The lockstep test covers the core at the register bus, not through SPI.

## Recorded runs

| Date | Target | Result |
| --- | --- | --- |
| 2026-12-01 | assembler vs pioasm | 28 files (24 official with 34 programs, 4 ours) identical |
| 2026-12-01 | model tests | 6 passed |
| 2026-12-01 | lockstep, 40 seeds x 5000 cycles | 203,505 cycles, 0 mismatches, no coverage holes |
| 2026-12-01 | everything above, from a clean clone | lint 0 warnings; 34 software tests; lockstep 81,756 cycles; chip 5/5; gate level 5/5 |
| 2026-12-01 | mutation check | 3 of 4 mutants killed, 1 equivalent |
| 2026-12-01 | whole chip, RTL | 5 passed |
| 2026-12-01 | whole chip, Yosys gate level | 5 passed |
