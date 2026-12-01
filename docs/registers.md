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
| 0x09 | `DBG_CFGINFO` | [31:24] VERSION [22:16] IMEM_SIZE [11:8] SM_COUNT [5:0] FIFO_DEPTH |
| 0x0A | `INTR` | raw: [15:12] WDT [11:8] SM IRQ flags 3..0 [7:4] TXNFULL [3:0] RXNEMPTY |
| 0x0B | `INTE` | enable mask for the host interrupt pin |
| 0x0C | `SYSCFG` | [1] IRQ_PIN_EN  [0] LOOPBACK |
| 0x0D | `PINS` | [31:0] pin vector as the state machines see it |
| 0x0E | `ID` | constant 0x4D494D43 ("MIMC") |
| 0x0F | `IMEM_PTR` | [5:0] instruction memory pointer |
| 0x10 | `IMEM_DATA` | [15:0] instruction at IMEM_PTR; pointer post-increments |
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
| 5:0 | `PROG_BASE` | Start of this machine's 32-word program window in the 64-word memory |
| 9:8 | `HOSTW` | Bytes the host moves per FIFO word: 0 = four, 1 = one, 2 = two. A narrow word written to TX is repeated to fill 32 bits (as a narrow bus write is on the RP2040), so it is at the right end for either shift direction |
| 10 | `HOSTRX_TOP` | Narrow reads of RX return the top bytes of the word instead of the low ones (for programs that shift right) |
| 16 | `WDT_EN` | Enable the stall watchdog |
| 21:17 | `WDT_VEC` | Program counter loaded when the watchdog fires |
| 28:24 | `WDT_LOG2` | Timeout is 2^N ticks stalled on a WAIT or IRQ wait (N up to 23) |

### SPI framing

`{W, ADDR[6:0]}` then data words, least significant byte first, repeated while
chip select is low. Four bytes per word, except `IMEM_DATA` (two) and the FIFO
registers (`HOSTW`). MISO returns `{TX not full [3:0], RX not empty [3:0]}`
during the command byte.
