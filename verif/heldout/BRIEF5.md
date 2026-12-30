# Held-out round 5 · {name}

Make frozen Mimic send and receive this one-wire pulse format in simulation.
The two directions earn separate verdicts. One fresh chat, one delivery,
no time limit, no coaching, no second task. Work offline in `mimic/`, the clean
project export at `{base}`. Read docs/start-here.md, docs/tutorial.md,
docs/isa.md and docs/registers.md. Earlier examples at this base are
available. No network, other checkout, other submissions, external
implementation, decoder, captures, answers or further references.
Do not seek out test data, proof generators or their examples.
Start no other agents. Do not look into earlier chats, saved memory or
project files.

## Your entire device reference

Before registration the organiser completed this description from the
decoder. [C] identifies paraphrased comment material, [D] marks lines
using implementation details, including mixed lines, and [P] marks
profile conventions. The entire timing table comes from the decoder.
Use the stated send profile. The table gives receiver settings, including
thresholds, in microseconds. The generator is withheld.

UTF-8 with LF including one final LF. SHA-256 of the description
is `{description_hash}` and of the timing table is `{timings_hash}`.

~~~~
{description}~~~~

~~~~
{timings}~~~~

The description and pulse table alone must specify at least one complete
message the decoder accepts. Check the bit coding, framing, repeats,
field and bit order, every checked constant and the exact calculation
and coverage of every checksum, CRC and parity check. If a required
detail is missing, identify the reference gap and stop that claim.
Do not guess, tune from judge feedback or silently change the profile.
Retain all failures. Still attempt the other direction.

## Bench contract

Use the project assembler and mimic.sim.Sim with the store, four machines
of 32 instructions each and 2,048 16-bit store words. STORE_BANK selects
one of two halves of 1,024 words independently for the host, TX, RX
with look-up, and pages. Report the accepted STORE_BANK mask. Busy streams, enabled
look-up and a page swap keep their half. Write STORE_PTR before the first
read. Narrow TX and ordinary RX streams move at most 1,023 words each.
Wide TX can send 512 pairs within one half. Check rx_empty() before get()
because an empty read returns zero. Only additions under
verif/heldout/runs5/{name}/ are allowed. No modification or bypass of
model, assembler, instruction set, storage or Verilog. Use pad 0, high
for mark and low for space, pulled low when released. Choose one fixed
positive integer clock in Hz at or below 48 MHz per direction. Report it
as TX_HZ or RX_HZ in driver.py. Use ordinary host calls for setup and
readout. The host may supply logical fields, drain decoded data and
convert units. It cannot supply scheduled edges, complete wire images,
sample the wire, recover bits from durations or do the chip's framing,
field extraction or integrity work. No host timing of the signal.
Report any service during an exchange. Begin every case with a fresh chip.

Record PIO_COMPAT, divider and input synchroniser settings. Divider INT
zero means 65,536 and requires zero FRAC. INPUT_STAGE (bit 4) adds a
clock to IN, MOV from pins and WAIT PIN. JMP PIN and WAIT GPIO see the
earlier sample. With MEASURED (bit 6), IRQ WAIT checks every clock,
a forced instruction preserves interrupted delay, EXEC delays precede
the child, fractional carry applies one tick later and an OUT past the
pull threshold refills one tick later. SM_RESTART resets coder state.
Leave CRC_EN low for a clock between owners. Follow the register manual
for host read reservations and stream completion. Use fresh Sim instances
even when the host can clear streams, bank selections and CRC ownership.

### Send

Implement send(value, wrong=False) returning the complete Sim including
setup and final idle. Keep external inputs zero. Vary **{field}** over
**{values}**, in order. These are logical values in the inclusive range
{bounds}. Starting at i = 0, take SHA-256 of UTF-8 `5:{name}:i` with
unpadded decimal i, interpreted big-endian modulo the range size, plus
the minimum. Skip duplicates only. Fix and report the message type and
all other independent fields before testing. Declare every expected
reading in order for each seed, including repeats, model, integrity labels
and all payload fields, omitting only time and protocol. Include required repeats,
separators and a real final space. Check every signal and field against
the description, including output enable and timing. The judge accepts one
to 1,200 mark/space pairs, each 1 to 100,000 microseconds after rounding
edge times. Keep all clocks. The organiser will compare the exact
decoder's JSON to all three intended messages.

### Receive

Implement arm(sim, wrong=False) to set up reception during low idle.
Implement receive(sim, cycles) returning an ordered list of field
dictionaries. The organiser creates Sim with an opaque pad callback,
starts the recording on the first clock after arm returns, passes its
length in clocks and holds the input low afterwards. Run all cycles
and a fixed documented drain time including host accesses and readout.
Never drive pad 0. Only the chip may observe the callback or signal.
No access to traces, model internals, case index, file names or expected
values in the driver. Never branch on length except for running the bench.
Return every complete reading, in order, including repeats. Identify
device type, integrity check and every decoded field and unit. State the
meaning of each key and any rounding in advance. Test locally on your
own messages only. The organiser will run three hidden real recordings
and compare every published answer after delivery.

For **each** direction wrong=True must substitute a deliberately faulty
PIO program, all inputs and checks unchanged. Identify the instruction
change. The same external comparison must reject it on all three cases.
A crash, skipped test, missing judge or local assertion cannot count.

## Deliver once

Supply {name}.pio, driver.py, test_{name}.py (pytest) and REPORT.md in
verif/heldout/runs5/{name}/. Return that directory once as {name}.zip,
including partial work after any stop. Do not publish, open a pull request or trigger CI.
Record commands and versions, clock and pad evidence, seed inputs,
mutations, machine and instruction counts, store use, streams, addressed
accesses, pages, CRC, PIN_MATCH, four-line FIFO use, host traffic,
fastest demonstrated rate and any 40 MHz check, elapsed time, messages
verbatim, omissions and real hardware needs. Report each direction
separately. Full success requires three complete matches and three
rejected controls. Declare any partial claim before judging. It needs
the same evidence for a named subset and the full failure retained.
A hardware limit needs a necessary bound. Otherwise report Not done.
All claims await independent judging.
