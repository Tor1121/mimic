# Register map

*New here? [start-here.md](start-here.md) explains the ideas first, and the [glossary](glossary.md) defines the terms.*

> **In short.** The host controls the chip by reading and writing
> *registers*: numbered 32-bit words, reached over SPI. Loading a program,
> choosing pins and speed, starting a machine, feeding it data: each is a
> register write. This page lists every register. You rarely write them
> by hand, because the host library (`sw/mimic/host.py`) has a function
> for each job; the page is for when you want to know what a function
> does, or to drive the chip from something else.

The addresses and bit positions come from `sw/mimic/regs.py`, the one place
they are defined; the Verilog's copy (`src/mimic_regs.vh`) is generated
from it. A register has a 7-bit address. Where a register also exists in
the Raspberry Pi Pico's PIO, its bits are laid out the same way, so the
Pico's datasheet describes them.

## A worked example: the UART transmitter, register by register

[The example in Python](in-depth.md#try-it) starts a UART transmitter on machine 0 with four calls of
the host library. These are the register writes behind them, in order.
Machine 0's registers start at address 0x20. For its divider, put
52 in bits 31–16 and 21 in bits 15–8. The low eight bits are zero.
`(52 << 16) + (21 << 8)` gives `0x00341500`. With the write bit set
the command is `0x80 + 0x20`. Send `A0 00 15 34 00`, low data byte
first. [The example test](../sw/tests/test_fresh_reader.py) captures
the register writes.

| Call | Address | Register | Value | What it does |
| --- | --- | --- | --- | --- |
| `load_program` | 0x0F | `IMEM_PTR` | 0x00000100 | The next program words go to machine 0's memory, from word 0 |
| | 0x10 | `IMEM_DATA` | 0x9FA0, 0xF727, 0x6001, 0x0642 | The four instructions, one write each |
| `sm_init` | 0x00 | `CTRL` | 0 | Machine 0 stopped while it is set up |
| | 0x20 | `SM0_CLKDIV` | 0x00341500 | At 48 MHz, 8 ticks per bit at 115,200 baud require 52.0833 clocks per tick. The divider stores 52 + 21/256 |
| | 0x21 | `SM0_EXECCTRL` | 0x40003000 | The program wraps from word 3 to word 0; side-set is optional |
| | 0x22 | `SM0_SHIFTCTRL` | 0x000C0000 | Shift out to the right (low bit first), no automatic refill |
| | 0x25 | `SM0_PINCTRL` | 0x4010300C | OUT and side-set both on pin 12, one pin each |
| | 0x28 | `SM0_EXTCTRL` | 0 | None of Mimic's additions |
| | 0x22 | `SM0_SHIFTCTRL` | 0x800C0000, 0x000C0000 | The FIFOs emptied (by switching a join bit on and off) |
| | 0x02 | `FDEBUG` | 0x11111111 | Old error flags cleared |
| | 0x00 | `CTRL` | 0x10, then 0x100 | Machine 0 restarted, its clock divider too |
| | 0x24 | `SM0_INSTR` | 0x0000 | `jmp 0`: start at the first instruction |
| `set_enabled` | 0x00 | `CTRL` | 0x1 | Machine 0 runs |
| `put` | 0x26 | `SM0_TXF` | 0x41 | The letter `A` into its queue; the program sends it |

Over SPI each write is one command byte (a 1 and the address), then the
value, low byte first ([SPI framing](#spi-framing), at the end).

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
| 0x0C | `SYSCFG` | [4] HOSTFILT_OFF: switch off the host port's spike filter ([SPI framing](#spi-framing))  [3] HOSTNIB_R  [2] HOSTNIB_W: FIFO data on four lines, for reads and for writes ([SPI framing](#spi-framing))  [1] IRQ_PIN_EN  [0] LOOPBACK |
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
| 0x18 | `CRC_CTRL` | [0] INIT_ONES_A [1] SEND_INV_A [2] USE_INIT_A [8] INIT_ONES_B [9] SEND_INV_B [10] USE_INIT_B; read only: [18:16] the control pins 26..24 |
| 0x19 | `CRC_REG` | [31:0] the CRC register as stored: the result of the last run stays readable after the unit is switched off (read only) |
| 0x1A | `CODER_CTRL` | Line coder settings, shared by all machines: [0] NRZI [3:1] STUFF [4] IDLE [5] PAIR_EN [9:6] PAIR [10] MANCH [11] LEVELS |
| 0x1B | `STORE_PTR` | [The store](#the-store): [9:0] the word address the host's next access goes to |
| 0x1C | `STORE_DATA` | [15:0] write: the word goes to that address; read: the word at that address. Either way the address then goes up by one, wrapping at 1,024 |
| 0x1D | `PAGE_LOAD` | Write: [4:0] page, [9:8] machine: swap that machine to that page. Read: [3:0] one bit a machine, 1 while it waits for a swap or is in one |
| 0x1E | `STREAM_TX` | The stream out of the store: [9:0] the next address, [25:16] the end (the first address that is not sent), [27] `WIDE` pairs two words, [29:28] the machine whose TX FIFO it feeds, [31] running |
| 0x1F | `STREAM_RX` | The stream into the store, from a machine's RX FIFO: the same addresses, machine and run bit. [30] `LOOK`: the machine's words are looked up instead; [27] `BYTES`: by the byte; [26] `WRITES`: a pushed word with its bit 26 set is written at the address it names ([Looking up](#the-store), below) |
| 0x60 | `PIN_MATCH` | [31:16] which pads count, [15:0] the level each must have. Input pin 26 then reads 1 when every pad that counts had its level a clock ago ([A combination of pads](#a-combination-of-pads), below) |
| 0x61 | `CRC_INIT_A` | [31:0] Set A start value, left-aligned (write only) |
| 0x62 | `CRC_INIT_B` | [31:0] Set B start value, left-aligned (write only) |
| 0x63 | `CRC_ROUTE` | [3:0] the machines that use the [second CRC unit](#two-crc-units). Read only: [18:16] that unit's control pins 26..24 |
| 0x64 | `CRC_AUX` | [31:0] the second unit's register, as `CRC_REG` (read only; reads zero while `CRC_ROUTE` is zero) |
| 0x66 | `STORE_BANK` | [3:0] which [half of the store](#two-halves) each user has: bit 0 the host, 1 streams out, 2 streams in and look-up, 3 pages. Zero after reset. A write with any higher bit set is ignored |
| 0x67 | `PIN_MATCH_B` | As 0x60, independent input 30, empty mask reads false |
| 0x69 | `MRX_CLOCK` | 0 for 40 MHz, 1 fixed 48 MHz, exactly 2 tracking 48 MHz. Other words use bit 0. Writes ignored during reception mode |
| 0x6A | `PIO_COMPAT` | [Block-wide options](#pio_compat), writable mask 0xDF |
| 0x6B | `PAGE_ORDER` | Bit 0 rotates page grants after each completion while requests remain |

## Per state machine

Machine *n* is at `0x20 + 0x10 * n + offset`.

| Offset | Name | Contents |
| --- | --- | --- |
| 0x0 | `SM_CLKDIV` | [31:16] INT [15:8] FRAC: clocks per tick, in steps of 1/256. INT 0 means 65,536, and then FRAC must be 0. A change applies from the next tick on. Two ticks are never closer than the INT set at the first of them |
| 0x1 | `SM_EXECCTRL` | RP2040 layout. With OUTPUTS set, bit 17 retains the last write, 18 enables qualification and 23:19 selects the data bit |
| 0x2 | `SM_SHIFTCTRL` | RP2040 layout |
| 0x3 | `SM_ADDR` | [4:0] program counter (read only) |
| 0x4 | `SM_INSTR` | Read current instruction (word at PC with MEASURED). Write to force on the next clock |
| 0x5 | `SM_PINCTRL` | RP2040 layout |
| 0x6 | `SM_TXF` | write: push TX FIFO |
| 0x7 | `SM_RXF` | read: pop RX FIFO. An empty one gives 0 and nothing is removed |
| 0x8 | `SM_EXTCTRL` | extensions, see below |
| 0xD | `SM_DBG_STATE` | [27] FORCED [26] PHASE [25] EXEC_VALID [20:16] DELAY [13:8] OSR_CNT [5:0] ISR_CNT |
| 0xE | `SM_WDT_LIMIT` | [23:0] Consecutive stalled ticks minus one for `WDT_EXACT` (write only) |

`SM_DBG_X`, `SM_DBG_Y`, `SM_DBG_ISR`, `SM_DBG_OSR` read the scratch and shift registers.

Changing a join bit of `SM_SHIFTCTRL` empties both FIFOs of that machine,
as on the RP2040. A word that arrives in the very clock the change takes
effect goes with the rest, and no flag says so: a word the host writes to
`SM_TXF`, one a stream or a look-up of the store delivers, one the machine
pushes. Change the joins while nothing feeds the machine.

A write to a configuration register counts from the clock after it takes
effect. What a machine or the store does in the clock of the change is
done with the old setting: where `SET` and side-set go, which half of a
pushed word the store takes (`HOSTRX_TOP`), the CRC unit's polynomial.

### SMx_EXTCTRL

These per-machine extensions are independent of the shared PIO_COMPAT word. All bits are
0 after reset, and a machine with 0 here behaves like one of a PIO.

| Bits | Field | Meaning |
| --- | --- | --- |
| 9:8 | `HOSTW` | Bytes the host moves per FIFO word: 0 = four, 1 = one, 2 = two |
| 10 | `HOSTRX_TOP` | Narrow reads of RX return the top bytes of the word instead of the low ones (for programs that shift right) |
| 11 | `TXLINK` | The TX FIFO is fed by the RX FIFO of the machine before this one |
| 12 | `CRC` | The machine is attached to the [CRC unit](#crc-unit) |
| 13 | `EDGESYNC` | The machine's ticks follow the edges of its first IN pin |
| 14 | `CODER` | The machine's one-bit `in pins` and `out pins` go through its [line coder](#line-coder) |
| 15 | `STATIRQ` | `STATUS` also reads all-ones while an IRQ flag is raised |
| 16 | `WDT_EN` | Enable the stall watchdog |
| 21:17 | `WDT_VEC` | Program counter loaded when the watchdog fires |
| 23:22 | `STATIRQ_SEL` | Which IRQ flag `STATIRQ` looks at: flag 4 + this value |
| 28:24 | `WDT_LOG2` | The watchdog fires on the tick after 2^N ticks of waiting (N up to 23) |
| 29 | `PAGES` | The machine may ask for a page of [the store](#the-store) itself, by writing pins 27 to 31. Write only: it reads back 0 |
| 30 | `WDT_EXACT` | With `WDT_EN`, use `SM_WDT_LIMIT` instead of `WDT_LOG2` |
| 31 | `TX_PEEK` | Enable `pull peek` (0x80A1 before delay and side-set) |

**`TX_PEEK`.** With bit 31 set, `pull peek` waits for a TX word, copies it
into the OSR and resets the output shift count. The word stays at the head
of the FIFO. A later pull or autopull can consume it. With bit 31 clear
the encoding stays reserved.

**`HOSTW`: narrow words.** A byte-oriented protocol wastes three of every
four bytes on SPI if each FIFO word is 32 bits. With `HOSTW` the host
moves one or two bytes per word. A narrow word written to TX is repeated
to fill 32 bits (as a narrow bus write is on the RP2040), so it is at the
right end for either shift direction.

**`TXLINK`: machines that feed each other.** The machines form a chain, 0
to 3; on machine 0 the bit does nothing. One word moves in every clock in
which the earlier machine's RX FIFO is not empty and this TX FIFO is not
full. If the host writes this `TXF` or reads that `RXF` in the same clock,
the host's access goes ahead and the link waits; it also waits while
either FIFO is being flushed. The host may read a linked `RXF` too. Each word
then goes to one of the two, and to which one depends on who comes first
([queue-proof.md](queue-proof.md)). A read command reserves the word it has
copied: the link and `STREAM_RX` wait until its first bit is clocked out,
which takes the word, or until chip select rises. Each further word of the
transaction is reserved in the same way. They also wait if the queue was
empty when the host looked, and a word that arrives meanwhile stays where it
is. So do not pause between a command and its data. Example: a DMX512 receiver on machine 0 and
an LED-strip sender on machine 1 with `TXLINK` make a converter that needs
no host ([demo.md](demo.md), section 5).

**`EDGESYNC`: staying in step with somebody else's clock.** When the
machine's first IN pin (`IN_BASE`) changes, its clock divider is put half
a period before its next tick: `(INT - 1) / 2` clocks, fraction cleared.
The ticks then follow the edges of the line, so a receive loop of a fixed
number of ticks per bit stays in step with a transmitter whose clock is
not the chip's. Edges on a pad the chip is driving itself are ignored. A
host `CLKDIV_RESTART` in the same clock wins. See [the priority logic](../src/mimic_sm.v#L743-L770) and [edge tests](../sw/tests/test_edgesync.py).

**`STATIRQ`: a second reason to say "not ready".** A program asks "is my
FIFO ready?" with `mov x, status`. With `STATIRQ`, `STATUS` is all-ones
also while the IRQ flag chosen by `STATIRQ_SEL` is raised, whatever the
FIFO level; with `STATUS_N` = 0 it is that flag alone. Another machine, or
the host, can so turn this machine's answer to "no" without a second test
in its program. In the USB device, machine 0 raises a flag at every token
for the device, and machine 2 then answers NAK instead of sending a
packet that was queued for the transfer before. (The RP2350's PIO can
select an IRQ flag *in place of* a FIFO level; here it is in addition,
because the program has room for one test.)

**The watchdog.** A machine that stalls in a `WAIT`, in an `IRQ` wait, or
in a coded `IN` waiting for a bit from the Manchester receiver is counted,
one for every tick it has waited. By default it fires on waiting tick
2^`WDT_LOG2` + 1; with `WDT_EXACT` set, on waiting tick `SM_WDT_LIMIT` + 1,
from 1 to 16,777,216. So a limit of 2^N fires at the same moment as
`WDT_LOG2` = N. Set it before the wait begins: `WDT_LOG2` looks at one bit of
the count, so if it is lowered in the middle of a long wait it can fire later
than the new limit says. A condition met on that tick still succeeds. Otherwise the
machine goes to `WDT_VEC` and the count starts again. The count
goes back to zero whenever the machine does anything but wait, and when an
`IRQ WAIT` ends between two ticks (`MEASURED`): each wait has its own count. This is
what gets a program off a bus that has gone dead, and it is also a timer:
"the line has been quiet for three bytes" (Modbus), "the wire has been low
for 256 microseconds" (a 1-Wire reset). The bound is proven
([verification.md](verification.md), layer 6).

### A combination of pads

`wait` and `jmp pin` look at one pin. `PIN_MATCH` lets them look at a
combination: write which pads count into bits 31 to 16 (one bit a pad)
and the level each must have into bits 15 to 0, and **input pin 26**
reads 1 whenever all of them have their levels.

```python
host.pin_match({7: 1, 6: 0, 5: 1, 4: 1, 3: 0})    # pads 7..4 = 1011 and pad 3 low
```

```
    wait 1 pin 0        ; with IN_BASE 26: our address is on the bus and the strobe is low
    set pins, 1         ; answer
```

- **What is compared** is the pads as the machines see them: after the
  synchroniser (or past it, for a pad in `INPUT_SYNC_BYPASS`) and after
  `PAD_IN_INV`. In loopback those are the levels the chip itself drives,
  so a machine can also wait for what other machines are doing together.
- **When.** Pin 26 is the comparison of the clock before. From a pad that
  is three clocks (two of the synchroniser, one of the comparison); with
  the bypass, one. A program that answers with `wait` and then `set
  pins` has its answer on the pad five clocks after the pads matched.
- **With no pad counting** (the value after reset) pin 26 reads 0, as it
  did before this register existed.
- Both comparators serve all four machines. Use `host.pin_match(levels, second=True)` for input 30. INPUT_STAGE adds one clock to both paths. As an *output*, pin 26
  is still the CRC unit's `CRC_SET`; the two do not meet.

The two lines of program above are `sw/examples/address_match.pio`,
which is tested on the model, on the Verilog and through the chip's pins
(`sw/tests/test_pin_match.py`; `a_program_answers_to_an_address` in
`test/test.py`).

### CRC unit

One CRC register for each unit, bit-serial, for any width up to 32 and either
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

**Controls: pins 24 to 26, as outputs.** An attached machine writes them
with `set pins` (SET base 24 and count 3, say) or with side-set whose base
is one of the three. `out pins` and `mov pins` do not reach them. Where
both write the same pin in one instruction, side-set wins. For a machine
that is not attached these pins do not exist.

| Pin | Name | Meaning |
| --- | --- | --- |
| 24 | `CRC_EN` | 0: the next run begins at the start value. 1: it runs |
| 25 | `CRC_SEND` | A one-bit `OUT` by the owner sends the register's top bit (inverted if `SEND_INV`) in place of the OSR bit, and the register shifts left with zeros coming in. Such an `OUT` takes nothing from the OSR and never waits for the TX FIFO. (With autopull on, an OSR that is already empty is refilled in the background in that clock as in any other, so its count can go from 32 to 0.) Data bits are ignored in this mode |
| 26 | `CRC_SET` | 0: parameter set A. 1: set B |

**Status: pins 24 and 25, as inputs,** for every machine (`jmp pin`, `wait
pin`, `in pins`, `mov x, pins`). Both read 0 while `CRC_EN` is 0.

| Pin | Name | Meaning |
| --- | --- | --- |
| 24 | `CRC_OK` | The register equals `CRC_RES` of the selected set |
| 25 | `CRC_BIT` | The bit `CRC_SEND` would send next |

**Start value.** With `USE_INIT_A` or `USE_INIT_B` set, the corresponding
`CRC_INIT_A` or `CRC_INIT_B` overrides `INIT_ONES`. Write the start value
in the top W bits with zeros below. With `USE_INIT` clear the start value
is zero, or with `INIT_ONES` ones across the CRC's width.
The width is not a setting: it is taken from the lowest set bit of `POLY`
(the constant term of a W-bit polynomial, at bit 32 - W). While `CRC_EN` is 0
and during the first clock in which it is 1, the unit calculates with the
start value of the set selected at that moment, so one `set pins` can select
the set and enable the unit. (`CRC_REG` does not show it: there the host still
reads the last result.)

**Receiving** a packet: enable, shift every bit in, the CRC included, and
test `CRC_OK` (`jmp pin` with JMP_PIN = 24). `CRC_RES` is the residue the CRC
leaves when the packet was good: 0 for a CRC sent as it is, a constant for
one sent inverted (USB: 0x800D for CRC16, 0x0C for CRC5, left-aligned).
**Sending**: enable, shift the data out one bit at a time, raise `CRC_SEND`
and execute W more `out pins, 1`. `sw/examples/crc.pio` has both.

A unit has one register, so it has one CRC in progress at a time: enough for a
half-duplex bus, where a packet is either coming or going.

**Handing the unit over.** `CRC_EN` must be 0 for one clock between two
owners. If a second machine writes its 1 in the very clock in which the first
one writes its 0, the unit changes hands without stopping, and the new
owner's CRC goes on from the old one's value: it comes out wrong. Let the
second machine wait for a flag that the first one sets after its `CRC_EN` is
0. This can only happen from a lower to a higher machine number.

### Two CRC units

The chip has two of these units, so two protocols can each check their own
packets at the same time. After reset every machine uses the first one and
the second one does nothing.

`Host.crc_route(mask)` writes `CRC_ROUTE`. Each machine whose bit is set
uses the second unit with the same three control pins, 24 to 26. The chip
ignores the write unless both units are idle, and the helper reads the
register back to check.

| | First unit | Second unit |
|---|---|---|
| "The CRC is right" | pin 24 | pin 28 |
| The bit it would send next | pin 25 | pin 29 |
| Its register | `CRC_REG` | `CRC_AUX` |

Both units share parameter sets A and B. Each chooses its set on its own.
For example, mask 4 routes machine 2 to the second unit and leaves
machine 0 on the first. The [CAN and Modbus trial](../sw/tests/test_together.py#L127-L166)
uses mask 8 and selects B on machine 3. The [network keyboard](../flow/fpga/de10_standard/net_keyboard/pico/resident.py#L196-L214)
uses the first unit in turn for Ethernet and USB.

### PIO_COMPAT

One word for all four machines, zero after reset. `Host.pio_compat()` writes
it. Set it while all machines are stopped, and restart them afterwards.

| Bit | Name | When set |
|---|---|---|
| 0 | `OUTPUTS` | `SM_EXECCTRL` gains the RP2040's `OUT_STICKY` (bit 17), `INLINE_OUT_EN` (18) and `OUT_EN_SEL` (23:19) |
| 1 | `MOV` | The reserved `MOV` operation 3 inverts and reverses, as measured on a Pico W |
| 2 | `IGNORE_DELAY` | An instruction written by the host runs without its own delay |
| 3 | `PAD_INPUTS` | Pins 16 to 31 read zero, as on a chip without our additions |
| 4 | `INPUT_STAGE` | One more clock between a pad and the instructions that find it through `IN_BASE`: `IN`, `MOV` from pins and `WAIT PIN`. `JMP PIN` and `WAIT GPIO` see it a clock sooner, as [measured](../verif/silicon/pio_input_age-2026-12-26.txt) |
| 5 | | Reserved, reads zero |
| 6 | `MEASURED` | `IRQ WAIT` side-sets once and looks at its flag on every clock, and a forced instruction keeps the interrupted delay, as [measured](../verif/silicon/pio_irq_release-2026-12-25.txt) on a Pico W. A delay on `MOV EXEC` or `OUT EXEC` is spent before the child runs, and a fractional divider makes its longer period [one tick later](../verif/silicon/machines.md). An `OUT` that goes past the pull threshold gets its next word [one tick later](../verif/silicon/public/README.md#the-case-that-differs). `SM_INSTR` reads the word at the program counter |
| 7 | `V0` | `MOV PINDIRS` and `WAIT JMPPIN`, which the RP2040 lacks, do nothing |

**Bits 4 and 6 together are a Pico's timing.** With both set the model prints
what a Pico W printed for 6,144 random pairs of programs, for [270 cases of 87
programs by other people](../verif/silicon/public/README.md), and for [4,200
short programs](../verif/silicon/pairs/README.md) made to cover what the
others had missed.

With bit 6 set, the watchdog can restart a program in the middle of an
`IRQ WAIT` that has a delay. The first instruction after that restart can
then wait up to 31 extra ticks.

### Line coder

Each machine has a small coder for lines that use NRZI and bit stuffing
(USB, HDLC). With `EXTCTRL.CODER` set it works on the machine's shifts of
exactly one bit to or from pins; everything else is untouched. The settings
in `CODER_CTRL` are shared (`Host.coder_config()`). Set it while the machines that use it are
stopped, and restart them: a change in the middle of a Manchester bit leaves
the bit's second half to come.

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
bit, a 0, and takes nothing from the OSR, the TX FIFO or the CRC unit. (With
autopull on, an OSR that is already used up is refilled in the background in
that clock as in any other.)
If the CRC unit is in send mode the bit comes from there. While the chip is
not driving OUT_BASE (a bidirectional pad whose direction is input), the
level is `IDLE` and the count zero, so a packet always starts from the idle
level. `SM_RESTART` does the same on both sides, and drops the second half of
a Manchester bit that was still to come.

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

**Manchester (`MANCH`), receiving.** At 10 Mbit/s a bit lasts 100 ns and the sender's clock
is not ours, so a program cannot find the bits. With `MANCH` and `PAIR_EN`
both set, a small fixed block, the *Manchester receiver*, does it, on the
one pad named in `PAIR`. **Only machine 0 is wired to it.** A coded `in` of
another machine never waits and reads its own pin:

- It samples the pad on both edges of the clock. The default clock is 40 MHz. For 48 MHz select MRX_CLOCK before enabling the pair. At 40 MHz:
  eight samples of a bit. At 48 MHz there are 9.6 samples per bit.
  Fixed mode accepts a midpoint 7–12 samples after the previous one.
  Tracking mode advances phase by 5/48 per sample and adjusts the
  window by 1/48 for a displaced edge.
- It follows the edge in the middle of each bit and moves by one sample
  when the sender's clock has drifted that far.
- It takes a frame to begin with a 1 after a 1 that follow six or more
  alternating bits (Ethernet's preamble is 62 of them), and to end with
  the first bit that has no edge in its middle.
- It keeps the latest bit until a machine takes it, or until the next
  frame begins: a new frame discards a bit that nobody took.

For a program this changes two things. A coded `in pins, 1` shifts in the
receiver's next bit, whatever the IN pins are, and *waits* if the receiver
has none; that wait counts for the stall watchdog exactly as a `WAIT` does,
which is how a program learns that a frame is over (a watchdog of 2^3
ticks: two bit times without a bit). And pin 27 reads 1 from the start of
a frame to its end. A bit that no machine takes before the next one comes
is lost. [The FIFO receiver](eth-rx-notes.md) uses `sw/examples/ethernet_rx.pio`.
The ping path uses `sw/examples/ethernet_store_rx.pio` and `STREAM_RX`
to store one frame. The host supplies the outgoing FCS so the receiver
can keep using the CRC unit during transmission.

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

### The store

The store is a memory of 4 KB beside the four machines: 2,048 words of 16
bits, in [two halves](#two-halves) of 1,024 (one SRAM macro from the
process's library). It holds two kinds of thing: **pages**, which are
programs waiting to be loaded, and **streams**, which are data on its way
to a machine or from one. Nothing divides a half up: page *p* is the 32 words
from address 32 x *p*, and a stream is wherever its two addresses say.

Everything the store does to a machine is something the host could have
done over SPI, done by the chip instead: it writes `IMEM_DATA`, writes a
`TXF`, reads an `RXF`, in a clock in which the host does none of those. If
both want the bus in the same clock, the host goes first and the store
waits.

#### Two halves

An address reaches 1,024 words. `STORE_BANK` says in which
half, separately for four users: the host, streams out, streams in (with
look-up), and pages. All four use the lower half after reset, so a program
that does not know of the second half works as before. The two halves
together hold 64 pages, and a program can name the 32 of the half that is
selected.

`StoreHost.store_banks(host=0, tx=0, rx=0, pages=0)` writes the register and
returns what the chip accepted. A user that is busy keeps its half: a
running stream, a look-up that is switched on, or a page swap. The host's own bit always
changes. The chip then fetches the word at `STORE_PTR` again from the new
half, which is done before the next SPI access.

#### What the store does

**The host's access.** Write an address to `STORE_PTR`, then write or read
`STORE_DATA` word after word; the address counts up by itself.
`StoreHost.store_write()` and `store_read()` do this. A reset of the chip
does not clear the store, and after power-up its contents are unknown:
read only what has been written. After a reset write `STORE_PTR` before the
first read, also for address 0: the word read ahead is cleared, and only
the write fetches it again. (The chip fetches the word at the pointer
one clock after each access, so that a read finds it waiting. Two accesses
must therefore be two clocks apart, which SPI cannot undercut: the port
never gives two words within three clocks of each other (proven), and
words to the store are 128 clocks apart at the fastest.)

**Pages.** A swap of machine *m* to page *p*:

1. The machine is held, exactly as if its enable bit were 0.
2. The 32 words of the page are written to its program memory.
3. The machine is made to run `jmp 0`.
4. The hold is released.

From the instruction that names a page to the first instruction of that
page is [100 clocks without contention](../sw/tests/test_store.py#L64-L78),
2.1 us at 48 MHz, with the machine's divider at 1. With a slower divider the
first instruction waits for the machine's next tick. X, Y, both shift registers, the FIFOs and every setting
of the machine stay as they are, so one page can hand values to the next.
One exception: the `jmp 0` of step 3 is an instruction like any other. With
autopull on and the OSR used up, it lets the next word move from the TX FIFO
into the OSR, also in a machine that is stopped.
A swap is asked for in one of two ways:

- **By the host:** one write of `PAGE_LOAD`.
- **By the program,** if `EXTCTRL.PAGES` is set for its machine: a write
  to pins 27 to 31 names the page. These pins are reached as the CRC unit's
  are: with `set pins` when the SET base is 27, or with side-set when the
  side-set base is 27. `set pins, 7` then means "continue in page 7". With
  fewer than five pins mapped, the upper bits of the page number are the
  ones the machine wrote last. The Python `clear()` method leaves these
  bits intact. **The first program page request on each machine after
  clear must supply all five bits** (pins 27 to 31). Later requests can
  update just the low bits. Every such write asks for a swap, also to
  the page the machine is in: that starts the page again from its top.

If several machines ask at once they are served one after another, the
lowest number first by default, and each is held from the clock it asks.
With PAGE_ORDER bit 0 set, a handoff takes the next higher pending
machine, wrapping to the lowest. Service after idle starts at the lowest.
If the host leaves the store alone, a request then finishes within 396
further clocks for machines 0 to 2 and 397 for machine 3.
If the host
and a program ask for the same machine in one clock, the host's page is
the one loaded.

**Streams.** There are two, one in each direction, each with a start
address, an end address and a machine.

- *Out of the store* (`STREAM_TX` with `WIDE` clear): while the stream runs and the
  machine's TX FIFO has room, the next word is written to it, as a host
  write of that value: the 16 bits twice, to fill the 32-bit word, as a
  two-byte host write does. One word in two clocks at most. The program
  sees nothing new: an empty FIFO when the data has run out.
- *Paired words* (`STREAM_TX` with `WIDE` set): the first 16-bit word
  becomes the low half of a FIFO entry and the next word the high half.
  Both addresses count 16-bit words and wrap at 1,024. The start and
  exclusive end must have the same parity or the stream will not start.
  The pointer waits at the high half until the FIFO takes the entry.
- *Into the store* (`STREAM_RX`): while the machine's RX FIFO holds a word
  and the stream has room, the word is read from the FIFO and its low 16
  bits go into the store (its top 16 with `HOSTRX_TOP`). One word a clock
  while nothing else wants the memory, so a machine that captures on every
  clock loses nothing.

Write the register with bit 31 set to start a stream; it stops by itself at
the end address and bit 31 then reads 0. The last word of a stream out may
then still wait for room in the FIFO, and the stream keeps its half of the
store until that word has gone. Writing it with bit 31 clear stops
it. Equal start and end addresses with bit 31 set send all 512 pairs in
wide TX mode. They do not start a narrow TX stream or a normal RX stream, so one such
stream moves at most 1,023 words.
RX look-up ignores the end address and runs until stopped.
Reading the register while it runs shows how far it has come.

**Looking up.** With bit 30 of `STREAM_RX` (`LOOK`) set as well as bit 31,
the words the machine pushes are not kept one after another. Each is an
address: the store reads the word it has there and writes it to the same
machine's TX FIFO. A program reads the store wherever it likes with two
instructions it already has:

```
    in pins, 10     ; an address, from wherever the program has one
    push            ; ask
    pull            ; the answer: this waits until it has come
```

- The answer is in the TX FIFO four clocks after the `push`: the store
  takes the question in the first, reads the memory in the second, writes
  the answer in the third, and a `pull` that has been waiting takes it in
  the fourth. A program need not count: `pull` waits. If the host uses the
  bus in the first or third of those clocks, the answer is a clock later,
  because the host goes first. In the second it costs nothing, unless the
  host's access is to the store itself.
- Only the low ten bits of the question count (its low 16 bits are what
  the store sees, the top 16 with `HOSTRX_TOP`), so what an earlier `in`
  left higher up in the word does no harm. The answer is the 16 bits
  twice, as a stream out gives them.
- With bit 27 (`BYTES`) the address counts bytes: eleven bits, of which
  the lowest picks the low or the high half of the word, and the answer
  is that byte alone. The selected [half](#two-halves) exposes 2,048 bytes.
- One question at a time; the next is taken when the answer before it has
  gone to the memory's port. Looking up has no end address and runs until
  the host writes the register with bit 31 clear. It never writes the
  memory.
- A machine that asks has both its FIFOs in use for that. What it has for
  the host, or wants from it, goes through another machine's FIFO
  ([FIFO links](#smx_extctrl)).

**Writing at an address.** With bit 26 (`WRITES`) set beside `LOOK`, the
same machine can also write the store wherever it likes. A word it pushes
with its own bit 26 set is then no question:

| Bits of the pushed word | A question | A write |
| --- | --- | --- |
| 26 | 0 | 1 |
| 25 to 16 | not looked at | the address |
| 15 to 0 | the address (low ten bits) | the word to store there |

```
    set x, 1
    in x, 1         ; bit 26: this is a write
    in pins, 10     ; the address, from wherever the program has one
    in pins, 16     ; the word
    push            ; the store writes it; nothing comes back
```

- The word is in the store two clocks after the `push`: the store takes
  it from the RX FIFO in the first and writes the memory in the second.
  Each clock in which something else uses the memory puts it one clock
  later. A write of `STORE_DATA` by the host costs two (the write, and
  the reading ahead that follows it); a page word, one.
- A question pushed after a write gets the new word: the store takes one
  pushed word at a time, in order. If the question is pushed in the very
  next clock it waits one clock behind the write, and its answer comes
  five clocks after its `push`, not four.
- The host sees the new word too. The store reads the word at
  `STORE_PTR` ahead for the host; when a machine writes that very
  address, by a write at an address or by a stream, the store reads it
  ahead again. A host read that begins in the clock of that write still
  gets the old word, and the next read gets the new one.
- Example: `0x0415_0013` writes 0x0013 at address 21 (0x04000000 is bit
  26, 0x00150000 is 21 in bits 25 to 16).
- The layout of a write does not follow `HOSTRX_TOP`. A question's
  address does, as before; with `WRITES` set, bit 26 of every pushed word
  is looked at, so a program must leave it clear in a question.
- Whole words only: `WRITES` beside `BYTES`, or without `LOOK`, reads
  back as 0 and does nothing. A memory of bytes keeps one byte to a
  word, up to 1,024 bytes per selected half.
- `STREAM_RX` bits 9 to 0 read back the address of the write the store
  has in hand, or of the last one it made.
- Writing `STREAM_RX` starts afresh, also with the value that is there
  already. A word that the store takes from the queue in that very clock
  is dropped, and so is one it has in hand but cannot store in that
  clock because the memory is busy: a write is lost, and a program
  waiting for an answer waits for ever. A word that goes into the
  memory in that very clock is stored. Write the register while the
  machine is not pushing.
- `sw/examples/store_ram.pio` is such a memory at the pins, 16 words of 4
  bits in 20 instructions, read and written by whoever holds its strobe,
  with the host silent: a read is on the pads 14 clocks after the strobe,
  a write is in the store after 15 (`sw/tests/test_store_write.py`).

What it is for: the second [held-out round](held-out-2.md) found three
times that the chip can be a memory that is read but not one that is
written (an EEPROM whose writes went to the host, a processor without RAM,
a programming interface without its storing instructions).

Looking up and writing are both things the host could have done, word
for word: read the RX FIFO, then either look in the store and write the
TX FIFO, or write the store. The chip does it in four
clocks, where the host over SPI needs two transactions, some hundreds of
clocks.
`sw/tests/test_store_lookup.py` has that comparison, and the case this
was built for: a session of the [held-out round](held-out.md) was asked to
make the chip the program memory of an Intel 8048, which must answer any
address within 0.4 millionths of a second, and showed that it could not.
With `LOOK` and `BYTES` and a program of 12 instructions it can, judged by
that session's own model of the processor and by sigrok's decoder: an
8048 with 14 clocks to spare; an 8049, which is faster, with none to
spare, and not while the host is using the bus.

**From a script.** The bench of the tutorial (`mimic.sim.Sim`) is the
whole chip, the store included, and its `host` has a call for each of
the things above:

```python
from mimic.sim import Sim
from mimic.asm import assemble_one
from mimic.host import SMConfig

sim = Sim()
table = [3 * i & 0xFF for i in range(2048)]                     # 2,048 bytes of anything
sim.host.store_write(0, [table[2 * i] | table[2 * i + 1] << 8 for i in range(1024)])

show = assemble_one("""
.program show
    set y, 20
again:
    mov isr, y
    push            ; ask for the byte at address Y
    pull            ; the answer (this waits for it)
    mov pins, osr
    jmp y-- again
done:
    jmp done
""")
config = SMConfig.for_program(show)
config.set_out_pins(8, 8)
sim.host.load_program(show, 0)
sim.host.sm_init(0, config)
sim.host.sm_set_pindirs(0, 0xFF00, 0xFF00)
sim.bus.write(0x1F, 1 << 31 | 1 << 30 | 1 << 27)                # STREAM_RX: look up, by the byte, for machine 0
sim.host.set_enabled(1)
sim.run(200)
print(sim.out[-1] >> 8 == table[0])                             # the last byte shown is the one at address 0
```

`store_write` and `store_read` are the host's own access, `store_page`
and `page_load` the pages, `stream_tx` and `stream_rx` the streams,
`look_up` the looking up, with `writes=True` for writing at an address
too (`sw/mimic/store.py`, at its end).

The memory does one thing in a clock. When several are waiting, the order
is: the host's write, the fetch for the host's next read, a page word, a
word arriving from an RX FIFO (a program's write at an address among
them), the word for a look-up, a word for a TX
FIFO.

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
`SMx_PINCTRL`, `SMx_EXTCTRL`, `SMx_WDT_LIMIT`, `INPUT_SYNC_BYPASS`, `INTE`, `SYSCFG`, the three
`PAD_*_INV`, `PIN_MATCH`, `PIN_MATCH_B`, `CODER_CTRL`, the `CRC_POLY`, `CRC_RES`, `CRC_INIT` and
`CRC_CTRL` registers) and `IMEM_DATA` are held in latches, written through a small
sequencer (see `docs/architecture.md`). Such a write takes effect two clocks
after the bus write instead of one. The sequencer takes one write at a time
and is busy for two clocks after it has taken one.

Two host writes never meet there: over SPI the port never gives two
words within three clocks of each other (proven), and words to these
registers are 64 clocks apart at the fastest (a program word of two
bytes; `test/wait_bursts.py` measures it). (Words to a FIFO on four
data lines can follow each other after eight clocks, but the FIFOs are
not behind the sequencer.) But the store's page swaps use the same sequencer
(32 words, one every three clocks), and a host write can arrive while it
is busy with a page word. Such a write is not lost. It waits, the store's
engine stands back, and the write is made in the first clock the
sequencer is free: one or two clocks later than usual. Nothing is asked
of the host for this over SPI. (At the register bus itself, as in a
simulation without the SPI port, the host must leave its address and
data where they are while its write waits, and a new access in those
clocks takes the waiting write's place. There a host can also write
twice within two clocks, which SPI cannot: the second of two such writes
of its own is refused, as it always was. The two clocks count from the
clock the sequencer took the first write, which for a write that waited
is a clock or two after the host made it.)

Until December 12 such a write was dropped, with nothing to tell the
host: with one machine swapping pages without pause, half of the
host's configuration writes were lost and a program loaded into another
machine came out wrong. A review found it
([verification.md](verification.md), layer 5, `host_writes_while_a_machine_swaps_pages`).

`CTRL`, `IRQ`, `IRQ_FORCE`, `FDEBUG`, `IMEM_PTR`,
`SMx_INSTR` and the FIFOs are ordinary registers and act on the next clock.

### SPI framing

`{W, ADDR[6:0]}` then data words, least significant byte first, repeated while
chip select is low. Four bytes per word, except `IMEM_DATA` (two) and the FIFO
registers (`HOSTW`). MISO returns `{TX not full [3:0], RX not empty [3:0]}`
during the command byte.

**How fast.** The chip samples SCK, chip select and MOSI with its own
clock, so the limits are in chip clocks. At 48 MHz a clock is 20.8 ns.

| Transaction | SCK at most | Each half of SCK | At 48 MHz | At 40 MHz |
| --- | --- | --- | --- | --- |
| Any (reads, or writes whose status byte is wanted) | an eighth of the chip clock | at least four clocks | 6 MHz | 5 MHz |
| One that only writes | a sixth of the chip clock | at least three clocks | 8 MHz | 6.7 MHz |
| One that only writes, with the spike filter switched off (`SYSCFG.HOSTFILT_OFF`) | a quarter of the chip clock | at least two clocks | 12 MHz | 10 MHz |

In all three, SCK is low while chip select moves, chip select keeps the same
distance from an SCK edge as SCK's halves, and MOSI changes only while SCK
is low. Between two transactions chip select stays high for at least three
clocks (two with the filter off).

Why writes may go faster: the limit of an eighth comes from MISO. The chip
moves MISO three clocks after it sees SCK fall, and the host needs the bit
before SCK rises again. A write needs nothing from MISO. To take a bit
from MOSI the chip only has to see SCK low and then high.

**The spike filter.** On a board the wires of the port run side by side,
and a change of level on one puts a short spike on its neighbours. A spike
on SCK that the chip takes for a clock edge shifts every later bit of the
transaction. One on chip select begins the transaction again. On the FPGA
board that made 20 of 50 program reads wrong, until the two wires were
moved apart ([the board page](../flow/fpga/de10_standard/README.md), "On
the board").

So the chip does not believe one sample of SCK or of chip select. The
level it works with changes only when two samples in a row agree on the
new level. A spike shorter than one chip clock is in one sample at the
most, so it cannot make an edge. The data lines are read one clock after
SCK is first seen high, when a spike set off by that edge is over.

What the filter costs:

- Reads: nothing. The limit stays an eighth. The chip puts the next bit
  on MISO as soon as it sees SCK low once, without waiting for the second
  sample, and takes it back if the second sample says that was a spike. A
  host looks at MISO only when SCK rises, so it never sees those clocks.
- Writes: one clock in each half of SCK. Two samples of a level need a
  level that lasts longer than two clocks, so the rule is three, a sixth
  of the clock. Without the filter one sample is enough and the rule is
  two clocks, a quarter.

A host on short, clean wires that wants the quarter sets
`SYSCFG.HOSTFILT_OFF` (bit 4): one write, and the port is the port
without a filter. The filter is on from reset, because a host on poor
wires could not rely on the write that would switch it on.

What the filter promises, exactly. Call a sample that shows the wrong
level a bad sample.

1. **A spike never makes an edge**, as long as no two bad samples are in
   a row. So spikes on chip select during a transaction never begin it
   again, and spikes on SCK never add a clock.
2. **A level is seen when two samples in a row show it.** On a clean
   wire that takes a level longer than two clocks, which is the rule of
   three above. On a wire with spikes of its own, a level five clocks
   long still holds two good samples in a row, wherever one bad sample
   falls in it.
3. **A shorter level with a spike in it can be lost.** Example: SCK at a
   sixth of the clock is high for three samples. If the middle one is bad
   the chip sees high, low, high, never two alike, and that bit is gone.

What follows for a host:

| The wires | What to do |
| --- | --- |
| Clean | The table above: an eighth to read, a sixth to write |
| Spikes on chip select or the data lines, from the clock's edges | The same. Chip select is low for the whole transaction, so point 1 covers it; the data lines are read after the spike |
| Spikes on SCK itself | SCK at a tenth of the chip's clock or slower, for reads and writes: five clocks to each level |

The filter does not cure a disturbance that lasts a clock or longer, two
bad samples in a row, or a spike in every second sample of a level. And a
pause between two transactions of one clock is, to the filter, a spike: the
two run into one. Two clocks may be enough or not, depending on where the
chip samples them. Three always are.

Every case of points 1 to 3 was tried: all signals and all patterns of
bad samples up to 13 samples long, on the rule itself
(`sw/tests/test_spike_filter_rule.py`), and the cases that matter on the
whole chip through its pins (`test/filter_frames.py`): a spike at every
place in a five-clock level, in a read and in a write; the lost bit of
point 3; pauses of 80, 60 and 25 ns.

The price: at the faster speed MISO means nothing, the status byte
included. A host that wants the status byte sends one byte at the slower
speed (`SpiBus.poll()`); `mimic.spi.SpiBus` does the bookkeeping when it
is given a second, faster exchange function for writes.

**Four data lines.** A FIFO is where a host moves bulk data, and one line
carries one bit to an SPI clock. With `SYSCFG.HOSTNIB_W` set, the data of a
write to a FIFO register (`SMx_TXF`, `SMx_RXF`) travels four bits to a
clock; with `SYSCFG.HOSTNIB_R` set, so does the data of a read. Each byte is
two clocks, its high half first. The bytes and their order are as on one
line.

| | Bit 3 | Bit 2 | Bit 1 | Bit 0 |
| --- | --- | --- | --- | --- |
| Write (`HOSTNIB_W`): the host drives | `ui[5]` (pin 13 in) | `ui[4]` (pin 12 in) | `ui[3]` (pin 11 in) | `ui[2]` (MOSI) |
| Read (`HOSTNIB_R`): the chip drives | `uo[3]` (MISO) | `uo[2]` (pin 10 out) | `uo[1]` (pin 9 out) | `uo[0]` (pin 8 out) |

Example: the byte 0xA5 is written as 0xA on `ui[5:2]` at one rising edge
of SCK and 0x5 at the next.

What stays on one line: the command byte, the status byte that answers
it, and every register that is no FIFO, the program memory included. So a
host can always write `SYSCFG`, whatever it believes the mode to be.

What it costs: pins. While a read on four lines is in its data, `uo[2:0]`
carry the data and not pins 8 to 10 (or the interrupt), until three clocks
after chip select rises (the chip sees chip select through two
flip-flops, and the spike filter asks for a second sample; two clocks
with the filter off). At every other clock they are the machines': during writes,
during every other transaction, between transactions. During a write on four lines the
machines read the host's data on pins 11 to 13. A design that needs those
pins for a protocol leaves the bit clear, and nothing changes for it.

How fast: the limits above, per SPI clock. At 48 MHz that is 24 Mbit/s
read or written at an eighth of the clock, 32 Mbit/s written at a
sixth, and 48 Mbit/s written at a quarter with the spike filter off. It is not the bidirectional "quad SPI" of flash memories: the
four lines in and the four lines out are separate pins. A Pico drives it
from PIO; an SPI controller's quad mode does not without glue.

`mimic.spi.SpiBus` follows what is written to `SYSCFG` and picks the
exchange; `Sim(spi=True)` models it.

What it is for, in one example: the held-out round's audio session could
keep its stream fed at a third of the rate of the specification's own
example, because 8 channels of 32 bits at 48 kHz are 12.3 Mbit/s. A
32-bit word is then due about every 104 clocks at 40 MHz; on one line it takes 256 to
send, on four lines 64. [The audio comparison](../sw/tests/test_heldout_followup.py#L86-L110) runs that
session's program at the full rate with the host behind the port: on four
lines the clock on the wire never pauses and sigrok's decoder reads every
sample; on one line it pauses.

What this rests on. For each rule in the table, a proof on the Verilog
for every master that keeps it (tasks `prove`, `fastwrite` and
`fastwrite_off` of [the SPI proof](../verif/formal/spi.sby)), and a [whole-chip test through
the pins](../test/test.py) (`spi_clock_at_any_phase`, `spi_writes_at_a_sixth_of_the_clock`,
`spi_writes_at_a_quarter_of_the_clock`). For the filter, the same proofs,
in which every wire of the port may show a wrong level for one sample,
and `spikes_on_the_host_port`, which fails with the filter switched off.
For the four lines, the same proofs, which know the mode, and
`fifo_data_on_four_lines`. A host for the four lines exists as well: a
PIO program for a Raspberry Pi Pico (`sw/board/pio_port.py`), which the
reference model runs pin to pin against the Verilog
(`driven_by_a_pico_s_pio`).

Each rule leaves a clock to spare. In plain simulation reads still work
with three clocks to each half of SCK, writes with two and a half (with
the filter) and with one (without it):
[verification.md](verification.md), layer 5.

On a board: the Pico's program moved 200 random words over the four
lines with none wrong on the FPGA board (December 11, on the chip before
it had the filter). An earlier build with a filter of the same kind read
50 programs with none wrong on wires that gave one wrong in three
without it. This chip, with its filter, was on the board on December 13:
no value wrong with the filter on, and too few wrong with it off (4 in
1,800, then none in 18,000) for that to show the filter at work. How
fast either write rule can be driven has not been measured on a board.
