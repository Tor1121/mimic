# Working notes: a low-speed USB device on Mimic

Not documentation. Notes kept while the units for USB were worked out in the
model; `docs/architecture.md`, section 7, and `docs/registers.md` now
describe what was built. Kept for the reasoning and the versions that
failed, most recent first after the summary. Where a section below says
"model only" or "not written yet", it is describing the state at the time.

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
or 1 (wrong) and pushes what is left in the ISR. Against the test host
(`usb_ls.py`: low-speed tokens, data and handshakes, stuffing, end of
packet, any bit time) it receives DATA0 with a GET_DESCRIPTOR request, a
payload full of stuff bits and a zero-length packet, with the host's clock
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

`sw/tests/test_usb_device.py` (39 tests), host in `sw/mimic/peers_usb.py`, on
one pair of wires with the device's own pad drivers. Four machines, 82
instructions, no lookup table:

| Machine | Program | What it does |
| --- | --- | --- |
| 0 | `usb_token`, 13 | Shifts every packet through its ISR without autopush, so at each end of packet the ISR holds the last 32 bits; a token is exactly 32 bits. Compares with two constants (SETUP and OUT to this address, CRC5 included) in Y and OSR, which change places after a miss on Y. On a match pushes the token; its RX FIFO feeds machine 1's TX FIFO through the FIFO link |
| 1 | `usb_data`, 24 | Listens to the start of every packet. Fourteen bits in it looks (MOV STATUS) whether machine 0 has handed it a token. If so the packet is that token's data: the rest goes through the CRC unit into the RX FIFO. `wait 1 gpio 24` (CRC_OK) is the verdict and the stall watchdog its "else". Good: IRQ flag 0, and the token is pushed after the data, which ends the packet for the host and says SETUP or OUT. If not: spins on "the line is driven" to the end of the packet |
| 2 | `usb_in`, 32 | Compares like machine 0, with the IN token. Nothing ready: IRQ flags 1 and 0 (a NAK from machine 3). A packet ready (first word in the OSR and the rest in the TX FIFO, so a packet half written over SPI is never sent): sends sync, identifier, payload, CRC16 from the unit, end of packet. Four ticks a bit |
| 3 | `usb_hs`, 13 | On flag 0 sends sync and ACK (or NAK if flag 1 is set), both lines low for two bit times, idle, release |

Tested: SETUP with a GET_DESCRIPTOR request and with a payload full of
stuff bits, host clock 0.25% fast to 1% slow; OUT with an empty packet;
tokens for another address, endpoint (ignored); data damaged in five places
(no answer, no token after the words); requests back to back with a bad one
first and a host handshake in between; IN answered by NAK, by data packets
of 0, 1, 4 and 8 bytes (stuff bits in payload and CRC), NAK-data-NAK in a
row; a packet arriving from the host one word per IN (NAK until complete);
and one whole transfer: SETUP, ACK, IN/NAK twice, IN/DATA1, host ACK,
OUT with empty packet, ACK. Every answer starts 2 to 6.5 bit times after
the host's end of packet.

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
SET_ADDRESS and a whole enumeration against a modelled host
(`usb_device.Control`; the four faults that turned up are listed there).

Not done: OUT data that is not a multiple of four bytes (the last partial
word is not pushed); the hub case (a shortened sync does not match); STALL;
sending again after a missing ACK; a second endpoint.

An idea for the packet that outlives its transfer (not built): the data
machine could raise an IRQ flag on a good SETUP and the IN machine answer
NAK while it is set, with the host library clearing it when it queues the
first packet of the new answer. It needs one more test in `usb_in`, which
is full at 32 instructions, or a second pin for `jmp pin`.

## Receive program by tree (earlier plan, kept for the reasoning)


Two ticks a bit, EDGESYNC, coder and CRC attached. The rhythm is one
instruction per tick, `in pins, 1` on every other tick.

1. Coder on before the wait (its level is then the idle level, J).
2. `wait 1 pin 0`: D+ rises, the first sync bit; completes a quarter of a bit
   in. The next tick is at three quarters: sample there, and at three
   quarters of every bit after it.
3. Eight sync bits: a counted loop (`in pins, 1` / `jmp x-- `). They land in
   the ISR; so does the packet identifier.
4. Packet identifier, least significant bit first: class in bits 0 and 1
   (token 1,0; data 1,1; handshake 0,1), kind in bits 2 and 3 (OUT 0,0; IN
   0,1; SETUP 1,1; DATA0 0,0; DATA1 0,1; ACK 0,0; NAK 0,1). A tree of
   `in pins, 1` / `jmp pin` pairs, one pair per bit, tells them apart with
   no time lost.
5. CRC on after the eighth identifier bit, by side-set, with the set chosen
   by the class (side-set base 24, three pins: EN, SEND, SET).
6. Payload: `in pins, 1` / `jmp pin` while not `RXEND`. Autopush at 32; what
   is left in the ISR is pushed at the end for data packets and dropped for
   tokens.
7. At the end the receiver raises an IRQ flag saying what arrived. `CRC_OK`
   is tested by the machine that answers (its own JMP_PIN is pin 24), not by
   the receiver.

Open: where the address is compared (11 bits against X or Y, loaded by the
host); what the answering machine looks like (ACK, NAK, or DATA from the
FIFO with CRC16, then wait for the host's ACK); whether all of it fits in
two machines so that two stay free.

## The modelled host (not written yet)

Generates D+ and D- sample by sample at 1.5 Mbit/s with a clock a little
off the chip's: SETUP token, DATA0 with eight bytes, IN and OUT tokens,
ACK; decodes what the device drives (it must start 2 to 6.5 bit times after
the end of the host's packet). `sw/mimic/peers.py` already has
`usb_line_decode`, `usb_crc16` and an NRZI encoder from the Pico-PIO-USB
test (full speed there).
