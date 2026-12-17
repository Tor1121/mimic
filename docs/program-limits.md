# Which limits can a program change?

At 48 MHz one machine can clock I2C at **400 kbit/s** with 65 clocks low
and 55 high, or **100 kbit/s** with 240 of each. Both lines stay
released during setup. The replacement Maple sender separates data
from enable. The Wiegand reader can now release both wires between pulses.

This review starts from `e8f5b9d`. It groups repeated claims from
[STATUS](../STATUS.md), [protocols](protocols.md#what-is-missing), the
other pages and [flow reports](../flow/reports) by the limit a user
would encounter. Dated experiments can describe an older chip.
Each row has one verdict.

- **Lifted here** means the same check failed on the old path and
  passed on the new one with the frozen Verilog.
- **Could be lifted by a program** includes host work and changes of
  machine allocation. Each proposal needs its own fit and timing test.
  Where an alternative already ships, the row identifies it.
- **Needs hardware** means the exact requirement exceeds a fixed
  resource or needs an external circuit or clock. A slower or narrower
  substitute may still be useful.

## Five changes and their evidence

| Limit on the old path | Verdict | What to load and what remains |
| --- | --- | --- |
| Fast-mode low of 1,150 ns at 40 MHz. The [sweep](../flow/reports/open-drain-2026-12-15.md) reached 360.767 kbit/s with high setup and 362.401 with low setup | Lifted here | `I2C48` at 48 MHz, divider 5, 24 ticks per bit. One controller, no arbitration. Clock stretching or a late host can slow a transfer. |
| Standard-mode low of 15/32 of 10 µs, 4,687.5 ns instead of 4,700 ns. The old driver uses 96.2 kbit/s at 40 MHz | Lifted here | `standard_mode=True` on `I2C48` selects divider 20 and moves one tick from low to high on both data and ACK. The Pico program keeps its original timing. |
| Five clocks of high drive during controller setup, or a low pulse with the opposite setup order | Lifted here | From reset the new controller leaves the output latches at zero and shifts sink enables. No enable inversion or setup pulse. Requires uninverted bidirectional pads and external pull-ups. |
| Both Maple pads change data and enable at clock 268 | Lifted here | [Replacement TX](../sw/examples/maple_tx.pio) sets data high during WAIT on B while both pads float. Clock 268 changes only enables. The sender still drives highs and does not add light-gun support. |
| Wiegand TX drives both idle wires high | Lifted here | [WiegandReader](../sw/mimic/drivers/wiegand.py) with `open_drain=True` changes the three SETs to sink enables. From reset, use adjacent bidirectional pads with pull-ups. The default still drives high. Level conversion is still needed above 3.3 V. |

Pass the assembled [I2C programs](../sw/examples/i2c_48.pio) to the
[driver](../sw/mimic/drivers/i2c.py). For example, from `sw/` with an
initialized host and SDA on pad 2, SCL on pad 3,

```python
from pathlib import Path
from mimic.asm import assemble
from mimic.drivers.i2c import I2C48

programs = assemble(Path("examples/i2c_48.pio").read_text())
master = I2C48(host, 0, programs, 2)  # add standard_mode=True for 100 kbit/s
data = master.write_read_blocking(0x50, [0x11], 2)
```

The START sequence clears the input register while SCL is still high.
Its final jump pulls SCL low. Dispatch to the first address bit now
takes the same five ticks as dispatch after an ACK. Each ordinary
Fast-mode bit holds the previous value for five ticks and sets up
the next for eight. The high phase checks SCL after four ticks.
The program waits for SCL on data and ACK clocks. As in the original
driver, a NACK on the final write byte is ignored. START and STOP use
timed line states, so do not assume arbitrary stretching there.

[Wire checks](../sw/tests/test_lift_limits.py) write four bytes, write
a pointer and read two bytes across a repeated START, then read a byte
in a separate transaction. All **108** data and ACK slots take 120 or
480 clocks apiece with the model host keeping up. A separate Fast-mode
run through the SPI host model checks in-byte timing with both rises
delayed by 15 clocks. START, STOP and bus free time are extra. The table gives worst observations in ns, rounded
to the nearest ns. Assertions use the unrounded times.

| Timing | Fast required | Fast observed | Standard required | Standard observed |
| --- | ---: | ---: | ---: | ---: |
| SCL low, minimum | 1300 | 1354 | 4700 | 5000 |
| SCL high, minimum | 600 | 833 | 4000 | 4000 |
| START hold, minimum | 600 | 1354 | 4000 | 9583 |
| Repeated START setup, minimum | 600 | 729 | 4700 | 7333 |
| STOP setup, minimum | 600 | 729 | 4000 | 7333 |
| Bus free, minimum | 1300 | 2500 | 4700 | 9833 |
| SDA setup, minimum | 100 | 521 | 250 | 1917 |
| Data hold on the bus, minimum | 0 | 21 | 0 | 21 |
| Data or ACK valid, maximum | 900 | 833 | 3450 | 3083 |

The peer can change SDA one clock after SCL falls. The controller's own
hold is checked separately against 300 ns. Both wires start high and
fall immediately. The five cases per mode use zero delay, five clocks on both,
and the upper delay on SCL alone, SDA alone or both. At 48 MHz the
100, 300 and 1,000 ns cases round up to 5, 15 and 48 clocks.
These are digital delays to one threshold. The Standard-mode worst high
has **no spare clock**. No measurement here establishes analogue rise
or fall time, spike suppression, pad delay, bus capacitance or compliance.
The 1,000 ns Fast-mode case in the original report is outside the
300 ns rise limit.

For Maple use the [round's driver](../verif/heldout/runs2/maple_bus/driver.py)
and replace only `programs["maple_tx"]` in its program table with the
assembled sender above. On the same three packets as `maple.0`, the
resolved wires and enables match the original for all 9,883 clocks.
There are still 7,020 clocks driving high and now zero simultaneous
changes. The wire reader and RX machine both recover the packets.
For Wiegand the receiver reads both cards, with 52 low pulses of 50 µs
spaced 1 ms apart within each card at a 1 MHz test clock. Neither pad
drives high in the digital model. The [original survey](../sw/tests/test_open_drain.py)
intentionally checks the old traces.

Run from the root with the Pico examples and assembler configured as
in [the check guide](check-it-yourself.md). The first test commit
`b2b9137` exercises the old paths. All 13 cases failed there, with
the model and Verilog agreeing for 431,089 clocks. With the replacements
and added recovery, pad, SPI and comparison checks, all 21 tests passed.
Replay compared 19 chip instances for 522,038 clocks without a difference.

```sh
make -C verif/replay
cd sw
PYTHONPATH=../verif/replay:. python3 -m pytest -q -s -p recorder tests/test_lift_limits.py
```

## Remaining protocol limits

### I2C, 1-Wire and slow buses

See [protocols](protocols.md), [program faults](program-faults.md),
[the pad survey](../flow/reports/open-drain-2026-12-15.md) and
[the driver experiments](codex-experiment.md).

| Stated limit | Verdict | What it would take |
| --- | --- | --- |
| Old controller at 40 MHz, including its short START, repeated START and STOP with unmodified timings | Could be lifted by a program | Recount both byte paths for 100 clocks per Fast-mode bit or 400 per Standard-mode bit. The existing standard option repeats the short states. The new timings above assume 48 MHz. |
| Last write byte NACK ignored. Timed START and STOP states assume no intervening stretch. No multi-controller arbitration | Could be lifted by a program | Check the final write ACK separately from the expected NACK on the last read. Wait for SCL during the control sequence, sample SDA on transmitted ones and release both lines on loss. |
| Default target loses a fifth write and sends FF on empty reads | Could be lifted by a program | Already selectable with `stretch=True`. Service the queue while SCL is low. Add a watchdog and release both wires on abandoned transfers. A controller that ignores stretching needs prebuffered data. |
| Listener overrun, stand-in needs service between writes, about 20 bit times, stretches reads only | Could be lifted by a program | Stream the passive capture to the store. For active emulation use the stretching receive loop and mark transaction boundaries in the buffered data. |
| Stand-in only replays known write prefixes, returns FF on misses or excess reads, writes never change answers and values never age | Could be lifted by a program | Keep a register pointer and writable image, update it from writes and the host clock. The separate I2C memory example already handles 256 volatile bytes and wraps. Simulate busy time with a timer and address NACKs. |
| Nonvolatile contents across power loss | Needs hardware | The store is SRAM. A host can reload a saved image if it has persistent storage. |
| 1-Wire command needs 2 µs recovery after zero instead of 1 µs | Could be lifted by a program | Tick the command loop at 1 µs, retime presence, sampling and watchdog, then test both release phases and the first read. The search triplet fix alone does not change this loop. |
| Two-machine device only answers READ ROM, no conditional search or device commands | Could be lifted by a program | SEARCH ROM already uses a third machine. Gate its launch on alarm state for conditional search. Dispatch function commands to pages after selection. |
| No 1-Wire overdrive | Could be lifted by a program | Use a faster tick and shorter reset, presence and slot paths. Switch at the overdrive command and budget synchronizer delay against the read strobe at 48 MHz. |
| DALI lamp implements three queries and five commands, no search addressing | Could be lifted by a program | Extend the host command table and lamp state. Implement random address, comparison, withdrawal and short-address assignment. Preload frequent replies in a lookup table to reduce dependence on host service within 3.5 ms. |
| Modbus device handles function 3 and 6 only, RS-485 direction separate | Could be lifted by a program | Dispatch more functions in the host. Side-set a spare pin for transmit enable through the last stop bit, allowing for the transceiver turnaround time. |
| ST7920 write-only, fixed waits | Could be lifted by a program | With R/W connected to a spare output and DB4–7 on bidirectional pads, release data before reading the busy flag and RAM in two nibbles. A board with R/W tied low needs rewiring. |
| Wiegand reader sends at most 32 bits, card helper expects 26 | Could be lifted by a program | Keep a frame counter across pulls, push receive chunks and check parity for the selected format in the driver. |
| T=0 fixed exchange without speed negotiation or parity retries | Could be lifted by a program | Parse procedure bytes and negotiation on the host, change divider between characters and reserve a retry path on the machine. |
| ADB fixed address 2, register 0 and two bytes. Joybus preloaded poll reply | Could be lifted by a program | Decode commands into a register table, load responses ahead of turnaround and implement writes or controller state updates. |
| SENT one data byte and checksum, servo demo eight intervals, S.BUS fixed footer, LCD status only | Could be lifted by a program | Extend the host frame builders and parsers, stream longer pulse trains, select the footer variant and keep a display memory image. |
| MDIO Clause 22 station only, active preamble and data highs | Could be lifted by a program | Add address cycles for Clause 45. For pulled-up MDIO shift complemented bits to directions, release before turnaround and check the PHY delay. |
| SDA2506 controller drives ones, memory image has no partial read or bulk erase | Could be lifted by a program | Send sink enables on D. Stop reads on deselect and walk the addressed store for total erase. The later memory already performs individual writes and erases. |

### Ethernet

The [original notes](eth-rx-notes.md#what-it-does-not-do) describe the
queue path. The [drivers](../sw/mimic/drivers/ethernet.py) distinguish
the linked queues from store capture. Sending a reply, rearming and
buffering another whole frame are separate requirements.

| Stated limit | Verdict | What it would take |
| --- | --- | --- |
| 40 MHz RX and 48 MHz full-speed USB cannot share this clock | Needs hardware | RX takes eight half-clock samples per bit. Changing a machine divider does not retime that sampler. Independent clocks or a different receiver are needed for those two exact programs together. |
| 100 bytes in before FCS, 144 out or 104 out while listening | Could be lifted by a program | Use the store for RX or TX. Store RX already captures 1,518 bytes including FCS. Keep the small queue for the other direction and budget shared resources. |
| One frame until rearmed, host reading leaves a gap and a slow host can miss the first ping | Could be lifted by a program | Partition shorter captures into slots, record boundaries and restart the receive loop locally. Prebuild replies and rearm before doing host processing. The three-register restart in the notes takes 2–6 µs with a fast host. |
| Linked queue loses a frame during TX, RX and TX share the checksum unit | Could be lifted by a program | Separate RX storage from the TX queue, precompute the outgoing FCS and reserve the CRC unit for input. Keep link pulses alive and test overlapping starts and the 9.6 µs gap. The stock queue test still expects loss. |
| No address filtering or collision handling | Could be lifted by a program | Reject unwanted destinations during header capture. For half duplex monitor receive activity while driving, abort, jam and schedule randomized retries. The interface must expose collision information. |
| Empty TX queue mid-frame corrupts the frame and leaves drive asserted | Could be lifted by a program | The driver already prequeues. Add a bounded stall exit that releases the pins and restores link pulses. |
| Two full 1,518-byte captures resident together, or indefinite reception above host bandwidth | Needs hardware | Two frames exceed the 2,048-byte store. A ring only absorbs finite bursts. A deeper buffer or faster drain is needed. |
| Long or noisy cable, isolation and true line levels | Needs hardware | Use suitable magnetics and a line interface. One short cable and one adapter on the FPGA establish no wider electrical margin. |

### USB

See the [device notes](usb-notes.md), [current options](architecture.md#what-remains-untested-or-limited),
[program experiments](codex-experiment.md), [reply proof](../flow/reports/usb-reply-deadline.md)
and [receiver follow-up](../flow/reports/program-deadlines-2026-12-17.md#follow-up-on-the-full-speed-receiver).

| Stated limit | Verdict | What it would take |
| --- | --- | --- |
| Low-speed device has only control endpoint zero, five switches and five lights. No low-speed keyboard | Could be lifted by a program | Move the second complete token comparison and report lookup into the handshake machine as at full speed. Rebudget the worst 6.5-bit reply and keep NAK available on both endpoints. Change the host request handlers to expose other pins. |
| Eight-byte control packets, no host-to-device data stage, unsupported requests stall | Could be lifted by a program | Buffer and assemble OUT packets, check length and toggles, handle duplicates and the status IN. Larger legal full-speed packets require streaming or new packing. Eight is the low-speed control limit. |
| Only IN retries in the full-speed retry profile, prior profile ignores missing ACK, final completion requires polling | Could be lifted by a program | Persist each transfer until a valid handshake, reject duplicate OUT data without applying it twice and poll completion even for the final packet. Preserve old and new address state until status succeeds. |
| Retry and interrupt IN compete for the handshake machine, its FIFO, IRQ5 and watchdog. Interrupt mode ignores both ACKs | Could be lifted by a program | Try moving replay data to the store and ACK detection to the receive path. Prequeue both answers, retain per-endpoint toggles and retest every busy path. Fit in the four machines remains open. |
| Fixed eight-byte reports, host computes CRC, short presses can vanish between polls, no boot protocol or LED output | Could be lifted by a program | Store length and CRC with each report, latch transitions until sent, implement class requests and the LED output data stage. A pulse wholly between samples needs a faster sampler. |
| Status IN before report publication, address change during a live report unsupported, possible NAK or silence during change | Could be lifted by a program | Quiesce reports for the status exchange and double-buffer address and token state. Switch at a confirmed transaction boundary. |
| Only newest completed full-speed request survives overrun. Invalid traffic can leave payload words. Low-speed SETUP plus empty status fills four words | Could be lifted by a program | Drain promptly, stage packets in the store and commit boundaries only after CRC. Discard invalid tails and apply backpressure before accepting more. Bound latency even for reset detection between keep-alives. |
| Store contention can delay report handshakes. No deadline guarantee with another user | Could be lifted by a program | Keep the existing two idle clocks per transferred word, reserve lookup windows and exclude unrelated transfers during service. |
| Full-speed endpoint-zero EOP accepts 3–9 SE0 samples. Optional retry needs four samples to cover every phase | Could be lifted by a program | The main receive fix already tests once per clock. Apply equivalent detection to retry with a shorter wait loop and recheck false endings, retries and 8–26 clock turnaround. Do not generalize the endpoint-zero proof to report traffic. |
| Device only, no USB host | Could be lifted by a program | For a single low-speed peripheral, schedule reset, keep-alives, tokens, data, ACKs and retry timeouts locally. Use the host driver for enumeration. |
| Host port power, line bias and electrical compliance at either speed | Needs hardware | Supply VBUS and proper terminations for host use. Check actual pad drive, rise, skew, thresholds and jitter on the board. A simulated handshake cannot establish these. |

### CAN

See [the original node](can-notes.md#what-it-does-not-do), [current error handling](protocols.md#what-is-missing)
and [the ACK timing report](../flow/reports/program-deadlines-2026-12-17.md#can-ack-slot).

| Stated limit | Verdict | What it would take |
| --- | --- | --- |
| Original 11-bit node rejects extended identifiers, can miss the next frame, stays silent on errors | Could be lifted by a program | Mixed and extended receivers already handle 29-bit IDs. Select the error profile for autonomous flags. Its counters and recovery still use the host. |
| Eight data bytes, remote requests require DLC zero, larger DLC can confuse framing | Could be lifted by a program | Keep the remote DLC for the host but count zero payload bytes. For Classical data map DLC above eight to eight bytes. Longer application messages need segmentation or a different frame format. |
| No CAN FD | Could be lifted by a program | Explore a reduced-rate profile with a separate FD parser, larger store-backed payloads, switched bit timing, stuff count, fixed stuffing and CRC-17/21. There is no demonstrated fit or full-rate claim. |
| Physical FD rates beyond the clock budget, slow transceiver or long bus beyond the early arbitration sample | Needs hardware | No program recovers a signal before it propagates. Use suitable transceivers and a shorter bus, or reduce the rate. The original arbiter budgets three eighths of a bit. |
| No receive filtering, four RX words, one long frame or two short, loss during host delay | Could be lifted by a program | Compare identifiers before committing payloads, keep acknowledging valid traffic and stream accepted frames to a bounded queue. |
| Start can lag by a tick. ACK can begin three clocks early at 250 kbit/s. Overlap alone does not guarantee the sample point | Could be lifted by a program | Recheck RXD immediately before start, resynchronize to edges, retime the ACK for a specified phase range and sweep divider phases. For the proved 75–87.5% window the delimiter sample must be within the last 2.5 receiver ticks. |
| Exact edge placement for arbitrary unknown phase or delay | Needs hardware | A clocked pad has a finite timing grid. Phase capture or a separate timing interface would be needed for tighter guarantees. |
| Poll between frames, discard partial RX, one send and manual retries, eight idle bits after servicing a stuff error | Could be lifted by a program | Have the driver retain pending frames, flush partial words on flags, retry after idle and run the recovery counter concurrently with cleanup. Rebudget the packed programs and the 32-clock minimum in multiples of 16 for the error profile. |
| Incomplete prolonged and overlapping flag counts, overload frames, passive transmit suspension | Could be lifted by a program | Count actual dominant runs and delimiters, recognize overload during intermission, update the host counters and gate TX on eight extra recessive bits when passive. |
| Post-arbitration recessive-to-dominant mismatch can look like arbitration loss. Last transmitted EOF bit unchecked | Could be lifted by a program | Mark the arbitration boundary, compare TX against sampled RX through the seventh EOF bit and distinguish ACK, arbitration and bit errors. Recheck the flag deadline. |

### SPI, debug and capture

See [the programmable SPI target](../flow/reports/spi-target-deadline.md),
[protocols](protocols.md#what-is-missing), [driver experiments](codex-experiment.md)
and [the analyser](logic-analyser.md#what-it-cannot-do).

| Stated limit | Verdict | What it would take |
| --- | --- | --- |
| Mode 0 target needs 11 clocks to first rise, halves of at least six, 12 rise-to-rise within a byte and 14 across bytes with arbitrary pauses. Allow 16 with the chip's controller | Could be lifted by a program | Preload the first bit, pipeline the next byte or unroll the last bit to remove PULL and counter setup from the critical path. Recheck the AA FF failures with 14 and 15 extra low clocks before rise eight. Extend other modes with phase-specific waits. |
| Target CS high for 24 clocks by default, delayed MISO release, only four queued replies and FF on empty | Could be lifted by a program | Shorten the watchdog with a new pause analysis or use another machine to watch deselection. Stream responses, reserve RX space and choose a different filler. A shared controller must allow release before selecting another target. |
| SWD test target has an ID and two writable words, 16 clocks per half, needs a line reset on unsupported or bad headers | Could be lifted by a program | Extend the request table with WAIT, FAULT, partial-transfer recovery, switching and a store-backed access port. Predecode the header to shorten turnaround. |
| Real processor memory or debug access without a physical connection | Needs hardware | A simulated register bank cannot create an internal processor debug port. |
| Serial JTAG TAP subset, three machines, fixed TCK pad 3, 24 clocks per half, TMS and TDI stable through high, no TRST | Could be lifted by a program | Relocate WAIT and pin windows, sample on the edge and add a reset watcher on a spare pad. The store TAP already trades breadth for one machine and an idle host. Add instructions and virtual scan registers through its action table. |
| Actual boundary-scan cells and asynchronous hardware reset | Needs hardware | Software can shift an image but cannot insert cells or an asynchronous reset path into the frozen design. |
| cJTAG fixed reply playback in the round. Later target needs ten clocks per half, keeper, idle host, no multidrop, reconnect or debug port | Could be lifted by a program | The later WAIT and direction side-set follow pauses. Extend the selection state table, rearm on escape and add addressed register service. Budget store use and TDO setup. |
| FIFO analyser needs contiguous input bits and a single level or edge trigger | Could be lifted by a program | Capture a wider window and unpack in the driver. Use the shared match pin or an IRQ from a trigger program to select a pattern. |
| FIFO analyser keeps 38 words after trigger, first sample one clock later, no history. Machines occupied until read | Could be lifted by a program | The store analyser already keeps history and 1,024 samples of 16 bits at 8 MS/s at 40 MHz. Use a circular buffer, freeze at the trigger offset and free machines after transfer. Stalls leave gaps. |
| Above 16 pins, relay needs two clocks per sample, leaving eight words at full speed | Could be lifted by a program | Split pin windows across synchronized samplers or interleave alternate clocks and reassemble on the host. This spends machines and only extends finite depth. |
| Unbounded or millions of arbitrary full-rate samples, sub-clock pulses, or zero-latency synchronized external inputs | Needs hardware | Relay and SRAM capacity, sampling rate and two synchronizer stages are fixed. Bypass only for appropriately timed inputs. Use external capture or memory for the stronger requirement. |

## Chip resources and the host

See [the instruction differences](isa.md#differences-from-the-rp2040),
[registers](registers.md), [the architecture](architecture.md) and
[the design costs](../README.md#what-it-costs-and-what-is-not-shown).

| Stated limit | Verdict | What it would take |
| --- | --- | --- |
| Four machines, 32 resident instructions each, five-bit jump targets. USB takes four, CAN three or four | Needs hardware | More simultaneous machines, more directly addressed words or running directly from synchronous SRAM would change the core. |
| A longer sequence or fewer free machines | Could be lifted by a program | Use pages at quiet boundaries, split work across machines, precompute tables on the host or replace loops with streamed instructions. Allow 100 clocks per uncontended page swap, more for competing requests. |
| Four FIFO words per direction or eight joined, links only to the next machine | Needs hardware | Extra independent queue slots and arbitrary routing require storage and interconnect. Pack data or use the store for more effective depth. |
| No native add, no spare register for repeated comparisons, single-pin waits and limited simultaneous pin actions | Could be lifted by a program | Use complement and decrement for increment, table walks for arithmetic, TX peek for constants, PIN_MATCH for a masked pattern, side-set or a synchronized helper for another action. |
| General single-cycle arithmetic, extra register, multiple independent comparators, arbitrary pin truth tables or edge capture | Needs hardware | One shared registered match costs an extra clock, and counting edges consumes instructions. Bypass removes synchronization only where input timing permits. |
| One bit-serial CRC up to 32 bits. No two independent live accumulations | Needs hardware | Two seed banks can start different checks but share state. Precompute a known outgoing checksum or check buffered data on the host when a concurrent line-rate verdict is unnecessary. |
| Coder stuffing consumes a tick and constrains counting jumps. Manchester overrides NRZI | Needs hardware | Independent simultaneous encoders on one shift path would require more logic. Pre-encode fixed data or assign separate machines instead. |
| No OUT_STICKY, INLINE_OUT_EN, OUT_EN_SEL, neighboring IRQ blocks or indexed RX FIFO moves. Reserved MOV operation 3 differs. Forced instruction runs next clock | Needs hardware | Exact binary semantics are fixed. Port individual sources with explicit direction updates, flags, ordinary pulls, two MOVs or a compensated schedule. |
| Faster worst-case clock, routing capacity and pad timing margin | Needs hardware | These depend on cells, wires, process, voltage and temperature. A typical-corner estimate cannot raise the guaranteed 48 MHz. |
| 16 output signals, eight releasable. Dedicated outputs start low and cannot float. Inputs cannot take 5 V | Needs hardware | Choose a bidirectional pad and pull-up where possible. Otherwise use isolation, inversion, latching or level translation outside the chip. Software cannot run before reset releases. |
| Multiple writers can contend and pin assignment checks are static | Could be lifted by a program | Reserve complete coder pairs, direction and side-set windows, IRQ and host lanes. Stop writers before remapping and recheck every owner. Hardware enforcement would need an interlock. |
| 1,024 × 16 volatile store, unknown power-up data, reset retains contents. One port, one stream each way, one lookup in flight | Needs hardware | More capacity, automatic reset clearing, byte write strobes, simultaneous clients or independent lookup FIFOs need hardware. Initialize explicitly and schedule access. |
| Byte lookups cannot be written directly. TX is normally 16 bits, RX stores one half. Equal endpoints give no narrow stream | Could be lifted by a program | Use one byte per word or merge a read and write. Pair words for up to 512 wide TX entries with matching endpoint parity. Split longer RX records and divide a full narrow ring into nonempty ranges. |
| Four clocks for lookup, two for an addressed write, one narrow TX word per two clocks, one RX word per free clock. Lookup occupies both queues | Needs hardware | The native latencies and port widths are fixed. Use another machine for host messages. Some timing budgets, including the 8049 memory example, leave no room for host traffic. |
| A busy host starves the store. A narrow TX stream can clear RUN before its last FIFO write. Restarting RX can lose pending words or strand a lookup | Could be lifted by a program | Leave idle clocks between polls, wait for FIFO space and the final transfer after RUN falls, stop producers and drain outstanding work before restarting. Respect the two-clock store access spacing and wait for sequenced writes. |
| SPI host reads at most clock/8, filtered writes clock/6 or clean unfiltered writes clock/4. Filter needs three high CS clocks between transactions | Needs hardware | Faster native sampling or recognizing shorter gaps with the same rejection guarantee needs a new port. The four-line FIFO path increases payload per edge only. |
| Single-line throughput, ordinary quad framing incompatible with the special FIFO mode | Could be lifted by a program | Use a programmable host to emit the four-line format, batch writes and pace refills. The TDM follow-up already sustains eight channels where single-line SPI stalls. Use glue for a fixed controller that cannot emit the format. |
| Spikes on SCK can erase short levels. Consecutive bad samples and alternating corruption defeat the filter | Needs hardware | Allow five clocks per level for an isolated bad sample, clock/10. For stronger interference improve wiring or conditioning. Turning the filter off gives up rejection. |

## Limits in the held-out pages and pad reports

The [first](held-out.md), [second](held-out-2.md) and [third](held-out-3.md)
rounds used different revisions. [Later changes](codex-experiment.md)
already supply lookup, addressed writes, paired TX, selectable CRC seeds,
exact watchdog ticks, peek and masked pin comparison. The verdicts below
apply to the remaining task on today's chip. They do not revise the rounds.

| Stated limit | Verdict | What it would take |
| --- | --- | --- |
| AM230x coarse reset threshold, 8048 ROM missing, AUD needs a register copy, EM4100 reads its own pin | Could be lifted by a program | Use the exact tick watchdog, byte lookup and peek or a repeated host-supplied constant respectively. The old hardware findings predate those options. |
| AUD RAM monitor, XY2-100 status and new coordinates every word, LPC peripheral reply latency | Could be lifted by a program | Prequeue values, sample status in parallel, use lookup and provide wait states where allowed. Slow the external clock if necessary. A source faster than the sustained input rate still runs out. |
| LPC 33 MHz clock or a same-period answer inside the synchronizer delay, LFAST 320 Mbit/s, cJTAG with an unrestricted external edge rate | Needs hardware | Two transitions per LPC period alone need 66 MHz. The other cases need a faster or edge-clocked interface. The demonstrated low-speed LFAST program runs at 5 Mbit/s. |
| IR code subset, EM4100 Manchester only, RC command decoder missing, T55xx tag did not answer | Could be lifted by a program | Encode additional documented envelopes, measure pulse widths for receive, select coding tables and schedule a tag response after a recognized command. |
| Exact AC97 half-period off the 40 MHz grid | Needs hardware | Supply the demonstrated 24.576 MHz board clock. Fractional division gets an average with jitter. |
| AC97 finite burst, synchronized Miller receiver, Morse speed known in advance, SIRC receiver only 12 or 15 bits | Could be lifted by a program | Stream or refill buffers at the required rate, recover phase from transitions, estimate the unit from marks and count a 20-bit frame before timeout. |
| Z80 five address bits and 32-byte window, previous byte briefly driven, 17-bit cycle did not fit | Could be lifted by a program | Paired TX and speculative lookup already permit streamed cycles and 5 MHz RAM on that bus. Bank the small window and defer enable for clean data at a slower rate. |
| Full 29-line Z80 interface | Needs hardware | Use address latches or expand the pin count. Banking cannot expose all signals simultaneously. |
| PDI device subset, two address bytes with ten used bits, single-byte LDS/STS, valid stops assumed, no BREAK or stalled-clock recovery | Could be lifted by a program | The newer RAM already runs at 4 MHz with parity checks. Page in other opcodes, validate stops and reset on a long break or timeout. Stream bulk replies as in the wide TX test. |
| DCF77 finite 102-minute playback, fixed standard time in 2000–2099, no leap seconds or drift correction | Could be lifted by a program | The calendar table walker already removes refill. Add century, zone and leap-event tables and periodic host calibration against an external reference. |
| FlexRay single sample and bounded drift range, no five-sample vote at 10 Mbit/s | Needs hardware | At 48 MHz there are fewer than five machine samples per bit. Use a faster sampler for a true vote at that rate. Simultaneous channel CRCs also need independent engines. |
| Maple RX does not classify start pulse counts, checksum checked by host, no light-gun sequence | Could be lifted by a program | Count B pulses while A is low, dispatch reset or special patterns from documented counts, and keep the XOR in the host or a helper. |
| IEEE 488 control pads 8–15 and VPW TX pad 14 cannot release | Needs hardware | Keep external bus drivers and sense feedback. Moving a single signal to pads 0–7 costs a different pin assignment and cannot make dedicated outputs float. |
| cJTAG TMSC and both PDI roles drive ones | Could be lifted by a program | On a compatible pulled-up link use direction bits for lows through idle and turnaround. Check timing against actual rise delay. A keeper alone cannot supply the pull-up. |
| PJDL pulses on a pulled-down wire, USB PD BMC on CC | Needs hardware | Keep the matching electrical interface. A sink-only pad cannot source the PJDL high or reproduce both CC drive levels. |
| Active highs on LIN, DALI and CAN transceiver inputs | Could be lifted by a program | Where compatible pull-ups are present, recode logic-side lows as enables, including the LIN node UART. Retain the physical transceivers. A recessive high at TXD is expected. |
| CEC, PJDL and VPW fill one program, VPW host swaps roles | Could be lifted by a program | Keep time-critical loops resident, page at interframe gaps, or split arbitration, retries and answer handling across machines. |
| EM4305 predetermined read, Microwire lacks erase and bulk commands, SLE 4432 subset without 4442 verification, SWIM target no entry or local image | Could be lifted by a program | Dispatch command pages to a store image, walk ranges for erase, check the card code and counter before writes, and detect the SWIM entry sequence before enabling local service. |
| LFAST header fitted to the decoder, incompatible caliper formats, six versus seven cJTAG changes, seven-segment 9 read as q | Could be lifted by a program | Select the documented variant explicitly, keep the seven-change activation for that probe, and change the segment table for the alternative glyph. Missing specifications and incompatible judges still require independent references. |
| Logic pads alone cannot supply differential signalling, isolation, field modulation, infrared, analogue power or higher voltages | Needs hardware | Use the [external parts](external-parts.md) for each interface, including coils, LEDs, pull-ups, drivers and conversion. Digital programs only time their logic inputs. |

## Where the evidence stops

A missing measurement or proof does not imply a missing chip feature.
These are the boundaries of the claims above.

- The [deadline checks](../flow/reports/program-deadlines-2026-12-17.md)
  bound target address ACK at 12 or 15 clocks and 1-Wire presence onset
  at 37–40 clocks under their stated inputs. They do not prove the
  entire exchanges, shared-pin operation or this new controller. CAN
  assumes the delimiter phase. The [USB proof](../flow/reports/usb-reply-deadline.md)
  covers a matching IN after setup, not arbitrary traffic histories.
  The [SPI proof](../flow/reports/spi-target-deadline.md) assumes selection
  and RX space. It does not establish deselection or analogue setup time.
- [Program mutations](program-faults.md#limits) are single changes on
  the model. [Replay](../verif/replay/README.md) compares sampled outputs,
  enables and read replies. It does not compare internal state or test
  metastability. A passing decoder is evidence only for the format it
  understands. Missing or mismatched decoders, including PS/2 frame
  alignment and the caliper, are limits of the check.
- [Local CAN gates](../flow/reports/can-node-on-gates-2026-12-14.md) had
  a bench edge race. The [rerun](../flow/reports/gates-after-host-fix-2026-12-14.md)
  recorded a simulator failure. [Installation gaps](../flow/reports/fresh-machine-2026-12-14.md)
  and different tool versions affect reproduction. None sets a new
  protocol rate.
- Placement, routing capacity, timing margin and SRAM electrical limits
  require physical design work. The [layout spread](../flow/reports/layout-spread-2026-12-14.md),
  [delay trial](../flow/reports/gates-with-delays-trial-2026-12-15.md)
  and [five delayed tests](../flow/reports/gates-with-delays-2026-12-16.md)
  have specific corners, phases and models. They do not cover all tests,
  individual SRAM bit delays or final sign-off. The [current build](codex-experiment.md)
  targets 48 MHz. No program raises that timing guarantee.
- The [board evidence](tour.md#5-what-has-not-been-shown) covers selected
  FPGA scenarios. No new board, cable, gate-delay or silicon measurements
  were made for these five changes.
