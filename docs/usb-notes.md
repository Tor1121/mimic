# Working notes: a low-speed USB device on Mimic

> **[E1 rehearsal](adopting-e1.md) · Do not merge.** Examples assume reset settings unless stated otherwise. Earlier build and board results belong to their recorded revisions. [E1 physical record](adopting-e1.md#physical-record).

> **Read this first.** This page is a lab notebook, not an explanation:
> notes kept while the USB device was being worked out, most recent first
> after the summary, with the versions that failed left in. For the
> explained version read [architecture.md](architecture.md), section 7
> (why each unit exists and what it costs), and
> [registers.md](registers.md) (how to use them). To see the device
> working, run the second demonstration of [demo.md](demo.md). Where a
> section below says "model only" or "not written yet", it describes the
> state on the day it was written.

## What is settled

- **CRC unit**: built (RTL, verified). Tokens use set A (CRC5, residue
  0x0C), data packets set B (CRC16, residue 0x800D), both start with ones
  and are sent inverted.
- **EDGESYNC** (model only): the divider restarts half a period before its
  next tick when the first IN pin changes. A two-tick-a-bit loop then holds
  a 416-bit stream from 4% fast to 3% slow at 16 clocks a bit
  (`sw/tests/test_edgesync.py`).

## The coder (in the model: `sw/tests/test_coder.py`)

Written as below, with the configuration as plain attributes of the model
(`cod_nrzi`, `cod_stuff`, `cod_idle`) and the lookup tables as `model.lut`,
all behind `model.experimental`; registers come when the form is settled.
Tested: transmit against a reference encoder (stuff bits in place, every bit
two ticks, the loop counter exact, six ones at the very end); receive of a
128-bit stuffed stream with the clock 1% off either way.

- Shared, attached per machine (`EXTCTRL` bit 14). Works on the attached
  machine's one-bit `in pins` and `out pins`.
- One enable, virtual output pin 27 (`COD_EN`), written like the CRC controls
  (SET or side-set, base 24 to 27). While it is 0 the coder's level is the
  idle level (a configuration bit: 0 for low speed seen on D+) and its run
  counter is 0.
- Receive: IN_BASE is D+, IN_BASE + 1 is D-. Decoded bit = (D+ equals the
  coder's level); the level then becomes D+. After six ones the next IN is a
  stuff bit: no shift, no count, no CRC step.
- Transmit: OUT_BASE is D+, OUT_COUNT 2. A one-bit OUT writes {D- , D+} =
  {~level, level} after toggling the level for a 0. After six ones the next
  such OUT sends the stuff bit and leaves the OSR (and the CRC unit) alone.
- While a stuff bit is due (six ones have gone by and the stuff bit has not),
  an attached machine's `jmp x--` or `jmp y--` jumps without counting. In a
  loop of `out pins, 1` and `jmp x-- loop` that is exactly one extra turn,
  also when the six ones were the last bits of the packet. (A first version
  set a flag at the stuff bit and skipped the count after it; that missed
  the stuff bit at the very end, because the loop had already run out.)
- Status pins (inputs): 26 `RXD`, the last decoded data bit; 27 `RXEND`, both
  IN pins were low at the last one-bit IN (end of packet).
- Configuration: NRZI on/off, stuff length (0, 5, 6), stuff on ones only or
  on either level, idle level.

## The lookup tables (in the model, not yet used by a program)

- Two tables to begin with, outputs on pins 28 and 29. Four inputs each, any
  of pins 0 to 27 (so: pads, IRQ flags, CRC and coder status). Two registers
  per table: four 5-bit selects, 16-bit table.
- The use that matters: JMP_PIN = 28, and a table over (`RXD`, `RXEND`, IRQ
  flag, IRQ flag). The program picks the condition its `jmp pin` tests by
  setting or clearing flags.

## First receiver that runs (`sw/tests/test_usb_device.py`, `sw/mimic/peers_usb.py`)

`usb_rx_data`, 17 instructions on one machine: waits for the first sync bit,
takes sync and packet identifier (16 bits), switches the CRC unit on, takes
the payload until both lines are low, then raises IRQ flag 0 (CRC16 right)
or 1 (wrong) and pushes what is left in the ISR. Against the test USB host
(`usb_ls.py`: low-speed tokens, data and handshakes, stuffing, end of
packet, any bit time) it receives DATA0 with a GET_DESCRIPTOR request, a
payload full of stuff bits and a zero-length packet, with the USB host's clock
from 0.25% fast to 1% slow, and calls a packet with any one flipped bit bad.

What it took, beyond the plan above:

- A bit time with both lines low is dropped by the coder like a stuff bit
  (no shift, no CRC step); otherwise the first bit time of the end of packet
  goes into the CRC.
- One lookup table as JMP_PIN, over (`RXEND`, `CRC_OK`, IRQ flag 4): flag
  clear, it reads "the packet goes on"; flag set, "the CRC was right". The
  program sets the flag between the two uses.
- The rhythm is strict: one instruction per tick, IN on every other one. A
  counted loop that falls through uses the tick after its last IN, so the
  header loop takes fifteen bits and the sixteenth IN stands by itself,
  leaving the next tick free for `set pins`.

Not there yet: telling tokens from data (the tree on the identifier's
bits), the address, CRC5 for tokens, and anything that answers.

## Where it stands (Dec 5): a whole control transfer runs in the model

`sw/tests/test_usb_device.py` (39 tests), USB host in `sw/mimic/peers_usb.py`, on
one pair of wires with the device's own pad drivers. Four machines, 82
instructions, no lookup table:

| Machine | Program | What it does |
| --- | --- | --- |
| 0 | `usb_token`, 13 | Shifts every packet through its ISR without autopush, so at each end of packet the ISR holds the last 32 bits; a token is exactly 32 bits. Compares with two constants (SETUP and OUT to this address, CRC5 included) in Y and OSR, which change places after a miss on Y. On a match pushes the token; its RX FIFO feeds machine 1's TX FIFO through the FIFO link |
| 1 | `usb_data`, 24 | Listens to the start of every packet. Fourteen bits in it looks (MOV STATUS) whether machine 0 has handed it a token. If so the packet is that token's data: the rest goes through the CRC unit into the RX FIFO. `wait 1 gpio 24` (CRC_OK) is the verdict and the stall watchdog its "else". Good: IRQ flag 0, and the token is pushed after the data, which ends the packet for the host and says SETUP or OUT. If not: spins on "the line is driven" to the end of the packet |
| 2 | `usb_in`, 32 | Compares like machine 0, with the IN token. Nothing ready: IRQ flags 1 and 0 (a NAK from machine 3). A packet ready (first word in the OSR and the rest in the TX FIFO, so a packet half written over SPI is never sent): sends sync, identifier, payload, CRC16 from the unit, end of packet. Four ticks a bit |
| 3 | `usb_hs`, 13 | On flag 0 sends sync and ACK (or NAK if flag 1 is set), both lines low for two bit times, idle, release |

Tested: SETUP with a GET_DESCRIPTOR request and with a payload full of
stuff bits, USB host clock 0.25% fast to 1% slow; OUT with an empty packet;
tokens for another address, endpoint (ignored); data damaged in five places
(no answer, no token after the words); requests back to back with a bad one
first and a USB host handshake in between; IN answered by NAK, by data packets
of 0, 1, 4 and 8 bytes (stuff bits in payload and CRC), NAK-data-NAK in a
row; a packet arriving from the host one word per IN (NAK until complete);
and one whole transfer: SETUP, ACK, IN/NAK twice, IN/DATA1, USB host ACK,
OUT with empty packet, ACK. Every answer starts 2 to 6.5 bit times after
the USB host's end of packet.

What made it fit (each replaced something longer or something that broke):

- **Compare, do not decode.** A tree on the identifier's bits, then address,
  then CRC5, came to about sixty instructions. One comparison of the whole
  32-bit token does all three; the constant contains the CRC5.
- **Start again at every end of packet.** Counting header bits from the
  start of a packet runs on into the next one after a short packet (a
  handshake is 16 bits). Shifting until the line goes low has no count to
  get out of step.
- **Coder state per machine.** A shared coder needs every listener to take
  each bit on the same clock; machine 2 runs at four ticks a bit and the
  others at two. With the level and the run count in each machine there is
  nothing to share, and no enable: the receiving side starts afresh while
  both of the machine's IN pins are low, the sending side while the chip is
  not driving its first OUT pin.
- **The FIFO link as the hand-over.** Arming the data machine with an IRQ
  flag made its idle state a stalled WAIT, which the watchdog cannot tell
  from a failed verdict. Handing the token over through the link costs
  nothing, and the token then reaches the host behind its data.
- **The watchdog's vector is the idle wait itself**, so firing while idle
  changes nothing; foreign packets are skipped by spinning (`jmp pin`), not
  by a WAIT the watchdog would cut short.
- **Two tests for "a packet is ready".** Autopull takes the first word out
  of the FIFO as soon as it is written. OSR not empty, and MOV STATUS with N
  set by the host to the number of words that follow.

What it asks of the hardware (all of it is in the RTL since Dec 5, and `experimental` is gone):

- **EDGESYNC**, ignored while the pad is driven by the chip. **In the RTL
  since Dec 5** (and out of `experimental`).
- **Coder, per machine** (`EXTCTRL` bit 14): one-bit `in pins` decoded
  (NRZI, stuff bits dropped, nothing shifted while both IN pins are low),
  one-bit `out pins` coded onto a pin pair with stuff bits inserted. State:
  a level and a 3-bit run count for each direction. Global settings: NRZI
  on/off, stuff length, idle level.
- **The counting jump** that does not count while a stuff bit is due.
- **Input pin 27:** "the pair is driven" (not both low), for one pair of
  pads set by the host.
- **CRC unit:** it belongs to the machine that switched it on (only its
  shifts step it, only it changes the controls). **In the RTL since Dec 5.**
- Already in the chip and used as they are: the FIFO link, the stall
  watchdog, MOV STATUS.

Since then (same day): the host library, the RTL, lockstep and the cost in
area are done (`docs/architecture.md`, section 7), and so are bus reset,
SET_ADDRESS and a whole enumeration against a modelled USB host
(`usb_device.Control`; the four faults that turned up are listed there).

Not done: OUT data that is not a multiple of four bytes (the last partial
word is not pushed); STALL (done later, below);
sending again after a missing ACK; a second endpoint. ("The hub case, a
shortened sync" stood here until Dec 6. A hub may drop bits of the sync
pattern at high speed only; see the last part of these notes.)

The packet that outlives its transfer: closed later the same day with a
small addition to the chip, `SMx_EXTCTRL.STATIRQ` (STATUS is all-ones also
while a chosen IRQ flag is up). Machine 0 raises the flag at every token
for the device; machine 2's existing readiness test then says no. The same
option gave STALL. A lookup table on the pins was looked at for this and
would have cost three more instructions in `usb_in`, which has none to
spare. `docs/architecture.md`, section 7.

## December 6: a line that is as bad as USB allows

The tables above, the instruction counts and "four ticks a bit" describe
the programs as they were on December 5. This part is what changed and
why; the plain-language version is in `docs/architecture.md`, section 7,
"How much a real line may wobble".

**What the specification allows** (USB 2.0, low speed, bit time 667 ns;
tables 7-10 and 7-11): an edge up to 75 ns from where the edge before it
puts it (what a device's receiver must take, T_DJR1); the SE0 of the end of
packet up to 100 ns late at the source (T_LDEOP) and up to 200 ns more
through a hub (T_LEOPD), so the last bit up to 300 ns long; the first bit
of a packet up to 60 ns wide or narrow after a hub (T_LSOP). The USB host's
model (`peers_usb.Host`) got `first_bit`, `last_bit` and `jitter` for
these, in clocks of 42 ns.

**What turned up.** Enumeration failed with the last bit 5 clocks long
(208 ns), and with jitter of one clock (edges up to 83 ns from where the
one before puts them: 10 or 11 of 12 transfers).

1. *The tick on the edge.* `EDGESYNC` puts the divider half a tick before
   its next tick when the first IN pin changes. A tick that falls on the
   same clock as the change still happens, and its instruction sees the new
   level. `wait 1 pin 0` then ends on that tick instead of on the next, and
   the program is one tick early from there on: `in pins` a quarter into
   each bit, `jmp pin` (both lines low?) seven eighths into it. Chance per
   packet: one clock in the eight of a tick. The coder already drops a bit
   taken while both lines are low, which is what makes a stretched last bit
   harmless in the intended phase (the second look comes while the lines
   are low); in the early phase the second look comes 6 clocks after the
   nominal end of the bit and takes a bit too many if the stretch is 5
   clocks or more.

   Fix, in each of the three receivers: `wait 1 pin 0`, `in pins, 1` (the
   first bit; high in either phase), `wait 0 pin 0` (cannot end before the
   tick after the second bit's edge), then the loop. Two instructions.

2. *Half a tick is the margin.* An edge more than half a tick early or late
   costs or adds a tick. Two ticks a bit: 4 clocks, 167 ns. Four ticks a
   bit (machine 2): 2 clocks, 83 ns, and the edge is only seen to the
   nearest clock. So machine 2 had to come down to two ticks a bit, which
   meant sending with one spare instruction per bit:

   - the first word is now the count in the low half and sync and
     identifier in the high half, so `out x, 16` comes before the first bit
     instead of in the middle of the sixteenth;
   - Y counts the header and the check and is restored from the ISR;
   - an empty packet jumps, after its fifteenth bit, to the two
     instructions that send "the last bit before the check" (`out pins, 1
     side 0b101`, `set y, 15 side 0b111`). For a packet with data they send
     the last data bit, for an empty one the sixteenth header bit. The CRC
     control that the first of them raises is not yet seen by its own OUT,
     so the header bit is not counted.

   31 instructions (32 before, with the two new ones at the start).

3. *Answer times.* At two ticks a bit machine 2's decision takes twice as
   long, and STALL or a NAK with a packet held back came to 6.0 bit times
   in some phases. Machine 3 only sends, so it now runs at four ticks a
   bit: seven or eight instructions between the request and the first bit
   take 2 bit times instead of 4. The ACK branch moved out of line (after
   the wrap) so that NAK and STALL fall straight through. ACK is now asked
   for with two flags (machine 1 raises 1, then 0) and NAK with one
   (machine 2 raises 0), where it was the other way round: machine 2 is the
   one short of time. ACK 2.4 to 2.8, data 2.9 to 3.5, NAK 3.0 to 3.8,
   STALL 3.3 to 4.0, NAK with a packet held 4.0 to 4.8 bit times, over the
   USB host's clock 1% slow to 0.5% fast and every phase of machine 3's ticks.
   (The upper ends were a fault of the test bench; see below.)

**After.** Last bit: passes to 11 clocks long (458 ns). Jitter: passes at
1.5 clocks (125 ns between neighbouring edges), fails at 1.75. First bit:
passes 2 clocks either way, fails at 3 (the first `in` then meets the
second bit, or the second wait meets a tick). All three at the allowed
limits together, six seeds each way: 48 of 48 enumerations complete.

**Looked at and left.** Making an edge swallow the tick that falls on it,
in the chip. It would remove cause 1 at its root and save the two
instructions, but it is a change to the divider of every machine a week
after the last one, and the programs can do it themselves.

**Also changed.** `UsbDevice.reset_seen()` reads the pins a second time
when two calls in a row found both lines low. On a real bus two calls can
each land on the end of a packet or on a keep-alive (both lines low for
two bit times, once a millisecond); the second read comes tens of
microseconds after the first over SPI, and only a reset lasts that long.

**Later the same day: time scales.** The tests' driver looked every 64 to
2,400 clocks and the USB host's model waited 200 bit times where a real one
waits 15,000. With the driver looking every 24,000 clocks (1 ms; also 2.3
and 4.1 ms), 10 ms resets and recovery, IN retried once a frame and
keep-alives (`Host(frame=1500)`), the enumeration failed at the fifth
request, always.

- *Machine 1's RX FIFO.* The OUT that ends a request (one word of sync,
  identifier and CRC, then the token) and the SETUP of the next (three
  words, then the token) are six words when the driver has not read the
  first before the second arrives; the FIFO holds four. The fifth stalled
  `in pins` in the payload, the CRC failed, no ACK. Now the ISR is emptied
  after the identifier (`mov isr, null side 0b101`: the CRC controls moved
  from SET pins to an optional side-set, so that emptying the ISR and
  switching the CRC on share bit 15's spare tick; `set x, 9 side 0` took
  over "CRC off" at the start of every packet), and the CRC's sixteen bits
  never fill a word. SETUP: two words and the token. OUT with an empty
  packet: the token. Four in all. `UsbDevice.request()` follows. 25
  instructions. The stall watchdog does not count a stall on a full FIFO,
  so a token that has to wait for room (after a packet with a bad CRC, whose
  two words are still there) is pushed when the driver has read.
- *SET_ADDRESS.* `Control` gave both machines the new address when it saw
  the status stage gone, which has to happen before the USB host uses the
  address (2 ms at the earliest). Now machine 0 (SETUP, OUT) gets it when
  the request is read, machine 2 (IN) when the status stage is over or when
  a SETUP arrives at the new address, whichever the driver sees first.
  `set_rx_address`, `set_tx_address`. (That second half was still a race
  against the 2 ms, and the first real computer won it: "December 8,
  evening", at the end. Machine 2 now takes the new address by itself.)
- *The test bench.* `Bus` replayed the start of a fixed line while the
  device was being set up, so the machines were enabled in the middle of a
  token and took the first real packet in whichever phase they happened to
  be in. The answer times measured on fixed lines had three outliers half a
  bit late from this. The line is now idle until the device is set up.

- *An answer before its time.* With the handshake machine at four ticks a
  bit an ACK could start 1.995 bit times after the USB host's packet, when that
  packet's last bit was 3 or 4 clocks long: the end is then still seen at
  the usual tick, but the real end, from which the two bit times count, is
  later. `set pindirs, 3 [5]` (was `[3]`): half a bit more.

Answer times after all of this, on a clean line: ACK 2.9 to 3.3, data 2.9
to 3.0, NAK 3.5 to 3.8, STALL 3.8 to 4.0, NAK with a packet held 4.5 to
4.8 bit times; with the last bit anything from 0 to 458 ns long, 2.4 to
4.5 over whole enumerations. `sw/tests/usb_margins.py` (line, corners,
time, answers) makes every figure in this part.

**And a fault that was older than all of this.** `usb_in` sent the last
payload bit with an OUT of its own, then `set y, 15 side 0b111`, then the
CRC loop. A stuff bit left due by that last bit (the payload ends in six
ones: a last byte of 0xFC and up, among others) was sent by the CRC loop's
first OUT, and nothing uncounted that turn, because the instruction before
it was not a counting jump: fifteen CRC bits went out, not sixteen. Found
when a first CAN transmitter (experiment branch `can`), built the same
way, sent a frame with a CRC one bit short. Now: `set y, 16` in the spare
tick of the sixteenth header bit, and `jmp y-- crc side 0b111` after the
last payload bit (always taken; it counts one, or holds while a stuff bit
is due). The empty packet, whose identifier cannot leave a stuff bit due,
has a tail of its own (`out`, `set y, 15`). The two instructions this cost
came from the readiness test: the first word is now the count in 17 bits
and fifteen bits of sync and identifier, the sixteenth bit leads the second
word, so every packet has a second word and "the TX FIFO holds the rest"
(MOV STATUS) is the whole test; `jmp !osre` went. 32 instructions. NAK and
STALL start half a bit later for it (4.0 to 4.3 and 4.3 to 4.5 bit times),
a NAK with a packet held back half a bit sooner (the same as any NAK now);
`sent()` no longer looks at the OSR (a packet's last word leaves the FIFO
only while it is being sent);
over whole enumerations with the last bit 0 to 458 ns long, 2.4 to 4.9.
The line margins are what they were.

**The reset test was three looks at the pins, and three looks prove
nothing.** `reset_seen()` wanted both lines low at one poll, at the next,
and once more straight after. Through the FPGA wrapper in simulation
(`flow/fpga/de10_standard/sim`, the board's own `usb_demo.py`, every
register access an SPI transaction of 24 bit times) the second and third
look fell on the end of an IN token and the end of the NAK that answers
it, which are 22 to 24 bit times apart; the first on some other end of
packet; and the device took that for a reset in the middle of an
enumeration (`set_address(0)`, no more answers at the address the USB host
had given it). Now: `usb_data` begins with `irq set 4` ("a packet has
ended"; label `ended`, the wrap target and where `skip` jumps to; the
watchdog's vector `idle` is the instruction after it, since the watchdog
fires every sixteen ticks on a quiet bus and must not raise the flag).
`reset_seen()`: one read of the pins, nearly always not low, and done;
else lower flag 4, read the pins, `bus.idle(5 bit times)`, read the pins,
read the flag: reset if low, low, and flag still down. The two looks must
be under a millisecond apart on a real board (or each could land on a
keep-alive with no packet between): SCK of 100 kHz or more. Machine 0
would have been the natural place for the flag (it also sees every
packet) but its path from the end of a packet to the next wait is already
4.25 bit times of the 5 a USB host may leave.

Four programs, 91 instructions: `usb_token` 17, `usb_data` 26, `usb_in` 32,
`usb_hs` 16.

## December 8: why a keyboard does not fit

The question was whether the device could be a USB keyboard, something a
computer shows by typing. It cannot, as programs alone, and the reason is
worth keeping.

**What a keyboard needs.** A second *endpoint* (a second numbered channel
on the same device). The computer goes on using endpoint 0 for requests,
and every 10 ms it also asks endpoint 1 "any keys?" with an IN token. The
device has to answer both kinds of IN token within 6.5 bit times: the one
it has a packet for with that packet, the other with NAK ("nothing now").
Silence is not an answer: a USB host counts an unanswered token as an error.

**Why the four machines cannot do it.**

- The machine that answers IN tokens (`usb_in`, machine 2) recognises a
  token by comparing the last 32 bits received with one constant in Y. It
  has 32 instructions of 32, and its other registers hold the packet
  being sent (OSR), the bits coming in (ISR) and a scratch value (X).
  There is no room for a second constant or a second comparison.
- Machine 0 (`usb_token`) has room for instructions, but its two
  constants (Y and the OSR, which change places) are the SETUP and OUT
  tokens. A third constant has no register to live in, and PIO has no
  instruction that compares part of a word.
- Machine 1 (`usb_data`) sees the start of every packet, but it pushes
  what it shifts in automatically (autopush), which its payload loop
  needs. Shifting in the rest of a token to compare it would put that
  token into the host's queue.
- Machine 3 (`usb_hs`) only sends, at four ticks a bit, and never
  listens.

Moving the comparison of both IN tokens to machine 0 and making machine 2
a pure sender was looked at too, on paper only. By a count of
instructions the decision would take about six more ticks, which would
put the answer near 6 bit times after the packet, where today it is 3:
too close to the limit of 6.5 for a line as bad as USB allows. It was not
built.

**What would work, and what each costs.**

| Way | What it takes | Why not now |
| --- | --- | --- |
| The SPI host swaps which endpoint machine 2 answers | Programs and driver only | Tokens for the other endpoint get silence, not NAK. A USB host may put up with a few such errors; it is not USB, and it would be the first thing a real computer is shown |
| A compare that ignores chosen bits (a mask register for `jmp x!=y`), so one constant matches the IN token of either endpoint | A small change to the Verilog and a new complete build | Hardware is frozen this week; a candidate for the redesign branch |
| No second endpoint: a device a program on the computer talks to through requests on endpoint 0 (read the board's switches, set its LEDs) | Driver only; fully legal USB | Not a keyboard, but it fits today. **The owner chose this one; the next section is what was built** |

## December 8, later: switches and lights on endpoint 0

The third way, built the same day. No change to the chip.

**What the device now does.** Besides the standard requests of an
enumeration it answers two of its own (*vendor requests*, which USB sets
aside for exactly this):

| Request | First byte | Number | What happens |
| --- | --- | --- | --- |
| read | 0xC0 | 1 | Two bytes back: five switches, and the five lights as last set |
| write | 0x40 | 2 | The lights become the low five bits of the request's value field. No data stage |

A program on the computer sends them with a USB library
(`sw/pc/usb_panel.py`, with pyusb). On the DE10-Standard the switches are
`SW0` to `SW4` and the lights `LEDR5` to `LEDR9`.

**Where the switches and lights are, with all four machines busy.** The
USB device takes every state machine, so no program can read a switch or
drive a light. None is needed. The host can read every pad in the `PINS`
register, so a switch is an input pad. And an output pad that no machine
writes drives 0, which its bit in `PAD_OUT_INV` turns into 1, so a light
is an output pad and one register write. (The script already made a 3.3 V
supply for the pull-up resistor this way.)

**Getting Windows to let a program in.** Windows gives a device of an
unknown kind no driver, and without one no program can reach it. A device
can ask for the WinUSB driver that Windows already has, with three small
tables (Microsoft OS descriptors, version 1.0): a string at index 0xEE
that says "MSFT100" and names a request number; and, fetched with that
number, a 40-byte table that says "WINUSB" and a 146-byte one that gives
the device a GUID to be found by. `mimic/drivers/usb_panel.py` has them.
Two details decided whether Windows would ask at all, both from the
[libwdi notes on such devices](https://github.com/pbatard/libwdi/wiki/WCID-Devices):

- Windows asks for string 0xEE only if the device descriptor says USB
  2.0 or later. Ours said 1.1. It now says 2.0, which a low-speed device
  may.
- Windows remembers, by vendor, product and version number, a device that
  once had no such string, and never asks it again. So the version number
  went from 1.00 to 2.00 with the change.

**What was tested** (`sw/tests/test_usb_panel.py`, 37 tests, and the
simulation of the FPGA version):

| Question | Test |
| --- | --- |
| Are the three tables right, byte for byte? | Each against the layout in Microsoft's specification, written out by hand in the test |
| Does a computer that asks as Windows asks get them? | The modelled computer does the whole enumeration, then asks for string 0xEE, takes the request number from it, and fetches both tables head first; 146 bytes in nineteen packets, also on a line as bad as USB allows |
| Switches and lights | Every switch and every light by itself; no other pad moves; lights stay until set again; the pull-up pad is left alone |
| A request nobody knows | STALL, and the next request works |
| The computer's program | `usb_panel.py` itself, with the modelled computer in place of the USB library: follow, read, set, count |
| A slow driver | The script's side looking once a millisecond, as on the Pico |
| On the Verilog | The board's script in the simulation of the FPGA version: enumeration, the three tables, a read, a write, and the board's LEDs showing what was written |

**What the simulated board found: a token that got no answer.** The new
tables are the longest answers the device has given, and in the
simulation of the FPGA version, with the script as slow as it is over
SPI, the computer's question for the second table got no answer at all.
Not a wrong answer and not NAK: silence.

A packet never ends on a 32-bit word, so after each one a few bits of
its last word were left in the sending machine's shift register. The
driver removed them before queueing the next packet by making the machine
execute `out null, 32`, an instruction written into the machine from
outside. Such an instruction runs at once; if that moment is one of the
machine's ticks, it takes the tick, and the machine's own instruction
runs a tick later. Nearly always that is harmless. But if the machine
was in the middle of reading an IN token, it read the rest of the token
half a bit late, took it for somebody else's, and did not answer. A new
test hands over a packet at every clock of a token: with the old driver
about one clock in ten lost the answer.

It had been there since December 5 and no test had hit it, because the
enumeration's answers are short and the modelled computer happened never
to ask at the wrong clock. A real computer repeats a token that gets no
answer, so on a real bus this would have been an occasional retry that
nobody notices, which is the worst kind of fault to find later.

The fix is in the program, not the driver. The sending part now ends
with `out null, 32` itself, at a moment when nothing is being read. That
needed an instruction, and `usb_in` had none to spare (32 of 32). It got
one by changing the order: the sending part now comes first in the
memory and runs on into the listening part, which wraps onto itself, so
the jump that used to lead back from one to the other is gone. One
place is left where the driver still writes an instruction into the
machine: when a computer abandons a transfer whose next packet is
already queued. That is rare, and the worst it can cost is one repeated
token.

**And a second one, rarer.** With the first fixed, the same simulation
lost one more answer in twenty minutes of simulated traffic: the empty
packet that ends a request, sent in two pieces 300 clocks apart. The
machine decides whether a packet is ready by how many words wait in its
FIFO behind the first, which it takes out as soon as it has a tick to do
so. If it looked in the one tick before that, the first word was still
there, counted as the second, and a packet of two words looked whole with
one. The driver now tells the machine "nothing is ready" by itself (a
number of words no FIFO can hold) while it writes the words, and gives
the true number when the last is in. A test puts the first word at each
of 48 clocks around the moment of decision: eight of them lost the
packet before.

**What was not known when this was written.** Whether a real Windows
machine does what the modelled one does, above all for a low-speed
device, and whether the program's use of pyusb works, which no test
reaches. Both were answered the same evening (next part). What stays: a
request that brings data of its own (more than the two bytes of its value
field) is refused, because the driver has no data stage towards the
device.

## December 8, evening: the first real computer

The project's owner wired the FPGA board's two USB pins to a plug and put
the plug into a hub on a Windows laptop. This part is what
happened, in order, because the one fault it found is of a kind no test
here had been built to find.

**The set-up.** The DE10-Standard build at 24 MHz, a Raspberry Pi Pico
running `sw/board/usb_demo.py` over SPI at 1 MHz, the pull-up on chip pad
6 (`attach=6`). The pull-up was three 1 kΩ resistors, two side by side
and one in a row with them, which makes 1.5 kΩ. There were no 33 Ω series
resistors at hand, so D+ and D- went straight to the FPGA's pins.

**First: nothing.** The Pico printed `bus reset` once and then nothing,
and the laptop saw no device. A reset is "both lines low for a long
time", and the driver cannot tell that from a D- line that is simply
never pulled high. Reading the chip's own view of the two pads said so
(`PINS` showed D- low with the pull-up switched on), and the cause was a
connection on the breadboard.

**Then: the same four lines for ever.**

```
bus reset
request 80 06 00 01 00 00 40 00 address 0
bus reset
request 00 05 15 00 00 00 00 00 address 0
request 80 06 00 01 00 00 12 00 address 21
bus reset
request 80 06 00 01 00 00 40 00 address 0
bus reset
request 00 05 16 00 00 00 00 00 address 0
request 80 06 00 01 00 00 12 00 address 22
```

Read as a conversation: the computer asks for the device's description
(`80 06 00 01`, "get descriptor, device"), takes the first packet, resets
the bus, gives the device address 21 (`00 05 15`: 0x15 is 21), and asks
for the description again at address 21. Then it gives up, resets, and
starts over with address 22, then 23, then 24. So everything worked up to
the first question at the new address, and the device had *received* that
question (the Pico printed it). What was missing had to be the answer.

**Why.** Two machines need the address. Machine 0 hears SETUP and OUT
tokens and had its new address in time (it gets it when the request is
read). Machine 2 answers IN tokens, and an IN token is how the computer
collects every answer. Machine 2 has to keep the old address until it has
answered the status stage of SET_ADDRESS, and the driver gave it the new
one when it noticed that this answer had gone out: one round of the
Pico's loop to notice, then seven register writes, with the machine
stopped for most of them. From MicroPython over SPI that comes to a few
milliseconds (an estimate from the loop, not a measurement). USB lets a computer
use the new address 2 ms after the request, and this one was quicker than
the Pico. Its IN
tokens at address 21 met a machine that still listened for address 0, or
was stopped, and a token for somebody else gets no answer at all. A
computer puts up with three unanswered tokens and then abandons the
device.

The earlier fix of this request (two parts up) had seen the 2 ms and
dealt with half of it.

**Why no test had shown it.** The tests' "slow driver" looked at the
chip only once a millisecond, and its computer used the new address after
2 ms, the soonest USB allows. But each of its register accesses took no
time (40 clocks in one test). On the Pico one takes about 200 µs, which
is 4,800 clocks, and a change of address is seven of them after the two
that notice. Given that one figure, the model fails at the same step as
the bench, at the first attempt. A computer that asks again four bit
times after a NAK instead of forty, which a real one may, does not by
itself make the old driver fail; the new test has both.

**The fix: the chip changes the address itself.** Machine 2 uses Y as a
counter while it sends, so after every packet the token it listens for
has to be put back into Y. Until now it came back from the ISR, which
still held the token just matched. Now it comes from the FIFO: the last
word of every queued packet is the IN token to listen for afterwards, and
the program ends its sending with `out null, 32` (drop the rest of the
last data word) and `out y, 32` (take the token). For nearly every packet
that word is the token the packet was sent for. For the empty packet that
ends a SET_ADDRESS it is the token of the new address. The device then
answers at the new address about a microsecond after that packet has
left, with the Pico doing nothing. `usb_in` is still 32
instructions: one `mov` became an `out`.

| | Before | Now |
| --- | --- | --- |
| Words in the FIFO for a packet of 8 bytes | 4 | 5 (the first is in the OSR before the fifth is written) |
| IN answered at the new address | when the driver has seen the status packet gone and rewritten Y: a few milliseconds on the Pico | about 1 µs after the status packet |
| Machine 2 stopped for the change | for five register writes | never |

What it costs: the chip does not look at the computer's handshake. If the
computer did not get the status packet and asks for it again at the old
address, nobody answers, and it starts over with a reset. A device with a
processor waits for the ACK before it changes address.

**Tests.** `test_a_host_that_does_not_wait_enumerates_the_device_through_a_driver_at_a_real_one_s_pace`
is the bench in the model: it fails on the driver as it was (at "device,
two packets", the first transfer at the new address) and passes now. The
same at four other paces (100 to 500 µs an access, the driver looking
every 1 or 2 ms, three to seven bit times between tries) was run by hand
and passes. `test_the_new_address_is_answered_with_the_driver_asleep`: the
driver queues the status packet and is not heard of again; an IN at the
new address eight bit times after the request gets a NAK, and one at the
old address gets nothing. `test_a_status_packet_that_is_dropped_leaves_the_address_alone`.
`usb_control_read` passes on the Verilog with the new program.

**On the laptop, with the new driver.** Two files changed on the Pico;
the FPGA stayed as it was.

```
bus reset
request 80 06 00 01 00 00 40 00 address 0
bus reset
request 00 05 1d 00 00 00 00 00 address 0
request 80 06 00 01 00 00 12 00 address 29
request 80 06 00 02 00 00 ff 00 address 29
request 80 06 ee 03 00 00 12 00 address 29
request 80 06 00 03 00 00 ff 00 address 29
request 80 06 02 03 09 04 ff 00 address 29
```

and twelve more lines, all at address 29, with no reset. The third line
at the new address, `80 06 ee 03`, is Windows asking for string 0xEE:
"do you have a wish about your driver?". The device says yes and names
WinUSB (the tables of the part before this), and those requests do not
show here because the script prints only standard ones.

Then the program on the laptop, `sw/pc/usb_panel.py`, with nothing
installed but the two Python libraries. Following: eight changes of the
switches, from `00000` up to `01111` and back, each printed with the
lights equal to the switches. `count`: the lights from 00000 to 11111
twice and on, 66 steps, none missed. `set 21`: `lights 10101`. `read`:
`switches 00000  lights 10101`. The Pico's own printout has the same
steps from the chip's side, and the board's five LEDs showed them.

So the open question of the part before this is answered: Windows does
ask a low-speed device which driver it wants, and loads WinUSB for it.
What has been tried is one laptop and one hub. Nothing was measured on
the wires, and there were no series resistors on them.

## December 9: the latest answer, worked out from the programs

> **In short.** A USB device has to begin its answer between 2 and 6.5 bit
> times after the computer's packet ends. Until now this page could say
> "it did, in every test". It can now say more: between noticing the end
> of the packet and driving the first bit, the programs have **no way
> round**. A tool walks every way an answer can take through them and
> counts the ticks. With everything the programs do not fix taken at its
> worst, the latest answer there can be starts 5.3 bit times after the
> packet, and the earliest 2.6.

**The tool.** `sw/mimic/paths.py`. A machine runs one instruction a tick
and then waits that instruction's delay, so the time from one instruction
to another is a sum along the way taken, and the question is which ways
there are. The tool follows them all: a jump on a pin or on data both
ways, a loop counted by `jmp x--` its true number of times when the
count was `set`. Where it cannot count a loop it says "not bounded", and
it names every instruction on the way that might have to wait.

**What it finds in the three programs that take part in an answer.**

| From | To | Ticks | Ways |
| --- | --- | --- | --- |
| `usb_in` has seen the end of an IN token | its first bit (a data packet is ready) | 8 | 1 |
| the same | it raises IRQ flag 0 (nothing ready: NAK) | 4 | 1 |
| `usb_data` has seen the end of a data packet, CRC good | it raises IRQ flag 0 (ACK) | 2 | 1 |
| `usb_hs` sees flag 0 | its first bit | 12 or 13 | 3 |

One way each for the receivers: what is in the packet does not change
when the answer comes. The handshake machine has three ways, of 12 or 13
ticks, for its three answers.

**What the programs do not fix**, in clocks (a bit time is 16):

- *Noticing.* Each receiver looks for the end of the packet once in 2
  ticks (the tool gives the loop's length too), through the input
  synchroniser: 0 to 19 clocks after the lines go low.
- *From one machine to the other.* The handshake machine takes the flag
  at its next tick: up to 4 clocks.
- *The pad* changes in the clock after its instruction.
- The computer holds both lines low for 2 bit times before its packet has
  ended, and the standard counts from that end.

**The windows that follow**, in bit times after the end of the packet:

| Answer | Earliest | Latest | In 48 runs (16 phases, the computer's clock 1.5% slow, exact, 1.5% fast) |
| --- | --- | --- | --- |
| Data packet | 2.56 | 3.75 | 2.94 in every one |
| ACK | 2.62 | 4.31 | 2.94 to 3.25 |
| NAK | 3.62 | 5.31 | 4.00 to 4.19 |
| USB allows | 2 | 6.5 | |

`sw/tests/test_paths.py` computes the windows from the tool's numbers,
checks that each lies inside what USB allows, and runs the 48. It also
checks the tool itself: on 40 random programs, and on the demonstration's
37 answers, the model takes exactly the times the tool says.

**What this is and is not.** It is an argument from every path of the
programs as they are in the chip, plus the four facts above about the
chip around them. It is not a proof checked by a machine, as two other
entries have for their timing; the four facts are stated, not derived,
and the tool is under 300 lines of Python that the model was held
against, not a verified one. What it rules out is the failure a test can miss: a rare
branch that is slower than the ones the tests happened to take.

The measured times are much nearer the early end of each window than the
late one, because the receivers keep their ticks in step with the edges
on the line (`EDGESYNC`), so "noticing" takes the same 6 clocks every
time and not up to 19. The windows do not assume that.

