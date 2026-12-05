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

## The device as four recognizers (plan of Dec 5, supersedes the tree below it)

Working the receiver out further showed that telling packet kinds apart
with a tree of `in pins, 1` / `jmp pin` pairs, then the address, then CRC5,
then the kind again to decide what to do, comes to about sixty instructions
on one machine. The way that fits is the opposite: no machine decodes
anything. Each machine waits for **one exact packet header** and compares.

- All listening machines are edge-locked to the same line with the same
  divider, so they take the same bit on the same clock. Several can listen
  to one packet at once.
- A token is recognised by receiving its first 27 bits (sync, identifier,
  address, endpoint) and comparing them with a constant in Y: `mov x, isr`,
  `jmp x!=y`. One comparison replaces the tree and the address check.
- CRC5 is then not needed. A token whose 27 bits are exactly right is right
  whatever its CRC bits say, and any error in the 27 bits is a mismatch,
  which is what a failed CRC5 would have caused: the token is ignored.
- Not mine: `wait 0 gpio 28`, where pin 28 is a lookup table, D+ OR D-
  ("the line is driven"). That waits for the end of the packet without
  taking bits. The same pin as JMP_PIN ends the payload loop.
- The CRC16 verdict without a branch: `wait 1 gpio 24` (`CRC_OK`). If it
  is not there, the stall watchdog (which the chip already has) takes the
  machine back to the start after a few ticks and leaves its sticky flag for
  the host to count.

| Machine | Waits for | Then |
| --- | --- | --- |
| 0 | SETUP token to this address | receives the DATA0 that follows into its RX FIFO, CRC16, asks for an ACK |
| 1 | OUT token to this address (same program, other constant) | the same; the host knows which kind by which FIFO |
| 2 | IN token to this address | TX FIFO has a packet: sends it with CRC16 appended. Empty: asks for a NAK |
| 3 | IRQ flag 0 | sends ACK or NAK (IRQ flag 1 says which), end of packet |

The host on SPI only fills machine 2's TX FIFO and empties the RX FIFOs of
machines 0 and 1; until it has, the device answers NAK, which USB allows
for as long as it takes.

What this asks of the units (the model now has all of it except where
marked; `sw/tests/test_coder.py` and `test_usb_device.py` still test the
earlier form and must be brought over):

- **Coder.** Separate state for receiving and for sending. It knows the pair
  (`cod_pair`, the pad of D+): while both lines are low the receiving side
  goes back to the idle level and a run of zero, by itself, so no program
  has to reset it between packets, and input pin 27 is "the line is driven"
  (not both low). Output pin 27 switches sending on; the machine that raised
  it is the sender, its one-bit `out pins` are coded, and everybody else's
  one-bit `in pins` are decoded all the time. An IN while both lines are low
  shifts nothing.
- **CRC unit.** It belongs to the machine that switched it on: only that
  machine's shifts step it (done in the model, experimental) and only that
  machine can change its controls until it switches it off (**not done
  yet**). Listeners that are attached keep shifting on other clocks while a
  sender's CRC runs, and a listener that gives up executes its `set pins, 0`
  while another machine's verdict is still to come.
- **EDGESYNC** is ignored while the pad is driven by the chip (done).
- **Lookup tables,** two, three inputs each: pin 28 = IRQ flag 4 ? `CRC_OK`
  : line driven; pin 29 the same with flag 5. One per token machine, so the
  same program text works on machines 0 and 1 with `irq set 4 rel`.
- Unchanged: the counting jump that does not count while a stuff bit is due
  (for the sender on the sending side's run, for the others on the
  receiving side's).

### Program drafts (not assembled or run yet)

Token machine (machines 0 and 1; Y = the 27 header bits at the top of the
word; JMP_PIN = its lookup table; SET pins = CRC controls, base 24 count 3;
autopush 32, shift right; two ticks a bit, EDGESYNC):

```
.program usb_out
public start:
    set pins, 0             ; CRC off (ignored unless this machine owns it)
    irq clear 4 rel         ; JMP_PIN says "the line is driven"
    mov isr, null
    set x, 26
    wait 1 pin 0            ; first sync bit; a quarter of a bit in
hdr:
    in pins, 1              ; three quarters into each bit
    jmp x-- hdr
    mov x, isr
    jmp x!=y skip           ; not my token
    wait 0 gpio 27          ; the end of my token
    mov isr, null
    set x, 14
    wait 1 pin 0            ; the data packet
dhdr:
    in pins, 1              ; sync and identifier: fifteen bits ...
    jmp x-- dhdr
    in pins, 1              ; ... and the sixteenth
    set pins, 0b101         ; CRC16 on (set B)
payload:
    in pins, 1
    jmp pin payload         ; while the line is driven
    irq set 4 rel           ; JMP_PIN says "the CRC was right"
    jmp pin good
    jmp start               ; bad packet: no answer; the host will repeat it
good:
    irq set 0               ; ask machine 3 for an ACK (flag 1 clear)
    push                    ; an end mark after the data words of a good packet
    jmp start
skip:
    wait 0 gpio 27
    jmp start
```

28 instructions. A bad data packet leaves its words in the RX FIFO without
the end mark; the host library has to drop them (to be designed).

Handshake machine (machine 3; Y = sync + ACK in the low half, sync + NAK in
the high half; JMP_PIN = IRQ flag 1; OUT and SET pins = the pair; side-set
one optional bit on pin 27; two ticks a bit, no EDGESYNC):

```
.program usb_hs
.side_set 1 opt
.wrap_target
    wait 1 irq 0     side 0   ; an answer is wanted
    mov osr, y
    jmp pin nak
    jmp go
nak:
    out null, 16
    irq clear 1
go:
    set x, 15
    set pindirs, 3   side 1   ; drive the pair (its latches hold the idle level); sending on
bits:
    out pins, 1               ; coded: sync and identifier
    jmp x-- bits
    set pins, 0      side 0 [3] ; both low for two bit times
    set pins, 2      [1]      ; idle for one
    set pindirs, 0
.wrap
```

13 instructions. From the start of the host's end of packet to the first
bit of the answer this comes to about 6.25 bit times, 4.25 after the lines
go back to idle; allowed is 2 to 6.5.

IN machine (machine 2): header match as above with the IN token's constant;
then `mov x, status` / `jmp !x have` and otherwise `irq set 1`, `irq set 0`
(a NAK from machine 3). Sending the data packet from the TX FIFO needs more
free ticks per bit than two (load the count, switch the CRC on, and take the
zero-length case, all between the last identifier bit and the first payload
bit), so this machine is planned at four ticks a bit (divider 4; the edge
lock then holds about 2% fast to 1% slow, still four times a host's
tolerance). TX FIFO per packet: sync and identifier, payload bit count,
payload; CRC16 appended by the unit; then both-low, idle, release as in the
handshake machine. Not drafted yet.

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
