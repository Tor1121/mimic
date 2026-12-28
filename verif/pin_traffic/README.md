# SPI reads while machines run

From the repository root with Verilator, GNU Make and a C++17 compiler on PATH:

```sh
verif/pin_traffic/build.sh
# Set exe to the absolute path printed on the last line.
"$exe" grid
for seed in 101 202 303 404; do "$exe" "$seed" 25500000 || exit 1; done
```

The script builds the committed top and behavioral SRAM from a Git archive
in a fresh temporary directory. The checker always comes from the working
tree. Pass a revision to the build script to change only the chip. Run
the resulting executable without arguments for just the directed tests.
The two optional numbers select the MT19937 seed and a minimum number of
chip clocks including reset and setup. Replay through the reported trial
with the same seed and clock budget. Each case resets the chip and writes
the store locations it needs. A failure ends that case, reports the first
discrepancy and lets the next case run. Ten failures stop random generation.

## Where to look

[Registers](../../docs/registers.md) and [instructions](../../docs/isa.md)
supply the data rules. The queue repair adds one ownership rule. A read
reserves the copied head until the first data edge or deselection. A miss
reserves nothing, returns zero and records underflow on consumption. The
exact first-edge timing was checked against the SPI implementation after
writing the initial checker. A complete write takes effect at word end.
A single SPI master cannot issue another command inside this interval.
An earlier write can still be taking effect, especially during a page load.

The table includes configuration that controls an external effect as well
as volatile values. Machine offsets are hexadecimal, relative to 20, 30,
40 or 50. **Live** means a test schedules activity during a frame.
**End** means configuration, indirect observation or a settled check only.
**Open** marks an untested access. A live row covers only the named cases.

| Address and register | What can change during access | Evidence and gaps |
|---|---|---|
| 00 CTRL | Enable, restart and divider restart pulses meet issue, stall, watchdog or page hold. FIFOs survive restart. | End, restart with queued TX and enable. No simultaneous page restart. |
| 01 FSTAT, 03 FLEVEL, command status | Machine pushes and pulls, links, both streams, lookup replies and join flushes change occupancy. | End, exact four-machine levels, empty/full and status after transfers. No prediction of changing command status. |
| 02 FDEBUG | W1C races a new underflow, overflow, stalled push/pull or watchdog. | End, RXUNDER, TXOVER, clear and WDT. No same-clock clear/set or exhaustive stall flags. |
| 04 IRQ, 05 IRQ_FORCE | Machine IRQ and WAIT can set or clear a flag while host clears or forces it. | Live, watchdog vector raises IRQ during a read. End, clear and force. No same-clock collision. |
| 06 INPUT_SYNC_BYPASS, 0D PINS, 60 PIN_MATCH, 67 PIN_MATCH_B | Pad transitions, loopback, input pipeline, matching, coder and CRC flags alter what machines see. | GPIO WAIT drives live races. Direct register checks open. |
| 07 DBG_PADOUT, 08 DBG_PADOE, 11 PAD_OUT_INV, 12 PAD_OE_INV, 13 PAD_IN_INV | SET, OUT, MOV and side-set update latches while inversion or direction changes. | Open. |
| 0A INTR, 0B INTE | FIFO changes, IRQ and WDT affect raw flags and masked host interrupt. | End, low eight raw bits. Upper bits, mask and interrupt pin open. |
| 0C SYSCFG | Filter, FIFO lane count, loopback or interrupt routing can switch before a following frame. | End, all read/write lane and filter combinations from reset. No loopback or interrupt remap. |
| 0F IMEM_PTR, 10 IMEM_DATA | Writes advance and wrap the multicast pointer. Page words share the sequencer and can delay a write. | End, multicast and sequential programs verified by execution. Pointer wrap and direct collision open. |
| 14/16 CRC_POLY_A/B, 15/17 CRC_RES_A/B, 61/62 CRC_INIT_A/B | Config lands while ownership, selected set or input may change. | End, random A polynomial. B, residue, explicit initial values and live reconfiguration open. |
| 18 CRC_CTRL, 19 CRC_REG, 63 CRC_ROUTE, 64 CRC_AUX | Owner SET or side-set, single-bit shifts and enable changes alter controls and results. Busy units reject rerouting. | Live, primary snapshot during parallel shifts. End, both results, owner and rejected route. No contention for one unit. |
| 1A CODER_CTRL, 69 MRX_CLOCK | Coded traffic and receive mode change which settings can take effect. | Open. |
| 1B STORE_PTR, 1C STORE_DATA | Read or write advances pointer and fetches next word. Store arbiter also serves pages, RX, lookup and TX. | Live, concurrent stream pop, aborts and wrap. Same-location overwrite open. |
| 1D PAGE_LOAD, 6B PAGE_ORDER | Requests from host or machines set busy, hold issue, fill instructions, jump and release. Other pages affect order. | Live, busy snapshot, completion and execution. Program requests and rotating grants open. |
| 1E STREAM_TX | Store grants, paired halves, queue space and competing writes move pointer and stop stream. | Live pipeline, end and wrap checked for both formats. No mid-pair cancellation. |
| 1F STREAM_RX | Machine, link and host compete for words. Store grants, lookups, address writes and reprogramming affect pending work. | Live, host vs stream, pipeline snapshot, word/byte answers. Address writes and cancellation open. |
| 66 STORE_BANK | Busy engines retain their half. A host switch refetches the pointer. | End, rejected then accepted lookup bank change. No host switch or page bank collision. |
| +0 SM_CLKDIV, +1 SM_EXECCTRL, +5 SM_PINCTRL | Issue and wrap, edge sync, side-set and pad routing can overlap sequenced settings. | End, CRC pin mapping. Divider and execution control writes open. |
| +2 SM_SHIFTCTRL | Join transition discards both queues including simultaneous arrivals. | End, flush with pending TX. No same-clock arrival or joined traffic. |
| +3 SM_ADDR, +4 SM_INSTR | Issue, forced execution, page replacement, restart, stalls and watchdog change PC or fetched word. | Live PC snapshot during lookup. End, forced jump. Instruction readback open. |
| +6 SM_TXF | Host push races pulls, link, stream refill or lookup and may overflow. | End, partial writes, replication and overflow. No same-edge competing producer check. |
| +7 SM_RXF | A push can follow an empty copy. A link or store reader can take a copied word. An aborted read can release a reservation. | Live, all three, plus partial read prefixes and subsequent queue order. Lookup vs host open. |
| +8 SM_EXTCTRL, +E SM_WDT_LIMIT | Link, width, CRC, pages and watchdog settings take effect while machines can still run on old settings. | End, link, widths, top, CRC and exact watchdog. No live threshold rewrite. |
| +9 SM_DBG_X, +A SM_DBG_Y, +B SM_DBG_ISR, +C SM_DBG_OSR, +D SM_DBG_STATE | Shifts, pushes, pulls, forced or delayed instructions, restart and stalls alter execution state. | End, OSR after lookup. Other debug reads open. |
| 6A PIO_COMPAT | Restart after changing execution rules affects waits, instruction reads and input timing. | Open. |

09 DBG_CFGINFO and 0E ID are fixed. No autonomous transition is expected.

## Reproducing the counterexamples

The reference for the two queue failures is `git show e8661ae1:docs/queue-proof.md` at
`e8661ae1` on `chip/pico-timing`. Build with
`verif/pin_traffic/build.sh 8878345` (try/repair-twice), then run that
executable with no arguments. It should fail twice. Do the same with
`verif/pin_traffic/build.sh 1d0e8ba3`. No internal signal is forced.

* **Arrival**. SM0 waits with ISR = 1. Command 27 hex copies an empty
  queue. Pause SCK low for 80 clocks and raise GPIO0 at clock 100 from
  frame start. The push happens during the pause. SPI returns 0.
  FLEVEL should be 10 hex and was 0 on 8878345.
* **Link**. Queue 1 and 2 in RX0 behind a blocked link to TX1 containing
  3 through 6. Use the same read and GPIO timing to release SM1. The host
  receives 1. After 3 through 6, SM1 returned 1 instead of 2 on 8878345.
* **Store**. Start RX0 to addresses 8 and 9. Read STORE_DATA at address
  zero at four clocks per half. Sweep GPIO release offsets 48 through 80
  for a producer of 1 and 2. On 1d0e8ba3 offset 66 left one extra RX word
  and offset 69 stored 1 twice. Both streams had reported completion.

## Scope of the run

The randomized programs use constrained instruction sequences with varied
delays, immediates, lengths, transformations, data and timing. GPIO0
releases a WAIT after a known number of chip clocks. The stream race checks
conservation by removing the observed host claim from an independently
generated ordered list, then checking all remaining words in SRAM, stream
progress, underflow and final occupancy. It allows any valid winner.
Every test has a finite schedule. For example the pipeline must drain
within the snapshot frame plus 500 clocks before the completion reads.
Unexpected waits show up as missing output, wrong PC, stale busy state or
nonempty queues. This gives bounded progress checks for the generated
programs. It does not prove liveness for arbitrary programs.

SCK starts low. Each half lasts at least four chip clocks for reads, three
for filtered writes and two for unfiltered writes. Fractional edge times
are accumulated before rounding to chip samples. The directed store sweep
visits all eight starting phases crossed with all eight fractional half
periods on a 1/8-clock grid. It cuts CS after 0 through 136 pulses in both
directions, always with SCK low. FIFO cuts are random in seeded runs and exhaustive in the separate grid. A partial read
checks every visible bit and accounts for the consumed word. Untransmitted
bits cannot be checked. Digital phase sampling does not exhaust continuous
timing, irregular jitter patterns, spikes or metastability. No gate-level,
physical or board tests were run.

## Measured coverage on bd4c4ca

Verilator 5.049 development build, behavioral SRAM, no model or test
harness driving the register bus. The four seeded runs include the directed
cases in their clock counts.

| Seed | Random cases | Chip clocks | Failures |
|---|---:|---:|---:|
| 101 | 2,699 | 25,505,817 | 0 |
| 202 | 2,682 | 25,506,957 | 0 |
| 303 | 2,695 | 25,505,267 | 0 |
| 404 | 2,664 | 25,501,822 | 0 |
| Total | 10,740 | 102,019,863 | 0 |

In counter order, 1,536 partial FIFO cases, 1,535 pipelines, 1,535
lookups, 1,535 dual CRC cases, 1,533 host/stream races (280 host claims),
1,533 host/link races (764 command-only aborts) and 1,533 watchdog cases.
Mode and starting-phase counters count generated configurations. The width
counter includes generated choices even in cases that do not access a FIFO.
The cuts histogram combines FIFO read and write cuts by SCK pulse number.
The random run missed 74, 80, 81, 88, 102, 104, 109, 111, 115, 122, 124,
129, 131 and 134.

The separate `grid` command sweeps every cut from zero to the end of four
FIFO words in both directions for each of the eight filter/lane modes and
three widths. It changes HOSTW with data queued to check replication with
a full-width read and high or low selection with distinct source bytes.
All 2,672 grid cases passed in 13,031,176 additional clocks.
