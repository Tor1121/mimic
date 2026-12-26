"""Register map of the Mimic core: one source of truth for the model, the
host library and the RTL (src/mimic_regs.vh is generated from this file).

Registers are 32 bits wide and addressed by a 7-bit word address. Bit-field
layouts of the registers that exist on the RP2040 PIO are identical to the
RP2040's, so configuration words computed for a PIO state machine can be
written here unchanged.
"""

# ---- global registers -----------------------------------------------------
CTRL = 0x00               # [3:0] SM_ENABLE  [7:4] SM_RESTART(sc)  [11:8] CLKDIV_RESTART(sc)
FSTAT = 0x01              # [27:24] TXEMPTY [19:16] TXFULL [11:8] RXEMPTY [3:0] RXFULL
FDEBUG = 0x02             # w1c: [31:28] WDT [27:24] TXSTALL [19:16] TXOVER [11:8] RXUNDER [3:0] RXSTALL
FLEVEL = 0x03             # 4 bits per FIFO: {RX3,TX3,RX2,TX2,RX1,TX1,RX0,TX0}
IRQ = 0x04                # [7:0] flags, write 1 to clear
IRQ_FORCE = 0x05          # [7:0] write 1 to set
INPUT_SYNC_BYPASS = 0x06  # [15:0] per pad
DBG_PADOUT = 0x07         # [15:0] pad output latches
DBG_PADOE = 0x08          # [7:0] pad output enables
DBG_CFGINFO = 0x09        # [31:24] VERSION [22:16] IMEM_WORDS per machine [11:8] SM_COUNT [5:0] FIFO_DEPTH
INTR = 0x0A               # raw: [15:12] WDT [11:8] SM IRQ flags 3..0 [7:4] TXNFULL [3:0] RXNEMPTY
INTE = 0x0B               # enable mask for the host interrupt pin
SYSCFG = 0x0C             # [4] HOSTFILT_OFF  [3] HOSTNIB_R  [2] HOSTNIB_W  [1] IRQ_PIN_EN  [0] LOOPBACK
PINS = 0x0D               # [31:0] pin vector as the state machines see it
ID = 0x0E                 # constant 0x4D494D43 ("MIMC")
IMEM_PTR = 0x0F           # [11:8] which machines' memories a write goes to  [4:0] word address
IMEM_DATA = 0x10          # [15:0] write-only: instruction to the selected memories; address post-increments
PAD_OUT_INV = 0x11        # [15:0] invert the level driven on a pad
PAD_OE_INV = 0x12         # [7:0] invert the output enable of a bidirectional pad
PAD_IN_INV = 0x13         # [15:0] invert what the state machines read from a pad
CRC_POLY_A = 0x14         # CRC unit, set A: polynomial, left-aligned (write only)
CRC_RES_A = 0x15          #   residue CRC_OK compares with, left-aligned (write only)
CRC_POLY_B = 0x16         # set B
CRC_RES_B = 0x17
CRC_CTRL = 0x18           # [0] INIT_ONES [1] SEND_INV [2] USE_INIT for A, [10:8] likewise for B. Read also [18:16] virtual pins 26..24
CRC_REG = 0x19          # [31:0] the CRC register (read only)
CODER_CTRL = 0x1A         # line coder: [0] NRZI [3:1] STUFF [4] IDLE [5] PAIR_EN [9:6] PAIR [10] MANCH [11] LEVELS
STORE_PTR = 0x1B          # the store: [9:0] word address of the host's next access
STORE_DATA = 0x1C         #   write: the word goes there; read: the word there; the address then goes up by one
PAGE_LOAD = 0x1D          #   write: [4:0] page [9:8] machine: swap that machine to that page; read: [3:0] machines waiting for a swap or in one
STREAM_TX = 0x1E          #   [9:0] next address [25:16] end (first address not sent) [29:28] machine [31] running
STREAM_RX = 0x1F          #   the same, from a machine's RX queue into the store
STREAM_WIDE_LSB = 27      #   STREAM_TX pairs, low half first. RUN with start == end takes all 512 pairs
STREAM_LOOK_LSB = 30      #   STREAM_RX only: looking up. Each word the machine pushes is an address; the store's word there goes to that machine's TX queue
STREAM_BYTES_LSB = 27     #   with LOOK: the address counts bytes (eleven bits), and the answer is the byte
STREAM_WRITES_LSB = 26    #   with LOOK and without BYTES: a pushed word with its bit 26 set is no question but a write
LOOK_WRITE_LSB = 26       #   in such a word: [26] write, [25:16] address, [15:0] the word to store there
PIN_MATCH = 0x60          # [15:0] levels [31:16] which pads count. Pin 26 reads 1 when every pad that counts had its level a clock ago; with no pad counting it reads 0
PIN_MATCH_MASK_LSB = 16
CRC_INIT_A = 0x61         # left-aligned start value (write only). USE_INIT takes precedence over INIT_ONES
CRC_INIT_B = 0x62
PIN_MATCH_B = 0x67        # same format and delay as PIN_MATCH, read on input pin 30
MATCH_IRQ = 0x6C          # [1:0] entering PIN_MATCH_B/A sets IRQ 1/0. Writes with higher bits set are ignored.
PAGE_ORDER = 0x6B        # bit 0 selects round-robin page grants. Reset to lowest first.
MRX_CLOCK = 0x69         # 0 for 40 MHz, 1 for 48 MHz, 2 for 48 MHz with tracking. Bit 0 wins.
CRC_ROUTE = 0x63          # machine mask for the second CRC. Read also its controls in bits 18..16
CRC_AUX = 0x64            # second accumulator, left aligned, read only
STORE_BANK = 0x66         # [3:0] page, RX/lookup, TX and host each select a bank of 1,024 words

ID_VALUE = 0x4D494D43

IMEM_WORDS = 32            # instruction words per state machine
IMEM_PTR_ADDR_LSB = 0      # [4:0]
IMEM_PTR_MASK_LSB = 8      # [11:8] one bit per machine; all set after reset
VERSION = 0x01

# ---- per state machine block ----------------------------------------------
SM_BASE = 0x20
SM_STRIDE = 0x10
SM_CLKDIV = 0x0           # [31:16] INT [15:8] FRAC
SM_EXECCTRL = 0x1         # RP2040 layout
SM_SHIFTCTRL = 0x2        # RP2040 layout
SM_ADDR = 0x3             # [4:0] program counter (read only)
SM_INSTR = 0x4            # read: current instruction; write: execute immediately
SM_PINCTRL = 0x5          # RP2040 layout
SM_TXF = 0x6              # write: push TX FIFO
SM_RXF = 0x7              # read: pop RX FIFO
SM_EXTCTRL = 0x8          # extensions, see below
SM_DBG_X = 0x9
SM_DBG_Y = 0xA
SM_DBG_ISR = 0xB
SM_DBG_OSR = 0xC
SM_DBG_STATE = 0xD        # [27] FORCED [26] PHASE [25] EXEC_VALID [20:16] DELAY [13:8] OSR_CNT [5:0] ISR_CNT
SM_WDT_LIMIT = 0xE        # [23:0] stalled ticks minus one for WDT_EXACT (write only)


def sm_reg(sm, offset):
    return SM_BASE + SM_STRIDE * sm + offset


# ---- CTRL -----------------------------------------------------------------
CTRL_SM_ENABLE_LSB = 0
CTRL_SM_RESTART_LSB = 4
CTRL_CLKDIV_RESTART_LSB = 8

# ---- FSTAT / FDEBUG nibble positions -------------------------------------
FSTAT_RXFULL_LSB = 0
FSTAT_RXEMPTY_LSB = 8
FSTAT_TXFULL_LSB = 16
FSTAT_TXEMPTY_LSB = 24
FDEBUG_RXSTALL_LSB = 0
FDEBUG_RXUNDER_LSB = 8
FDEBUG_TXOVER_LSB = 16
FDEBUG_TXSTALL_LSB = 24
FDEBUG_WDT_LSB = 28

# ---- SMx_EXECCTRL (RP2040) -------------------------------------------------
EXECCTRL_STATUS_N_LSB = 0          # [3:0]
EXECCTRL_STATUS_SEL_LSB = 4        # 0: TX level < N, 1: RX level < N
EXECCTRL_WRAP_BOTTOM_LSB = 7       # [11:7]
EXECCTRL_WRAP_TOP_LSB = 12         # [16:12]
EXECCTRL_OUT_STICKY_LSB = 17       # bits 23..17 require PIO_COMPAT.OUTPUTS
EXECCTRL_INLINE_OUT_EN_LSB = 18    # qualify OUT, also MOV PINS with MEASURED
EXECCTRL_OUT_EN_SEL_LSB = 19       # [23:19] index in the shifted field
EXECCTRL_JMP_PIN_LSB = 24          # [28:24]
EXECCTRL_SIDE_PINDIR_LSB = 29
EXECCTRL_SIDE_EN_LSB = 30
EXECCTRL_EXEC_STALLED_LSB = 31     # read only
EXECCTRL_RESET = 0x0001F000
EXECCTRL_WMASK = 0x7F01FF9F        # implemented, writable bits

# ---- SMx_SHIFTCTRL (RP2040) ------------------------------------------------
SHIFTCTRL_AUTOPUSH_LSB = 16
SHIFTCTRL_AUTOPULL_LSB = 17
SHIFTCTRL_IN_SHIFTDIR_LSB = 18     # 1: shift right
SHIFTCTRL_OUT_SHIFTDIR_LSB = 19    # 1: shift right
SHIFTCTRL_PUSH_THRESH_LSB = 20     # [24:20], 0 means 32
SHIFTCTRL_PULL_THRESH_LSB = 25     # [29:25], 0 means 32
SHIFTCTRL_FJOIN_TX_LSB = 30
SHIFTCTRL_FJOIN_RX_LSB = 31
SHIFTCTRL_RESET = 0x000C0000
SHIFTCTRL_WMASK = 0xFFFF0000

# ---- SMx_PINCTRL (RP2040) --------------------------------------------------
PINCTRL_OUT_BASE_LSB = 0           # [4:0]
PINCTRL_SET_BASE_LSB = 5           # [9:5]
PINCTRL_SIDESET_BASE_LSB = 10      # [14:10]
PINCTRL_IN_BASE_LSB = 15           # [19:15]
PINCTRL_OUT_COUNT_LSB = 20         # [25:20]
PINCTRL_SET_COUNT_LSB = 26         # [28:26]
PINCTRL_SIDESET_COUNT_LSB = 29     # [31:29]
PINCTRL_RESET = 0x14000000

CLKDIV_RESET = 0x00010000
CLKDIV_WMASK = 0xFFFFFF00

# ---- SMx_EXTCTRL (Mimic extensions) ---------------------------------------
EXTCTRL_HOSTW_LSB = 8              # [9:8] host FIFO access width: 0=32 bit, 1=8 bit, 2=16 bit
EXTCTRL_HOSTRX_TOP_LSB = 10        # narrow host reads take the top bytes of the RX word
EXTCTRL_TXLINK_LSB = 11            # TX FIFO is fed by the RX FIFO of the machine before this one (not machine 0)
EXTCTRL_CRC_LSB = 12               # one-bit IN and OUT of this machine go through the CRC unit
EXTCTRL_EDGESYNC_LSB = 13          # the clock divider restarts, half a period before its next tick, when the first IN pin changes
EXTCTRL_CODER_LSB = 14             # one-bit IN PINS and OUT PINS of this machine go through its line coder
EXTCTRL_STATIRQ_LSB = 15           # STATUS is also all-ones while an IRQ flag is raised ...
EXTCTRL_WDT_EN_LSB = 16            # stall watchdog enable
EXTCTRL_WDT_VEC_LSB = 17           # [21:17] program counter loaded on timeout
EXTCTRL_STATIRQ_SEL_LSB = 22       # [23:22] ... which one: flag 4 + this
EXTCTRL_WDT_LOG2_LSB = 24          # [28:24] timeout = 2**N consecutive stalled ticks (N <= 23)
EXTCTRL_PAGES_LSB = 29             # the machine may ask for a page of the store by writing pins 27..31 (the bit is kept by the store's engine, not in this register's latches)
EXTCTRL_WDT_EXACT_LSB = 30         # use SM_WDT_LIMIT in place of WDT_LOG2
EXTCTRL_TX_PEEK_LSB = 31           # enable PULL PEEK, arg 0xA1
EXTCTRL_RESET = 0x00000000
EXTCTRL_WMASK = 0xDFFFFF00

SYSCFG_LOOPBACK_LSB = 0
SYSCFG_IRQ_PIN_EN_LSB = 1          # drive the host interrupt on uo_out[2] instead of pin 10
SYSCFG_HOSTNIB_W_LSB = 2           # the host writes FIFO data four bits to an SPI clock, on ui_in[5:2]
SYSCFG_HOSTNIB_R_LSB = 3           # the host reads FIFO data four bits to an SPI clock, on uo_out[3:0]
SYSCFG_HOSTFILT_OFF_LSB = 4        # switch off the host port's spike filter: SCK and CSn are taken as sampled, not after two samples alike
SYSCFG_WMASK = 0x0000001F

INTE_WMASK = 0x0000FFFF

def is_sequenced(addr, n_sm=4):
    """True for registers kept in latches behind the write sequencer: the
    per-machine configuration, the pad and interrupt configuration, and the
    instruction memories. A write to one of them takes effect two clocks after
    the bus write instead of one. The sequencer is busy for two clocks after
    it has taken a write: a host write arriving then waits and is made again
    by the store (sw/mimic/store.py), a clock or two later. (Two host writes
    never meet: the SPI port never gives two words within three clocks.)"""
    if addr >= SM_BASE:
        i, off = divmod(addr - SM_BASE, SM_STRIDE)
        if i < n_sm:
            return off in (SM_CLKDIV, SM_EXECCTRL, SM_SHIFTCTRL, SM_PINCTRL, SM_EXTCTRL, SM_WDT_LIMIT)
    return addr in (INPUT_SYNC_BYPASS, INTE, SYSCFG, PAD_OUT_INV, PAD_OE_INV, PAD_IN_INV,
                    IMEM_DATA, CRC_POLY_A, CRC_RES_A, CRC_POLY_B, CRC_RES_B, CRC_INIT_A, CRC_INIT_B,
                    CRC_CTRL, CODER_CTRL, PIN_MATCH, PIN_MATCH_B)


# Number of bytes the host interface transfers per access (default 4).
BYTE_WIDTH = {IMEM_DATA: 2}

# ---- pin vector -------------------------------------------------------------
N_PADS = 16        # pins 0..7 = uio[7:0] (bidirectional), 8..15 = ui_in (in) / uo_out (out)
N_OE = 8           # only the bidirectional pads have an output enable
VPIN_IRQ_LSB = 16  # pins 16..23 read the eight IRQ flags
# Pins 24..26 belong to the CRC unit. Written (OUT/SET/MOV PINS, side-set) they
# are its controls; read, they are its outputs. Pins 27..31 read 0 (reserved).
VPIN_CRC_LSB = 24
VPIN_CRC_COUNT = 3
VPIN_CRC_EN = 24       # out: low holds the register at its start value; high lets one-bit shifts step it
VPIN_CRC_SEND = 25     # out: a one-bit OUT sends the register's top bit and shifts it out
VPIN_CRC_SET = 26      # out: parameter set, 0 = A, 1 = B
VPIN_CRC_OK = 24       # in: the register equals the selected set's residue
VPIN_CRC_BIT = 25      # in: the bit CRC_SEND sends next
CRC_CTRL_WMASK = 0x0707
CODER_CTRL_WMASK = 0x0FFF
CODER_NRZI_LSB = 0                 # a 0 is a change of level, a 1 is none
CODER_STUFF_LSB = 1                # [3:1] a stuff bit after this many ones in a row; 0: no stuffing
CODER_IDLE_LSB = 4                 # the level of the first line when nothing is being sent
CODER_PAIR_EN_LSB = 5              # pin 27 reads "the pair is driven"
CODER_PAIR_LSB = 6                 # [9:6] the pad of the pair's first line; the second is the next pad
CODER_MANCH_LSB = 10               # Manchester: a sent bit is two ticks, the pair inverted for the second (1: low, then high)
CODER_LEVELS_LSB = 11              # stuffing counts equal levels of either kind, and the stuff bit is the opposite level (CAN)
VPIN_LINE = 27
VPIN_MATCH_B = 30
VPIN_AUX_OK = 28
VPIN_AUX_BIT = 29
VPIN_MATCH = 26        # in: the pads named in PIN_MATCH all had their levels, a clock ago


# Optional RP2040 behaviours. A single write selects the required subset.
PIO_COMPAT = 0x6A
PIO_COMPAT_OUTPUTS_LSB = 0
PIO_COMPAT_MOV_LSB = 1
PIO_COMPAT_IGNORE_DELAY_LSB = 2
PIO_COMPAT_PAD_INPUTS_LSB = 3
PIO_COMPAT_INPUT_STAGE_LSB = 4
PIO_COMPAT_MEASURED_LSB = 6
PIO_COMPAT_V0_LSB = 7
PIO_COMPAT_WMASK = 0xDF
EXECCTRL_OUT_WMASK = 0x00FE0000


def verilog_header():
    """Text of src/mimic_regs.vh."""
    lines = ["// Generated by `python -m mimic.regs`; do not edit by hand.",
             "// Register map, shared with the Python model (sw/mimic/regs.py).", ""]
    for name, value in globals().items():
        if not name.isupper() or not isinstance(value, int):
            continue
        if name.endswith("_LSB") or name.startswith("VPIN_") or name in ("N_PADS", "N_OE"):
            lines.append(f"localparam integer {name} = {value};")
        elif name.startswith("SM_") and name not in ("SM_BASE", "SM_STRIDE"):
            lines.append(f"localparam [3:0]  A_{name} = 4'h{value:X};")
        elif name in ("SM_BASE", "SM_STRIDE"):
            lines.append(f"localparam [6:0]  A_{name} = 7'h{value:02X};")
        elif name.endswith(("_RESET", "_WMASK", "_VALUE")):
            lines.append(f"localparam [31:0] {name} = 32'h{value:08X};")
        elif name == "VERSION":
            lines.append(f"localparam [7:0]  {name} = 8'h{value:02X};")
        else:
            lines.append(f"localparam [6:0]  A_{name} = 7'h{value:02X};")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(verilog_header(), end="")
