# Which limits can a program change?

At 48 MHz one machine can clock I2C at **400 kbit/s** with 65 clocks low
and 55 high, or **100 kbit/s** with 228 low and 252 high. Both lines stay
released during setup. The replacement Maple sender separates data
from enable. The Wiegand reader can now release both wires between pulses.

This review starts from `e8f5b9d`. It groups repeated claims from
[STATUS](../STATUS.md), [protocols](protocols.md#what-is-missing), the
other pages and [flow reports](../flow/reports) by the limit a user
would encounter. Dated experiments can describe an older chip.
Each row has one verdict. Of **101 entries**, **25 are lifted here**,
**47 could be lifted by a program** and **29 need hardware**. See
[the second batch](#ten-more-limits-in-priority-order) and
[the latest ten](#third-batch-in-priority-order).
The 47 proposals and 29 hardware judgments are engineering assessments.
The 25 changes have targeted tests. These counts use the original baseline. Three of the 29 have since been
added to the chip and are marked *Selectable*: receiving Ethernet on the
48 MHz clock that full-speed USB needs, a second live CRC, and room for two
full-size Ethernet frames. The first Ethernet change also
landed on `main` in [the ping fix](../flow/reports/ping-second-reply-2026-12-17.md).
It counts once. Both receive modes now use that transmitter.

- **Lifted here** means the same check failed on the old path and
  passed on the new one without changing the hardware. Changes include
  host drivers as well as machine programs.
- **Could be lifted by a program** includes host work and changes of
  machine allocation. Each proposal needs its own fit and timing test.
  Where an alternative already ships, the row identifies it.
- **Needs hardware** means the exact requirement exceeds a fixed
  resource or needs an external circuit or clock. A slower or narrower
  substitute may still be useful.

## The first five changes and their evidence

| Limit on the old path | Verdict | What to load and what remains |
| --- | --- | --- |
| Fast-mode low of 1,150 ns at 40 MHz. The [sweep](../flow/reports/open-drain-2026-12-15.md) reached 360.767 kbit/s with high setup and 362.401 with low setup | Lifted here | `I2C48` at 48 MHz, divider 5, 24 ticks per bit. One controller, no arbitration. Clock stretching or a late host can slow a transfer. |
| Standard-mode low of 15/32 of 10 µs, 4,687.5 ns instead of 4,700 ns. The old driver uses 96.2 kbit/s at 40 MHz | Lifted here | `standard_mode=True` on `I2C48` selects `i2c_std48` at divider 12, giving 19 low ticks and 21 high on data and ACK. The Pico program keeps its original timing. |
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
The program waits for SCL on data and ACK clocks. The [driver](../sw/mimic/drivers/i2c.py)
now checks the final write ACK as well. Only the last read byte uses
the expected NACK. START and STOP use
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
| SCL low, minimum | 1300 | 1354 | 4700 | 4750 |
| SCL high, minimum | 600 | 833 | 4000 | 4250 |
| START hold, minimum | 600 | 1354 | 4000 | 8250 |
| Repeated START setup, minimum | 600 | 729 | 4700 | 6500 |
| STOP setup, minimum | 600 | 729 | 4000 | 6500 |
| Bus free, minimum | 1300 | 2500 | 4700 | 10500 |
| SDA setup, minimum | 100 | 521 | 250 | 2500 |
| Data hold on the bus, minimum | 0 | 21 | 0 | 21 |
| Data or ACK valid, maximum | 900 | 833 | 3450 | 2250 |

The peer can change SDA one clock after SCL falls. The controller's own
hold is checked separately against 300 ns. Both wires start high and
fall immediately. The five cases per mode use zero delay, five clocks on both,
and the upper delay on SCL alone, SDA alone or both. At 48 MHz the
100, 300 and 1,000 ns cases round up to 5, 15 and 48 clocks.
These are digital delays to one threshold. The earlier 240/240 schedule had no
spare high clock. The new 228/252 split gives 204 clocks high after
the slowest modelled rise, **12 clocks (250 ns) to spare**. The
shortest low has 50 ns to spare. Reassemble the file for the new
Standard-mode program. No measurement here establishes analogue rise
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
[b2b9137](https://github.com/Tor1121/mimic/commit/b2b9137) exercises the old paths. All 13 cases failed there, with
the model and Verilog agreeing for 431,089 clocks. With the replacements
and added recovery, pad, SPI and comparison checks, all 21 tests passed.
Replay compared 19 chip instances for 520,193 clocks without a difference.

```sh
make -C verif/replay && (
cd sw &&
PYTHONPATH=../verif/replay:. python3 -m pytest -q -s -p recorder tests/test_lift_limits.py
)
```

## Ten more limits, in priority order

The [front page](../README.md) and [status](../STATUS.md#what-the-chip-does-not-do)
come first. I ranked loss of a valid frame or device ahead of setup
convenience. Next come failed parts of the third round with a reproducible
decoder check, then faults a bench user can hit with ordinary timing
or wiring. The ranking uses the 67 program entries at `4dafa92`. A row
can cover several related observations. Its verdict covers the named
change in the last column. The same column keeps the remaining restrictions
visible. Improving the 48 MHz high time refines an existing result and
does not count again.

| Rank and old limit | Verdict | What changed and what still applies |
| --- | --- | --- |
| 1. Ethernet loses an arrival while replying. The queue and CRC are shared. This can lose the first ping on the board | Lifted here | [ConcurrentEthernet](../sw/mimic/drivers/ethernet.py) at 40 MHz keeps store RX running during TX, with the host appending the outgoing FCS. A full-duplex link and an armed receiver are required. TX accepts 100 bytes before FCS, RX one frame up to 1,518 including FCS. The linked-queue driver still drops the arrival. |
| 2. The host has to read and rearm between two frames, even at the minimum Ethernet gap | Lifted here | [BurstEthernet](../sw/examples/ethernet_duplex.pio) restarts reception without host service. At a 96-bit gap it kept 15 consecutive 64-byte frames, including FCS. It reserves 1,023 store words and spends one per byte plus four per frame. Drain complete records, then stop and rearm to reuse the space. No indefinite stream or pair of full-size captures. |
| 3. The DALI lamp has three queries and five commands but no short-address search | Lifted here | [Commissioning](../sw/mimic/drivers/dali.py) finds an unaddressed lamp by binary search on 24 bits, assigns its short address and verifies it. The host supplies time and randomness. Addresses are volatile. Ordinary lighting commands remain a subset. No duplicate-random-address resolution. |
| 4. The 1-Wire device cannot join a conditional search | Lifted here | [Discovery](../sw/examples/onewire_discovery.pio) with three machines answers EC only when the host enables the alarm. F0 still works with the alarm off. Two machines alone answer READ ROM. Discovery has no device-specific function commands or overdrive. [Separate programs](protocols.md#further-device-trials) handle scratchpad and register commands at standard speed. |
| 5. A nonzero remote DLC or a data DLC above eight can lose the following CAN frame | Lifted here | [Full DLC mode](../sw/examples/can_dlc.pio) handles all 16 codes for 11-bit Classical CAN. Remote requests carry no data. Codes 8 through 15 on data frames carry eight bytes. Four machines and IRQ 3 are needed. The mixed-ID and error profiles retain their limits. No CAN FD. |
| 6. At 40 MHz the original I2C controller falls short at the nominal rates, including control timings without the driver extension | Lifted here | [I2C40](../sw/mimic/drivers/i2c.py) uses 25 ticks. At 400 kbit/s, 52 clocks low and 48 high leave **zero spare low clocks**. At 100 kbit/s, 192 low and 208 high leave eight spare high clocks after a 1 µs rise. Same single-controller and host limits as I2C48. |
| 7. The I2C stand-in answers only known prefixes. Writes never change answers | Lifted here | [Register mode](../sw/mimic/drivers/i2c_clone.py) seeds a 256-byte image from learned one-byte keys. Writes and reads advance the pointer through FF back to 00. The host can change the image. Unknown bytes start at FF. No automatic sensor behaviour or busy cycle. The four-byte queue and service requirement remain. |
| 8. Third-round caliper distances disagreed and the display decoder read 9 as q | Lifted here | [Alternate readouts](../sw/mimic/drivers/heldout_formats.py) produce signed distances and all ten digits for the pinned decoders. The caliper sends separate sign-magnitude words, rounded to 0.01 mm or 0.0005 inch. The display can close the bottom of 9. The original formats and scores stand. The unrelated LFAST header source and six-versus-seven cJTAG disagreement in this grouped entry remain unresolved. |
| 9. The two-machine 1-Wire command loop needs 2 µs of recovery after zero | Lifted here | [Fast recovery](../sw/mimic/drivers/onewire_device.py) accepts a 1 µs high followed by a 1 µs low, including the first read after the command. The original two-microsecond tick path remains available. Timing assumes a digital pull-up. |
| 10. The FIFO analyser needs adjacent pins and a single trigger input | Lifted here | [PadAnalyser](../sw/mimic/drivers/logic_analyser.py) returns selected pads in caller order and waits for a masked pattern on pads 0–15. It reserves PIN_MATCH. At one sample per clock the first sample follows the match by two clocks. Depth depends on the full span. No pretrigger history in this mode. |

### Loading and checking the new paths

- For Ethernet use [ethernet_tx.pio](../sw/examples/ethernet_tx.pio)
  for both `relay` and `ethernet_tx_fcs`. Use `ethernet_store_rx.pio` for
  the ping driver's single capture or `ethernet_duplex.pio` for bursts.
  `DuplexEthernet` remains an alias for `ConcurrentEthernet`.
  Call `listen()` before `send()`.
  `poll_raw()` returns bytes including FCS and a validity flag. A full
  burst buffer raises `OverflowError` after complete records have been
  read. The machine checks RX CRC. Polling must leave bus slots for
  the stream even while TX drains.
- On the DALI gear call `lamp.enable_search(clock_ms, random24)` and
  keep polling. Start unaddressed with `address=None`. On the controller
  call `commission_one(free_address, delay_ms)` on a quiet bus. INITIALISE
  and RANDOMISE each need two copies within 100 ms. The search window
  expires after 15 minutes. Host reply timing still matters.
- For 1-Wire supply `onewire_discovery.pio` and the table from
  `onewire_search.programs()` to `OneWireDevice` with `fast_recovery=True`.
  Add `search=True` for search. Call `set_alarm(True)` or
  `set_alarm(False)` only between transactions. Presence starts after
  32 ticks from the detected rise and lasts 64 µs.
- For CAN combine `can.pio` and `can_dlc.pio`, select
  `CanNode(..., full_dlc=True)` and request e.g.
  `node.send(0x123, rtr=True, dlc=8)`. Poll returns tuples of identifier,
  data, remote flag and raw DLC. The node still needs room for the next
  frame in its four-word receive queue.
- For I2C use the same table as above with `I2C40` on a 40 MHz board.
  Both modes were checked over 108 data and ACK slots with immediate
  rises and with the respective upper delay on either or both wires.
  Use `I2CClone(..., registers=True)` for a writable image. The default
  still replays the learned exchanges.
- For the [third-round variants](held-out-3.md) assemble
  [readouts.pio](../sw/examples/readouts.pio). `start_display` uses
  32 store entries. `CaliperTx.send` takes counts of 1/20,480 inch.
  The receiver must sample on the rising clock. This changes both
  format and edge from the archived scale. These checks leave the
  round's evidence intact.
- For sparse capture, `la = PadAnalyser(host, [11, 0, 4])` puts pad 11
  in bit zero. `la.arm({9: 1, 7: 1})` waits for both inputs high.
  Read after `la.done()` or call `la.stop()` to free the match unit.

[The second batch](../sw/tests/test_board_limits.py) first ran on the
old drivers in [4a127f0](https://github.com/Tor1121/mimic/commit/4a127f0). All 15 cases failed, with agreement over
247,846 clocks. [The separate margin test](../sw/tests/test_i2c_margin.py)
first failed in [914c47b](https://github.com/Tor1121/mimic/commit/914c47b) at exactly 4,000 ns, with 58,868 clocks
identical. With the replacements, all **65 tests** across those two
files passed. Model and Verilog agreed on 65 chip instances over
**1,528,466 clocks**. The checks cover pads, decoded results, bad
checksums, counterexamples to the old timings and recovery. With
`sigrok-cli` installed, set `SIGROKDECODE_DIR` to the decoders directory
of libsigrokdecode `71f451443029322d57376214c330b518efd84f88` for the
additional third-round checks. Run from `sw/` after building replay.

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=../verif/replay:. python3 -m pytest -q -p recorder tests/test_board_limits.py tests/test_i2c_margin.py
```

## Third batch in priority order

These ten rows come from the 57 program or host proposals at `f7b50c5`.
The first three address silent failures in the controllers, keyboard
and CAN node on [the status page](../STATUS.md). Next comes the
[held-out Z80 port](held-out-2.md). Its original pin count still limits
the address bus. The rest address short queues, missing register
operations and card formats on a first board. As above, each verdict
covers the specific change in the row. The last column states what
can still fail.

| Rank and old limit | Verdict | What to use and what remains |
| --- | --- | --- |
| 1. A NACK on the final I2C write byte went unnoticed | Lifted here | All three controller drivers return −1 on a final write NACK. A final read NACK still ends a successful read. START and STOP still assume no intervening stretch. No multi-controller arbitration. |
| 2. A short USB keypress could vanish behind an unread report | Lifted here | At full speed `Keyboard.poll` retains 16 sampled changes in order behind IN 1. On overflow it counts drops and keeps the newest state. A pulse between host samples remains invisible. Eight-byte reports, host CRC, no lost-ACK retry, boot protocol or LED output. |
| 3. CAN error signalling required manual retries after a missing ACK | Lifted here | `ErrorNode.send(..., retries=n)` retries the same words through `poll()` up to n times while error-active. Default zero. Arbitration loss and other faults still require host action. One outstanding frame. Poll between frames and allow eight idle bits after servicing a stuff error. |
| 4. Z80 RAM could drive the previous byte and expose only 32 bytes | Lifted here | `Z80Ram(..., banked=True)` maps one of up to 32 writable 32-byte banks. It drives only the requested byte from clock ten. Change banks only with the CPU disconnected. Five address pins still select 32 bytes at once. The original nine-clock profile drives early. Paired TX already fits the separate 17-bit cycle. |
| 5. The mode 0 SPI target queued four replies | Lifted here | `SpiTarget.buffer(replies, count)` moved 512 bytes each way without service at 16 chip clocks per bit. No extra machine. MISO release is still delayed. Leave CS high for 24 clocks with the default watchdog. Empty replies still give FF. |
| 6. The default I2C target lost the fifth write and had four queued replies | Lifted here | `I2CTarget.buffer(replies, count)` kept 24 writes and supplied 24 reads at 400 kbit/s without service. Excess writes can still be acknowledged. Empty reads still give FF without stretching. The four-byte default and `stretch=True` remain available. |
| 7. The passive I2C listener overran while the host was busy | Lifted here | `I2CListener.buffer()` reserves 1,023 events, one per START or byte with ACK. The 1 MHz capture matched the decoded wires. No STOP records. The active stand-in still stretches only reads and needs service between writes, about 20 bit times. |
| 8. The Modbus RTU device handled only functions 3 and 6 | Lifted here | Function 16 writes 1–123 holding registers after checking length and range. Function 22 masks one register. Bad CRCs leave the table untouched. Other functions still get exception 1. Provide RS-485 direction separately. |
| 9. MDIO supported only Clause 22 and drove high | Lifted here | `read45` and `write45` send an address frame and one data frame at 1 MHz. `open_drain=True` sinks lows and releases highs, including preamble, with a pull-up. Default push-pull. Station only, full preamble, no post-increment. |
| 10. Wiegand TX stopped at 32 bits and the card helper expected 26 | Lifted here | `send_card(..., bits=34)` and a 34-bit controller use two 16-bit fields with even then odd parity. RX joins two 17-bit words and rejects either bad parity bit. Select 26 or 34 ahead of time. Raw messages can have 1–32 or 34 bits. The nine-word sender preserves the next length after a full 32-bit word. No automatic framing or recovery from missing pulses. |

### Buffering a transaction

For the SPI or I2C target, call `buffer(replies, count)` while idle
with empty queues. The [capture driver](../sw/mimic/drivers/_capture.py)
uses store words 0 through `count - 1` for incoming bytes, then one word
per reply byte. Reserve 1–1,023 incoming words. This driver puts both buffers in one [store half](registers.md#two-halves), so their sum must fit 1,024 words.
Give both streams exclusive access and leave the host bus idle while
the controller clocks the transfer. After deselection or STOP, call
`received()` once. It discards unused replies and raises `OverflowError`
on excess input or RX stall. A slow host cannot prevent a controller
from sending too much. Arm again for the next transaction.

For a passive I2C trace use `listener.buffer(count)` with no replies
and `listener.read()` after STOP. An overrun raises `Overrun`. The
capture is finite and does not wrap.

### Replaying the third batch

[The regression file](../sw/tests/test_limit_extensions.py) first ran at
[84718c3](https://github.com/Tor1121/mimic/commit/84718c3) against the old drivers. All ten tests failed while the model
and Verilog agreed over 136,248 clocks. With the I2C controller moved
off chip to leave the store bus free, the four-byte target still lost
the fifth byte at [182dfb6](https://github.com/Tor1121/mimic/commit/182dfb6) (85,752 matching clocks). The new tests
select the optional paths and check the original wire expectations,
malformed traffic, overflow and recovery. All 35 cases passed on 36
chip instances over **1,194,734 matching clocks**.

From the repository root, with [the software prerequisites](check-it-yourself.md)
and `PIO_EXAMPLES` set, run

```sh
make -C verif/replay && (
cd sw &&
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=../verif/replay:. python3 -m pytest -q -p recorder tests/test_limit_extensions.py
)
```

## Remaining protocol limits

### I2C, 1-Wire and slow buses

See [protocols](protocols.md), [program faults](program-faults.md),
[the pad survey](../flow/reports/open-drain-2026-12-15.md) and
[the driver experiments](codex-experiment.md).

| Stated limit | Verdict | What it would take |
| --- | --- | --- |
| Nonvolatile contents across power loss | Needs hardware | The store is SRAM. A host can reload a saved image if it has persistent storage. |
| No 1-Wire overdrive | Could be lifted by a program | Use a faster tick and shorter reset, presence and slot paths. Switch at the overdrive command and budget synchronizer delay against the read strobe at 48 MHz. |
| ST7920 write-only, fixed waits | Could be lifted by a program | With R/W connected to a spare output and DB4–7 on bidirectional pads, release data before reading the busy flag and RAM in two nibbles. A board with R/W tied low needs rewiring. |
| T=0 fixed exchange without speed negotiation or parity retries | Could be lifted by a program | Parse procedure bytes and negotiation on the host, change divider between characters and reserve a retry path on the machine. |
| ADB fixed address 2, register 0 and two bytes. Joybus preloaded poll reply | Could be lifted by a program | Decode commands into a register table, load responses ahead of turnaround and implement writes or controller state updates. |
| SENT one data byte and checksum, servo demo eight intervals, S.BUS fixed footer, LCD status only | Could be lifted by a program | Extend the host frame builders and parsers, stream longer pulse trains, select the footer variant and keep a display memory image. |
| SDA2506 controller drives ones, memory image has no partial read or bulk erase | Could be lifted by a program | Send sink enables on D. Stop reads on deselect and walk the addressed store for total erase. The later memory already performs individual writes and erases. |

### Ethernet

The [original notes](eth-rx-notes.md#what-it-does-not-do) describe the
queue path. The [drivers](../sw/mimic/drivers/ethernet.py) distinguish
the linked queues from store capture. Sending a reply, rearming and
buffering another whole frame are separate requirements.

| Stated limit | Verdict | What it would take |
| --- | --- | --- |
| Receiver clock with 48 MHz USB | Selectable | Configure MRX_CLOCK before enabling reception. Recheck program timing, machine allocation and shared resources before combining workloads. |
| 100 bytes in before FCS, 144 out or 104 out while listening | Could be lifted by a program | Use the store for RX or TX. Store RX already captures 1,518 bytes including FCS. Keep the small queue for the other direction and budget shared resources. |
| No address filtering or collision handling | Could be lifted by a program | Reject unwanted destinations during header capture. For half duplex monitor receive activity while driving, abort, jam and schedule randomized retries. The interface must expose collision information. |
| Empty TX queue mid-frame corrupts the frame and leaves drive asserted | Could be lifted by a program | The driver already prequeues. Add a bounded stall exit that releases the pins and restores link pulses. |
| Two full 1,518-byte captures resident together | Selectable | The store has two halves of 2,048 bytes. After the first frame the host selects the other half with STORE_BANK and arms the receiver again. A frame that arrives in between is missed. [Tested on the model](../sw/tests/test_store_banks.py). Indefinite reception above host bandwidth still needs a faster way out. |
| Long or noisy cable, isolation and true line levels | Needs hardware | Use suitable magnetics and a line interface. One short cable and one adapter on the FPGA establish no wider electrical margin. |

### USB

When D+ and D− change together on the cable, the chip may see one
change a clock before the other. For that one clock both can read low.
The stock program can mistake this for the end of a packet, lose its
place and give no reply. A retry at the same split can fail again.

The [registered input option](../verif/usb_registered/README.md) uses
a third, grounded pad. It is off by default. Both speeds passed the
fixed-mask enumeration sweep. With [independent delays on each edge](../verif/usb_registered/README.md#random-delays-and-setup-retries),
a late D+ transition can change the address the receiver reads in a
full-speed SETUP. Keep host retries enabled. One repeat recovered each
observed miss. A separate test still lost control IN at address 126
and interrupt IN at 125 and 126. A host chooses
the address. Do not rely on this option for arbitrary hosts. It adds
no ACK retry to the keyboard. The earlier reply bounds cover the
programs used for those measurements.

See the [device notes](usb-notes.md), [current options](architecture.md#what-remains-untested-or-limited),
[program experiments](codex-experiment.md), [reply proof](../flow/reports/usb-reply-deadline.md)
and [receiver follow-up](../flow/reports/program-deadlines-2026-12-17.md#follow-up-on-the-full-speed-receiver).

| Stated limit | Verdict | What it would take |
| --- | --- | --- |
| Low-speed device has only control endpoint zero, five switches and five lights. No low-speed keyboard | Could be lifted by a program | Move the second complete token comparison and report lookup into the handshake machine as at full speed. Rebudget the worst 6.5-bit reply and keep NAK available on both endpoints. Change the host request handlers to expose other pins. |
| Eight-byte control packets, no host-to-device data stage, unsupported requests stall | Could be lifted by a program | Buffer and assemble OUT packets, check length and toggles, handle duplicates and the status IN. Larger legal full-speed packets require streaming or new packing. Eight is the low-speed control limit. |
| Only IN retries in the full-speed retry profile, prior profile ignores missing ACK, final completion requires polling | Could be lifted by a program | Persist each transfer until a valid handshake, reject duplicate OUT data without applying it twice and poll completion even for the final packet. Preserve old and new address state until status succeeds. |
| Retry and interrupt IN compete for the handshake machine, its FIFO, IRQ5 and watchdog. Interrupt mode ignores both ACKs | Could be lifted by a program | Try moving replay data to the store and ACK detection to the receive path. Prequeue both answers, retain per-endpoint toggles and retest every busy path. Fit in the four machines remains open. |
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
| No CAN FD | Could be lifted by a program | Explore a reduced-rate profile with a separate FD parser, larger store-backed payloads, switched bit timing, stuff count, fixed stuffing and CRC-17/21. There is no demonstrated fit or full-rate claim. |
| Physical FD rates beyond the clock budget, slow transceiver or long bus beyond the early arbitration sample | Needs hardware | No program recovers a signal before it propagates. Use suitable transceivers and a shorter bus, or reduce the rate. The original arbiter budgets three eighths of a bit. |
| No receive filtering, four RX words, one long frame or two short, loss during host delay | Could be lifted by a program | Compare identifiers before committing payloads, keep acknowledging valid traffic and stream accepted frames to a bounded queue. |
| Start can lag by a tick. ACK can begin three clocks early at 250 kbit/s. Overlap alone does not guarantee the sample point | Could be lifted by a program | Recheck RXD immediately before start, resynchronize to edges, retime the ACK for a specified phase range and sweep divider phases. For the proved 75–87.5% window the delimiter sample must be within the last 2.5 receiver ticks. |
| Exact edge placement for arbitrary unknown phase or delay | Needs hardware | A clocked pad has a finite timing grid. Phase capture or a separate timing interface would be needed for tighter guarantees. |
| Incomplete prolonged and overlapping flag counts, overload frames, passive transmit suspension | Could be lifted by a program | Count actual dominant runs and delimiters, recognize overload during intermission, update the host counters and gate TX on eight extra recessive bits when passive. |
| Post-arbitration recessive-to-dominant mismatch can look like arbitration loss. Last transmitted EOF bit unchecked | Could be lifted by a program | Mark the arbitration boundary, compare TX against sampled RX through the seventh EOF bit and distinguish ACK, arbitration and bit errors. Recheck the flag deadline. |

### SPI, debug and capture

See [the programmable SPI target](../flow/reports/spi-target-deadline.md),
[protocols](protocols.md#what-is-missing), [driver experiments](codex-experiment.md)
and [the analyser](logic-analyser.md#what-it-cannot-do).

| Stated limit | Verdict | What it would take |
| --- | --- | --- |
| Mode 0 target needs 11 clocks to first rise, halves of at least six, 12 rise-to-rise within a byte and 14 across bytes with arbitrary pauses. Allow 16 with the chip's controller | Could be lifted by a program | Preload the first bit, pipeline the next byte or unroll the last bit to remove PULL and counter setup from the critical path. Recheck the AA FF failures with 14 and 15 extra low clocks before rise eight. Extend other modes with phase-specific waits. |
| SWD test target has an ID and two writable words, 16 clocks per half, needs a line reset on unsupported or bad headers | Could be lifted by a program | Extend the request table with WAIT, FAULT, partial-transfer recovery, switching and a store-backed access port. Predecode the header to shorten turnaround. |
| Real processor memory or debug access without a physical connection | Needs hardware | A simulated register bank cannot create an internal processor debug port. |
| Serial JTAG TAP subset, three machines, fixed TCK pad 3, 24 clocks per half, TMS and TDI stable through high, no TRST | Could be lifted by a program | Relocate WAIT and pin windows, sample on the edge and add a reset watcher on a spare pad. The store TAP already trades breadth for one machine and an idle host. Add instructions and virtual scan registers through its action table. |
| Actual boundary-scan cells and asynchronous hardware reset | Needs hardware | Software can shift an image but cannot insert cells or an asynchronous reset path into the frozen design. |
| cJTAG fixed reply playback in the round. Later target needs ten clocks per half, keeper, idle host, no multidrop, reconnect or debug port | Could be lifted by a program | The later WAIT and direction side-set follow pauses. Extend the selection state table, rearm on escape and add addressed register service. Budget store use and TDO setup. |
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
| General single-cycle arithmetic, extra register, more than two independent comparators, arbitrary pin truth tables or edge capture | Needs hardware | Each of the two registered matches costs an extra clock, and counting edges consumes instructions. Bypass removes synchronization only where input timing permits. |
| Two independent live CRCs at once | Selectable | The chip now has [two bit-serial units](registers.md#two-crc-units) of up to 32 bits. A third live check still needs precomputed or buffered data. |
| Coder stuffing consumes a tick and constrains counting jumps. Manchester overrides NRZI | Needs hardware | Independent simultaneous encoders on one shift path would require more logic. Pre-encode fixed data or assign separate machines instead. |
| No neighboring IRQ blocks or indexed RX FIFO moves. PIO_COMPAT enables sticky and inline outputs with bit 0 and combined MOV operation 3 with bit 1. Forced instruction runs next clock | Needs hardware | Exact binary semantics are fixed. Port individual sources with explicit direction updates, flags, ordinary pulls, two MOVs or a compensated schedule. |
| Faster worst-case clock, routing capacity and pad timing margin | Needs hardware | These depend on cells, wires, process, voltage and temperature. A typical-corner estimate cannot raise the 48 MHz target. |
| 16 output signals, eight releasable. Dedicated outputs start low and cannot float. Inputs cannot take 5 V | Needs hardware | Choose a bidirectional pad and pull-up where possible. Otherwise use isolation, inversion, latching or level translation outside the chip. Software cannot run before reset releases. |
| Multiple writers can contend and pin assignment checks are static | Could be lifted by a program | Reserve complete coder pairs, direction and side-set windows, IRQ and host lanes. Stop writers before remapping and recheck every owner. Hardware enforcement would need an interlock. |
| 2,048 × 16 volatile store, unknown power-up data, reset retains contents. One port, one stream each way, one lookup in flight | Needs hardware | More capacity, automatic reset clearing, byte write strobes, simultaneous clients or independent lookup FIFOs need hardware. Initialize explicitly and schedule access. |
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
| Full 29-line Z80 interface | Needs hardware | Use address latches or expand the pin count. Banking cannot expose all signals simultaneously. |
| PDI device subset, two address bytes with ten used bits, single-byte LDS/STS, valid stops assumed, no BREAK or stalled-clock recovery | Could be lifted by a program | The newer RAM already runs at 4 MHz with parity checks. Page in other opcodes, validate stops and reset on a long break or timeout. Stream bulk replies as in the wide TX test. |
| DCF77 finite 102-minute playback, fixed standard time in 2000–2099, no leap seconds or drift correction | Could be lifted by a program | The calendar table walker already removes refill. Add century, zone and leap-event tables and periodic host calibration against an external reference. |
| FlexRay single sample and bounded drift range, no five-sample vote at 10 Mbit/s | Needs hardware | At 48 MHz there are fewer than five machine samples per bit. Use a faster sampler for a true vote at that rate. The two channels could each use one of the two CRC units. That pair has not been tried. |
| Maple RX does not classify start pulse counts, checksum checked by host, no light-gun sequence | Could be lifted by a program | Count B pulses while A is low, dispatch reset or special patterns from documented counts, and keep the XOR in the host or a helper. |
| IEEE 488 control pads 8–15 and VPW TX pad 14 cannot release | Needs hardware | Keep external bus drivers and sense feedback. Moving a single signal to pads 0–7 costs a different pin assignment and cannot make dedicated outputs float. |
| cJTAG TMSC and both PDI roles drive ones | Could be lifted by a program | On a compatible pulled-up link use direction bits for lows through idle and turnaround. Check timing against actual rise delay. A keeper alone cannot supply the pull-up. |
| PJDL pulses on a pulled-down wire, USB PD BMC on CC | Needs hardware | Keep the matching electrical interface. A sink-only pad cannot source the PJDL high or reproduce both CC drive levels. |
| Active highs on LIN, DALI and CAN transceiver inputs | Could be lifted by a program | Where compatible pull-ups are present, recode logic-side lows as enables, including the LIN node UART. Retain the physical transceivers. A recessive high at TXD is expected. |
| CEC, PJDL and VPW fill one program, VPW host swaps roles | Could be lifted by a program | Keep time-critical loops resident, page at interframe gaps, or split arbitration, retries and answer handling across machines. |
| EM4305 predetermined read, Microwire lacks erase and bulk commands, SLE 4432 subset without 4442 verification, SWIM target no entry or local image | Could be lifted by a program | Dispatch command pages to a store image, walk ranges for erase, check the card code and counter before writes, and detect the SWIM entry sequence before enabling local service. |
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
  were made for these changes.
