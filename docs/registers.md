# Register map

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
| 11 | `TXLINK` | The TX FIFO is fed by the RX FIFO of the machine before this one (machine 0: by machine 3's). One word moves in every clock in which that RX FIFO is not empty and this TX FIFO is not full, unless the host writes this `TXF` or reads that `RXF` in that clock (the host's access goes ahead and the link waits) or either FIFO is being flushed |
| 16 | `WDT_EN` | Enable the stall watchdog |
| 21:17 | `WDT_VEC` | Program counter loaded when the watchdog fires |
| 28:24 | `WDT_LOG2` | Timeout is 2^N ticks stalled on a WAIT or IRQ wait (N up to 23) |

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
`PAD_*_INV`) and `IMEM_DATA` are held in latches, written through a small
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
