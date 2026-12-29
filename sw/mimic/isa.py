"""Mimic instruction set: encodings, field layouts and a disassembler.

The base instruction set is binary-compatible with the RP2040 PIO (16-bit
instructions, 3-bit opcode, 5-bit delay/side-set field, 8-bit argument).
Some of the RP2040's reserved encodings are adopted from the RP2350 (PIO
version 1). PULL PEEK is a Mimic extension enabled per machine. With that
feature off its encoding executes as a no-op like other reserved words.

    15 14 13 | 12 11 10  9  8 |  7  6  5  4  3  2  1  0
     opcode  | delay/side-set |        argument
"""

MASK32 = 0xFFFFFFFF

# ---- opcodes ---------------------------------------------------------------
OP_JMP, OP_WAIT, OP_IN, OP_OUT, OP_PUSHPULL, OP_MOV, OP_IRQ, OP_SET = range(8)
OP_NAMES = ["jmp", "wait", "in", "out", "push/pull", "mov", "irq", "set"]

PULL_PEEK = 0xA1                    # PUSHPULL argument when EXTCTRL.TX_PEEK is set

# ---- JMP conditions (arg[7:5]) --------------------------------------------
(JMP_ALWAYS, JMP_NOT_X, JMP_X_DEC, JMP_NOT_Y,
 JMP_Y_DEC, JMP_X_NE_Y, JMP_PIN, JMP_NOT_OSRE) = range(8)
JMP_COND_NAMES = ["", "!x", "x--", "!y", "y--", "x!=y", "pin", "!osre"]

# ---- WAIT sources (arg[6:5]) ----------------------------------------------
WAIT_GPIO, WAIT_PIN, WAIT_IRQ, WAIT_JMPPIN = range(4)

# ---- IN sources / MOV sources (3 bits) -------------------------------------
SRC_PINS, SRC_X, SRC_Y, SRC_NULL, SRC_RSVD4, SRC_STATUS, SRC_ISR, SRC_OSR = range(8)
IN_SRC_NAMES = ["pins", "x", "y", "null", "<rsvd4>", "status", "isr", "osr"]
MOV_SRC_NAMES = ["pins", "x", "y", "null", "<rsvd4>", "status", "isr", "osr"]

# ---- OUT destinations (arg[7:5]) ------------------------------------------
(OUT_PINS, OUT_X, OUT_Y, OUT_NULL,
 OUT_PINDIRS, OUT_PC, OUT_ISR, OUT_EXEC) = range(8)
OUT_DST_NAMES = ["pins", "x", "y", "null", "pindirs", "pc", "isr", "exec"]

# ---- MOV destinations (arg[7:5]) ------------------------------------------
(MOVD_PINS, MOVD_X, MOVD_Y, MOVD_PINDIRS,
 MOVD_EXEC, MOVD_PC, MOVD_ISR, MOVD_OSR) = range(8)
MOV_DST_NAMES = ["pins", "x", "y", "pindirs", "exec", "pc", "isr", "osr"]
MOV_OP_NONE, MOV_OP_INVERT, MOV_OP_REVERSE = 0, 1, 2

# ---- SET destinations (arg[7:5]) ------------------------------------------
SET_PINS, SET_X, SET_Y, SET_PINDIRS = 0, 1, 2, 4
SET_DST_NAMES = {0: "pins", 1: "x", 2: "y", 4: "pindirs"}

NOP = 0xA042  # mov y, y


def _field(name, value, maximum, minimum=0):
    # In MicroPython a bool is not an int, and flags are given as one.
    if not isinstance(value, (int, bool)) or not minimum <= value <= maximum:
        raise ValueError("%s must be an integer in %d..%d" % (name, minimum, maximum))
    return value


def encode(op, arg, delay_sideset=0):
    """Pack an instruction word."""
    _field("opcode", op, 7)
    _field("argument", arg, 255)
    _field("delay/side-set", delay_sideset, 31)
    return (op << 13) | (delay_sideset << 8) | arg


def encode_jmp(cond, addr, ds=0):
    return encode(OP_JMP, (_field("condition", cond, 7) << 5) | _field("address", addr, 31), ds)


def encode_wait(polarity, source, index, ds=0):
    _field("polarity", polarity, 1)
    _field("WAIT source", source, 3)
    _field("WAIT index", index, 31)
    return encode(OP_WAIT, (polarity << 7) | (source << 5) | index, ds)


def encode_in(source, bitcount, ds=0):
    _field("IN source", source, 7)
    _field("IN count", bitcount, 32, 1)
    return encode(OP_IN, (source << 5) | (bitcount & 31), ds)


def encode_out(dest, bitcount, ds=0):
    _field("OUT destination", dest, 7)
    _field("OUT count", bitcount, 32, 1)
    return encode(OP_OUT, (dest << 5) | (bitcount & 31), ds)


def encode_push(iffull=False, block=True, ds=0):
    _field("iffull", iffull, 1)
    _field("block", block, 1)
    return encode(OP_PUSHPULL, (iffull << 6) | (block << 5), ds)


def encode_peek(ds=0):
    return encode(OP_PUSHPULL, PULL_PEEK, ds)


def encode_pull(ifempty=False, block=True, ds=0):
    _field("ifempty", ifempty, 1)
    _field("block", block, 1)
    return encode(OP_PUSHPULL, 0x80 | (ifempty << 6) | (block << 5), ds)


def encode_mov(dest, op, source, ds=0):
    _field("MOV destination", dest, 7)
    _field("MOV operation", op, 3)
    _field("MOV source", source, 7)
    return encode(OP_MOV, (dest << 5) | (op << 3) | source, ds)


def encode_irq(clear, wait, index, ds=0):
    _field("clear", clear, 1)
    _field("wait", wait, 1)
    _field("IRQ index", index, 31)
    return encode(OP_IRQ, (clear << 6) | (wait << 5) | index, ds)


def encode_set(dest, data, ds=0):
    return encode(OP_SET, (_field("SET destination", dest, 7) << 5) | _field("SET data", data, 31), ds)


def irq_index(index5, sm):
    """Resolve a 5-bit IRQ index field to a flag number 0..7.

    Bit 4 selects 'rel' addressing: the state machine number is added to the
    two LSBs modulo 4, bit 2 is passed through unchanged.
    """
    if index5 & 0x10:
        return (index5 & 0x4) | (((index5 & 0x3) + sm) & 0x3)
    return index5 & 0x7


def rotl32(v, n):
    n &= 31
    v &= MASK32
    return ((v << n) | (v >> (32 - n))) & MASK32 if n else v


def rotr32(v, n):
    return rotl32(v, (32 - (n & 31)) & 31)


def bitrev32(v):
    return int(f"{v & MASK32:032b}"[::-1], 2)


def disassemble(word, sideset_count=0, side_en=False):
    """Return pioasm-style text for one instruction word.

    sideset_count is the PINCTRL.SIDESET_COUNT value (it includes the enable
    bit when side_en is set).
    """
    op = (word >> 13) & 7
    ds = (word >> 8) & 0x1F
    arg = word & 0xFF
    idx = arg & 0x1F
    hi = arg >> 5
    # Ignored bits cannot be recovered by assembling the mnemonic.
    # A raw word already contains its delay and side-set bits.
    sideset_count = min(sideset_count, 5)
    delay_bits = 5 - sideset_count
    if side_en and not ds & 16 and ds >> delay_bits:
        return f".word 0x{word:04x}"
    if op == OP_JMP:
        cond = JMP_COND_NAMES[hi]
        text = f"jmp {cond + ' ' if cond else ''}{idx}"
    elif op == OP_WAIT:
        pol = arg >> 7
        src = (arg >> 5) & 3
        if (src == WAIT_IRQ and idx & 8) or (src == WAIT_JMPPIN and idx > 3):
            return f".word 0x{word:04x}"
        if src == WAIT_IRQ:
            text = f"wait {pol} irq {idx & 7}{' rel' if idx & 0x10 else ''}"
        elif src == WAIT_JMPPIN:
            text = f"wait {pol} jmppin + {idx & 3}"
        else:
            text = f"wait {pol} {'gpio' if src == WAIT_GPIO else 'pin'} {idx}"
    elif op == OP_IN:
        if hi == SRC_RSVD4:
            return f".word 0x{word:04x}"
        text = f"in {IN_SRC_NAMES[hi]}, {idx or 32}"
    elif op == OP_OUT:
        text = f"out {OUT_DST_NAMES[hi]}, {idx or 32}"
    elif op == OP_PUSHPULL:
        if arg == PULL_PEEK:
            text = "pull peek"
        elif idx:
            return f".word 0x{word:04x}"
        elif arg & 0x80:
            text = f"pull {'ifempty ' if arg & 0x40 else ''}{'block' if arg & 0x20 else 'noblock'}"
        else:
            text = f"push {'iffull ' if arg & 0x40 else ''}{'block' if arg & 0x20 else 'noblock'}"
    elif op == OP_MOV:
        mop = (arg >> 3) & 3
        if mop == 3 or arg & 7 == SRC_RSVD4:
            return f".word 0x{word:04x}"
        prefix = ("", "!", "::")[mop]
        text = f"mov {MOV_DST_NAMES[hi]}, {prefix}{MOV_SRC_NAMES[arg & 7]}"
    elif op == OP_IRQ:
        if arg & 0x88 or hi == 3:
            return f".word 0x{word:04x}"
        else:
            mode = "clear" if arg & 0x40 else ("wait" if arg & 0x20 else "nowait")
            text = f"irq {mode} {idx & 7}{' rel' if idx & 0x10 else ''}"
    else:
        name = SET_DST_NAMES.get(hi)
        if not name:
            return f".word 0x{word:04x}"
        text = f"set {name}, {idx}"
    delay = ds & ((1 << delay_bits) - 1)
    if sideset_count:
        field = ds >> delay_bits
        if side_en:
            if field >> (sideset_count - 1):
                text += f" side {field & ((1 << (sideset_count - 1)) - 1)}"
        else:
            text += f" side {field}"
    if delay:
        text += f" [{delay}]"
    return text
