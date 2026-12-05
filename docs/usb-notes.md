# Working notes: a low-speed USB device on Mimic

Not documentation. Notes kept while the units for USB are worked out in the
model (`docs/architecture.md`, section 7, has the proposal). They will be
folded into the architecture notes, or deleted, when the programs run.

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

## First receiver that runs (`sw/tests/test_usb_device.py`, `sw/tests/usb_ls.py`)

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

## Where it stands (Dec 5): SETUP and OUT are received and acknowledged

`sw/tests/test_usb_device.py`, in the model only. Three machines, 43
instructions together, no lookup table, no new status pin beyond "the line
is driven":

| Machine | Program | What it does |
| --- | --- | --- |
| 0 | `usb_token`, 14 instructions | Shifts every packet through its ISR without autopush, so at each end of packet the ISR holds the last 32 bits; a token is exactly 32 bits. Compares with two constants (SETUP and OUT to this address, CRC5 included, in Y and OSR). On a match: pushes the token for the host and raises IRQ flag 2 |
| 1 | `usb_data`, 16 instructions | Armed by flag 2, takes the next packet as data: sync and identifier, then payload through the CRC unit, autopush at 32. `wait 1 gpio 24` (CRC_OK) is the verdict; the stall watchdog is its "else", and also the timeout if no data packet follows. Good: raises flag 0 and pushes an end mark |
| 3 | `usb_hs`, 13 instructions | On flag 0 sends sync and ACK (or NAK, if flag 1 is set), both lines low for two bit times, idle, release |

Tested against the host in `sw/tests/usb_ls.py`, on one pair of wires with
the device's own pad drivers: a SETUP with a GET_DESCRIPTOR request and
with a payload full of stuff bits, host clock 0.25% fast to 1% slow; an OUT
with an empty data packet; tokens for another address, another endpoint and
of another kind (ignored); a data packet with one bit flipped in five
places (no answer, watchdog flag set, no end mark); three requests in a row
with a bad one first and a host ACK squeezed in. The ACK starts 2 to 6.5
bit times after the host's end of packet in every case.

What made it fit (each replaced something longer):

- **Compare, do not decode.** A tree of `in pins, 1` / `jmp pin` pairs on
  the identifier's bits, then address, then CRC5, came to about sixty
  instructions. One comparison of the whole token does all three, and makes
  CRC5 unnecessary: the constant contains it.
- **Start again at every end of packet.** A first version counted 27 header
  bits from the start of each packet. A handshake is only 16 bits long, so
  the count ran on into the next packet and that packet was lost. Shifting
  until the line goes low and looking at what is in the ISR then has no
  count to get out of step.
- **The watchdog as the other branch.** A machine has one JMP_PIN; this one
  needs it for "the line is driven". `wait 1 gpio 24` passes at once when
  the CRC is right; when it is not, the watchdog the chip already has takes
  the machine back to its start 16 ticks later and leaves a flag.

What it asks of the hardware (all in the model behind `experimental`):

- **EDGESYNC**, ignored while the pad is driven by the chip.
- **Coder.** Separate state for receiving and sending; it knows the pair
  (`cod_pair`): while both lines are low the receiving side returns to the
  idle level and a run of zero, and input pin 27 is "the line is driven".
  Output pin 27 switches sending on; the machine that raised it is the
  sender, its one-bit `out pins` are coded, and every other attached
  machine's one-bit `in pins` are decoded. An IN while both lines are low
  shifts nothing. Machines that listen take the same bit on the same clock;
  that counts as one bit.
- **CRC unit.** It belongs to the machine that switched it on: only that
  machine's shifts step it and only it can change the controls.
- **The counting jump** that does not count while a stuff bit is due.
- No lookup table and no `RXD` pin. (The tables stay on the list as their
  own feature.)

Still to do: the IN machine (machine 2). On an IN token for this address:
`mov x, status` / `jmp !x`, then either a data packet from the TX FIFO with
CRC16 appended, or flag 1 and flag 0 for a NAK. Sending wants more free
ticks per bit than two (load the count, switch the CRC on, and take the
zero-length case between the last identifier bit and the first payload
bit), so it is planned at four ticks a bit (divider 4). Then a whole
enumeration against the test host, the hub case (shortened sync), and how
the host library drops the words of a bad packet.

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
