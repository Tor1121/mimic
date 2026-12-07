# Register map

*New here? [start-here.md](start-here.md) explains the ideas first, and the [glossary](glossary.md) defines the terms.*

Generated from `sw/mimic/regs.py` (the single source of truth, also used to
generate `src/mimic_regs.vh`). Registers are 32 bits wide, addressed by a 7-bit
word address in the SPI command byte. Bit layouts of registers that exist on the
RP2040 PIO are identical to the RP2040's.

## Global

| Addr | Name | Contents |
| --- | --- | --- |
| 0x00 | `CTRL` | [3:0] SM_ENABLE  [7:4] SM_RESTART(sc)  [11:8] CLKDIV_RESTART(sc) |
| 0x01 | `FSTAT` | [27:24] TXEMPTY [19:16] TXFULL [11:8] RXEMPTY [3:0] RXFULL |
| 0x02 | `FDEBUG` | w1c: [31:28] WDT [27:24] TXSTALL [19:16] TXOVER [11:8] RXUNDER [3:0] RXSTALL |
| 0x03 | `FLEVEL` | 4 bits per FIFO: {RX3,TX3,RX2,TX2,RX1,TX1,RX0,TX0} |
| 0x04 | `IRQ` | [7:0] flags, write 1 to clear |
| 0x05 | `IRQ_FORCE` | [7:0] write 1 to set |
| 0x06 | `INPUT_SYNC_BYPASS` | [15:0] per pad |
| 0x07 | `DBG_PADOUT` | [15:0] pad output latches |
| 0x08 | `DBG_PADOE` | [7:0] pad output enables |
| 0x09 | `DBG_CFGINFO` | [31:24] VERSION [22:16] instruction words per machine [11:8] SM_COUNT [5:0] FIFO_DEPTH |
| 0x0A | `INTR` | raw: [15:12] WDT [11:8] SM IRQ flags 3..0 [7:4] TXNFULL [3:0] RXNEMPTY |
| 0x0B | `INTE` | enable mask for the host interrupt pin |
| 0x0C | `SYSCFG` | [1] IRQ_PIN_EN  [0] LOOPBACK |
| 0x0D | `PINS` | [31:0] pin vector as the state machines see it |
| 0x0E | `ID` | constant 0x4D494D43 ("MIMC") |
| 0x0F | `IMEM_PTR` | [11:8] which machines' memories the next writes go to, one bit each (all set after reset); [4:0] word address |
| 0x10 | `IMEM_DATA` | [15:0] write only: the instruction goes to address `IMEM_PTR[4:0]` of every selected memory; the address then increments, wrapping at 32 |
| 0x11 | `PAD_OUT_INV` | [15:0] invert the level driven on a pad |
| 0x12 | `PAD_OE_INV` | [7:0] invert the output enable of a bidirectional pad |
| 0x13 | `PAD_IN_INV` | [15:0] invert what the state machines read from a pad |
| 0x14 | `CRC_POLY_A` | CRC unit, parameter set A: the polynomial, left-aligned (write only) |
| 0x15 | `CRC_RES_A` | Set A: the value `CRC_OK` compares the register with, left-aligned (write only) |
| 0x16 | `CRC_POLY_B` | Set B |
| 0x17 | `CRC_RES_B` | Set B |
| 0x18 | `CRC_CTRL` | [0] INIT_ONES_A [1] SEND_INV_A [8] INIT_ONES_B [9] SEND_INV_B; read only: [18:16] the control pins 26..24 |
| 0x19 | `CRC_REG` | [31:0] the CRC register as stored: the result of the last run stays readable after the unit is switched off (read only) |
| 0x1A | `CODER_CTRL` | Line coder settings, shared by all machines: [0] NRZI [3:1] STUFF [4] IDLE [5] PAIR_EN [9:6] PAIR [10] MANCH [11] LEVELS |

## Per state machine

Machine *n* is at `0x20 + 0x10 * n + offset`.

| Offset | Name | Contents |
| --- | --- | --- |
| 0x0 | `SM_CLKDIV` | [31:16] INT [15:8] FRAC |
| 0x1 | `SM_EXECCTRL` | RP2040 layout |
| 0x2 | `SM_SHIFTCTRL` | RP2040 layout |
| 0x3 | `SM_ADDR` | [4:0] program counter (read only) |
| 0x4 | `SM_INSTR` | read: current instruction; write: execute immediately |
| 0x5 | `SM_PINCTRL` | RP2040 layout |
| 0x6 | `SM_TXF` | write: push TX FIFO |
| 0x7 | `SM_RXF` | read: pop RX FIFO |
| 0x8 | `SM_EXTCTRL` | extensions, see below |
| 0xD | `SM_DBG_STATE` | [27] FORCED [26] PHASE [25] EXEC_VALID [20:16] DELAY [13:8] OSR_CNT [5:0] ISR_CNT |

`SM_DBG_X`, `SM_DBG_Y`, `SM_DBG_ISR`, `SM_DBG_OSR` read the scratch and shift registers.

### SMx_EXTCTRL

| Bits | Field | Meaning |
| --- | --- | --- |
| 9:8 | `HOSTW` | Bytes the host moves per FIFO word: 0 = four, 1 = one, 2 = two. A narrow word written to TX is repeated to fill 32 bits (as a narrow bus write is on the RP2040), so it is at the right end for either shift direction |
| 10 | `HOSTRX_TOP` | Narrow reads of RX return the top bytes of the word instead of the low ones (for programs that shift right) |
| 23:22 | `STATIRQ_SEL` | Which IRQ flag `STATIRQ` looks at: flag 4 + this value |
| 15 | `STATIRQ` | `STATUS` (as `mov x, status` reads it) is all-ones also while the IRQ flag chosen by `STATIRQ_SEL` is raised, whatever the FIFO level. With `STATUS_N` = 0 it is that flag alone. It lets another machine, or the host, turn this machine's "is my FIFO ready" test to "no" without a second test in its program: in the USB device, machine 0 raises a flag at every token for the device and machine 2 then answers NAK instead of sending a packet queued for the transfer before. The RP2350's PIO can select an IRQ flag as the source of `STATUS` in place of a FIFO level; here it is in addition to the level, because the program has room for one test |
| 14 | `CODER` | The machine's one-bit `in pins` and `out pins` go through its line coder (below) |
| 13 | `EDGESYNC` | When the machine's first IN pin (IN_BASE) changes, its clock divider is put half a period before its next tick: `(INT - 1) / 2` clocks, fraction cleared. The ticks then follow the edges of the line, so a receive loop of a fixed number of ticks per bit stays in step with a transmitter whose clock is not the chip's. Edges on a pad the chip is driving itself are ignored. A host `CLKDIV_RESTART` in the same clock wins |
| 12 | `CRC` | The machine is attached to the CRC unit (below): its one-bit `IN` and `OUT` are the unit's data, and its pin writes reach the unit's control pins |
| 11 | `TXLINK` | The TX FIFO is fed by the RX FIFO of the machine before this one. The machines form a chain, 0 to 3: on machine 0 the bit does nothing. One word moves in every clock in which that RX FIFO is not empty and this TX FIFO is not full, unless the host writes this `TXF` or reads that `RXF` in that clock (the host's access goes ahead and the link waits) or either FIFO is being flushed |
| 16 | `WDT_EN` | Enable the stall watchdog |
| 21:17 | `WDT_VEC` | Program counter loaded when the watchdog fires |
| 28:24 | `WDT_LOG2` | Timeout is 2^N ticks stalled on a WAIT or IRQ wait (N up to 23). On branch `eth-rx` also: on a coded `IN` waiting for a bit from the Manchester receiver |

### CRC unit

One CRC register for the chip, bit-serial, for any width up to 32 and either
bit order. `Host.crc_config()` writes the registers below from a width, a
polynomial as it is usually written, and a residue.

**The register** shifts left: for each data bit, `fb = reg[31] ^ bit`, then
`reg = (reg << 1) ^ (fb ? POLY : 0)`. A CRC of width W is in the top W bits,
with its polynomial written left-aligned (CRC-16 with 0x8005: `POLY` =
0x80050000). Bits go in as they are on the wire. That covers the CRCs usually
described as "reflected" (USB, Modbus, Ethernet, 1-Wire: least significant
bit first on the wire) and the others (CAN, SD cards, XMODEM) alike; only the
order in which the finished CRC is read differs, and that is the host's or
the program's business.

**Whose it is.** The unit belongs to the machine that switched it on (raised
`CRC_EN`) until `CRC_EN` is low again. Only that machine's shifts step it and
only that machine's writes change the three control pins; if two machines
raise `CRC_EN` in the same clock the lower-numbered one gets it. Several
machines can so be attached at once, for instance one that receives a packet
and others that only watch the same line.

**Data.** While the unit is enabled, every `IN` or `OUT` with a bit count of
one executed by its owner is one step, with the bit shifted in or out. Shifts
of more than one bit do not step it. An `OUT` that is waiting for data does
not step it.

**Controls: pins 24 to 26, as outputs.** An attached machine writes them like
any pins: `set pins` with SET base 24 and count 3, side-set, `out pins`. For
a machine that is not attached these pins do not exist.

| Pin | Name | Meaning |
| --- | --- | --- |
| 24 | `CRC_EN` | 0: the register is at its start value. 1: it runs |
| 25 | `CRC_SEND` | A one-bit `OUT` by the owner sends the register's top bit (inverted if `SEND_INV`) in place of the OSR bit, and the register shifts left with zeros coming in. Such an `OUT` leaves the OSR and its count alone and never waits for the TX FIFO. Data bits are ignored in this mode |
| 26 | `CRC_SET` | 0: parameter set A. 1: set B |

**Status: pins 24 and 25, as inputs,** for every machine (`jmp pin`, `wait
pin`, `in pins`, `mov x, pins`). Both read 0 while `CRC_EN` is 0.

| Pin | Name | Meaning |
| --- | --- | --- |
| 24 | `CRC_OK` | The register equals `CRC_RES` of the selected set |
| 25 | `CRC_BIT` | The bit `CRC_SEND` would send next |

**Start value.** All zeros, or with `INIT_ONES` ones across the CRC's width.
The width is not a setting: it is taken from the lowest set bit of `POLY`
(the constant term of a W-bit polynomial, at bit 32 - W). While `CRC_EN` is 0
and during the first clock in which it is 1, the register reads as the start
value of the set selected at that moment, so one `set pins` can select the
set and enable the unit.

**Receiving** a packet: enable, shift every bit in, the CRC included, and
test `CRC_OK` (`jmp pin` with JMP_PIN = 24). `CRC_RES` is the residue the CRC
leaves when the packet was good: 0 for a CRC sent as it is, a constant for
one sent inverted (USB: 0x800D for CRC16, 0x0C for CRC5, left-aligned).
**Sending**: enable, shift the data out one bit at a time, raise `CRC_SEND`
and execute W more `out pins, 1`. `sw/examples/crc.pio` has both.

There is one register, so one CRC is in progress at a time: enough for a
half-duplex bus, where a packet is either coming or going.

### Line coder

Each machine has a small coder for lines that use NRZI and bit stuffing
(USB, HDLC). With `EXTCTRL.CODER` set it works on the machine's shifts of
exactly one bit to or from pins; everything else is untouched. The settings
in `CODER_CTRL` are shared (`Host.coder_config()`).

**Receiving.** `in pins, 1` shifts in the decoded bit instead of the level of
the first IN pin: with `NRZI`, 1 if the level is what it was at the previous
such IN and 0 if it changed; without, the level. After `STUFF` ones in a row
(0 switches this off) the next bit is a stuff bit and is dropped: nothing is
shifted, counted, pushed or given to the CRC unit. A bit taken while the
first two IN pins are both low is dropped the same way (on a pair of lines
that is the end of a packet). While both are low, the coder's level goes back
to `IDLE` and its count of ones to zero.

**Sending.** `out pins, 1` writes two pins, OUT_BASE and the next (set
OUT_COUNT to 2): the level and its opposite. With `NRZI` the level changes
for a 0 and stays for a 1. After `STUFF` ones the next such OUT sends a stuff
bit, a 0, and leaves the OSR, its count, the TX FIFO and the CRC unit alone.
If the CRC unit is in send mode the bit comes from there. While the chip is
not driving OUT_BASE (a bidirectional pad whose direction is input), the
level is `IDLE` and the count zero, so a packet always starts from the idle
level.

**The loop counter.** While a stuff bit is due, on either side, the
machine's `jmp x--` and `jmp y--` jump without changing the register. In the
usual bit loop, a one-bit shift and a counting jump, a stuff bit so takes one
turn that is not counted, and the count stays the number of data bits.

Two rules follow for a program, and both have been broken once in this
repository. *Between two coded shifts there must be a counting jump on the
counter of the loop that takes the second one*, also where the program
leaves one loop for another: with a plain instruction in that place, a
stuff bit that is due takes a turn of the next loop and one bit goes
missing (`sw/examples/usb_device.pio`, the comment above `usb_in`). And
*while a stuff bit may be due, a counting jump must not be used for
anything else*, such as testing a register: it jumps whatever the register
holds.

**Manchester (`MANCH`), sending.** A coded `out pins, 1` drives
the first half of the bit: for a 1 the first line low and the second high,
for a 0 the other way round (the convention of IEEE 802.3). One tick later
the chip inverts the pair by itself, whatever the machine executes in that
tick (the loop's jump, a delay, even a stall), with one exception: if that
instruction writes pins or directions itself (`out pins`, `set pins`,
`mov pins`, ...), the second half is dropped, because it travels through
the same pin-write path. Side-set on the same pins wins, as always. So a
bit takes two ticks and one instruction, and the second tick is free for
anything but a pin write. `NRZI` does not apply while `MANCH` is set.
`sw/examples/ethernet_tx.pio` sends 10BASE-T frames with it at two ticks a
bit.

**Manchester (`MANCH`), receiving.** *(On branch `eth-rx`; not in the
signed-off chip.)* At 10 Mbit/s a bit lasts 100 ns and the sender's clock
is not ours, so a program cannot find the bits. With `MANCH` and `PAIR_EN`
both set, a small fixed block, the *Manchester receiver*, does it, on the
one pad named in `PAIR`:

- It samples the pad on both edges of the clock. The clock must be 40 MHz:
  eight samples of a bit.
- It follows the edge in the middle of each bit and moves by one sample
  when the sender's clock has drifted that far.
- It takes a frame to begin with a 1 after a 1 that follow six or more
  alternating bits (Ethernet's preamble is 62 of them), and to end with
  the first bit that has no edge in its middle.
- It keeps the latest bit until a machine takes it.

For a program this changes two things. A coded `in pins, 1` shifts in the
receiver's next bit, whatever the IN pins are, and *waits* if the receiver
has none; that wait counts for the stall watchdog exactly as a `WAIT` does,
which is how a program learns that a frame is over (a watchdog of 2^3
ticks: two bit times without a bit). And pin 27 reads 1 from the start of
a frame to its end. A bit that no machine takes before the next one comes
is lost. `sw/examples/ethernet_rx.pio` is the program, and
[eth-rx-notes.md](eth-rx-notes.md) the story.

**Levels (`LEVELS`).** For CAN, whose
stuffing counts equal levels of either kind. With `NRZI` off and `LEVELS`
set, the bits a program shifts are the levels on the line, as without the
coder; what changes is the stuffing. A stuff bit is due after `STUFF` bits
that each equal the one before them (so `STUFF` = 4 for CAN's five equal
bits). Sending, the stuff bit is the opposite of the last level, and it
counts as the first bit of the next run. Receiving, the bit after such a
run is dropped. Two low IN pins are not taken for the end of a packet. The
receiving side starts afresh (last level `IDLE`, count zero) while its
machine is stalled in a `WAIT`, which is where a CAN receiver waits for a
start bit; the sending side, as always, while the chip is not driving
OUT_BASE. `docs/can-notes.md` has the node built on it.

**Pin 27, "the pair is driven".** With `PAIR_EN`, input pin 27 reads 1 unless
pads `PAIR` and `PAIR` + 1 are both low. `jmp pin` on it ends a receive loop
at the end of a packet; `wait 0 gpio 27` waits for one. (With `MANCH` set as
well, pin 27 is the Manchester receiver's "a frame is arriving", above.)

The receiving and the sending side of a machine have separate state, and
machines do not share any: several can listen to one line, each on its own
clock ticks, while another sends on it.

### Program memories

Each machine has its own 32 instruction words. `IMEM_PTR[11:8]` selects which
memories a write goes to, so one stream of `IMEM_DATA` words loads the same
program into any set of machines. With all four selected (the reset state) the
chip looks like PIO's single shared memory.

The memories have no read port. To read a word back, stop the machine, write
`jmp n` to its `SMx_INSTR` and read `SMx_INSTR`: it returns the instruction
at the program counter. `Host.read_program()` does this.

### Sequenced writes

The configuration registers (`SMx_CLKDIV`, `SMx_EXECCTRL`, `SMx_SHIFTCTRL`,
`SMx_PINCTRL`, `SMx_EXTCTRL`, `INPUT_SYNC_BYPASS`, `INTE`, `SYSCFG`, the three
`PAD_*_INV`, the `CRC_POLY`, `CRC_RES` and `CRC_CTRL` registers) and `IMEM_DATA` are held in latches, written through a small
sequencer (see `docs/architecture.md`). Such a write takes effect two clocks
after the bus write instead of one, and one that arrives within two clocks of
another is ignored. Over SPI neither can be observed: consecutive words are at
least sixteen clocks apart. `CTRL`, `IRQ`, `IRQ_FORCE`, `FDEBUG`, `IMEM_PTR`,
`SMx_INSTR` and the FIFOs are ordinary registers and act on the next clock.

### SPI framing

`{W, ADDR[6:0]}` then data words, least significant byte first, repeated while
chip select is low. Four bytes per word, except `IMEM_DATA` (two) and the FIFO
registers (`HOSTW`). MISO returns `{TX not full [3:0], RX not empty [3:0]}`
during the command byte.
