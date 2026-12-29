"""A pioasm-compatible assembler.

Accepts the same source language as the Raspberry Pi `pioasm` tool for PIO
version 0 programs, plus the version 1 instructions this chip implements
(`mov pindirs, ...` and `wait ... jmppin`). The output of this assembler is
checked word-for-word against the real pioasm in sw/tests/test_asm_vs_pioasm.py.

    from mimic.asm import assemble
    prog = assemble(open("uart_tx.pio").read())["uart_tx"]
    prog.instructions   # list of 16-bit words
"""

import re
from dataclasses import dataclass

from . import isa
from .program import Program


class AsmError(Exception):
    def __init__(self, message, line=None):
        self.line = line
        super().__init__(f"line {line}: {message}" if line else message)


# --------------------------------------------------------------------------
# Lexer
# --------------------------------------------------------------------------
_TOKEN_RE = re.compile(r"""
    (?P<ws>[ \t\r]+)
  | (?P<comment>(;|//)[^\n]*)
  | (?P<hex>0[xX][0-9a-fA-F]+)
  | (?P<bin>0[bB][01]+)
  | (?P<float>[0-9]*\.[0-9]+)
  | (?P<int>[0-9]+)
  | (?P<directive>\.[A-Za-z_][A-Za-z0-9_]*)
  | (?P<id>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<op>::|!=|--|<<|>>|[,:\[\]()+\-*/|&^!~<=])
""", re.VERBOSE)

KEYWORDS = {
    "jmp", "wait", "in", "out", "push", "pull", "mov", "irq", "set", "nop",
    "public", "optional", "opt", "side", "sideset", "side_set", "pin", "gpio",
    "osre", "pins", "null", "pindirs", "x", "y", "pc", "exec", "isr", "osr",
    "status", "block", "noblock", "iffull", "ifempty", "rel", "clear",
    "nowait", "jmppin", "next", "prev", "txrx", "tx", "rx", "txput", "txget",
    "putget", "one", "zero", "rp2040", "rp2350", "rxfifo", "txfifo", "left",
    "right", "auto", "manual",
}


@dataclass
class Tok:
    kind: str     # 'num' | 'id' | 'kw' | 'op' | 'directive' | 'float'
    text: str
    value: object = None


def _strip_blocks(source):
    """Remove /* */ comments and '% lang { ... %}' code blocks, keeping newlines."""
    def blank(m):
        return re.sub(r"[^\n]", " ", m.group(0))
    source = re.sub(r"/\*.*?\*/", blank, source, flags=re.S)
    source = re.sub(r"^[ \t]*%[^\n{]*\{.*?%\}", blank, source, flags=re.S | re.M)
    return source


def _lex_line(text, lineno):
    toks = []
    pos = 0
    while pos < len(text):
        m = _TOKEN_RE.match(text, pos)
        if not m:
            raise AsmError(f"invalid character {text[pos]!r}", lineno)
        pos = m.end()
        kind = m.lastgroup
        s = m.group(kind)
        if kind in ("ws", "comment"):
            continue
        if kind == "hex":
            toks.append(Tok("num", s, int(s, 16)))
        elif kind == "bin":
            toks.append(Tok("num", s, int(s[2:], 2)))
        elif kind == "int":
            toks.append(Tok("num", s, int(s)))
        elif kind == "float":
            toks.append(Tok("float", s, float(s)))
        elif kind == "id":
            low = s.lower()
            if low == "one":
                toks.append(Tok("num", s, 1))
            elif low == "zero":
                toks.append(Tok("num", s, 0))
            elif low in KEYWORDS:
                toks.append(Tok("kw", low))
            else:
                toks.append(Tok("id", s))
        elif kind == "directive":
            toks.append(Tok("directive", s.lower()))
        else:
            toks.append(Tok("op", s))
    return toks


# --------------------------------------------------------------------------
# Expressions (resolved lazily so labels can be used before they are defined)
# --------------------------------------------------------------------------
_BINOPS = [  # lowest precedence first
    ("|",), ("^",), ("&",), ("<<", ">>"), ("+", "-"), ("*", "/"),
]


class _Parser:
    def __init__(self, toks, lineno):
        self.toks = toks
        self.i = 0
        self.line = lineno

    def peek(self, k=0):
        j = self.i + k
        return self.toks[j] if j < len(self.toks) else None

    def at_end(self):
        return self.i >= len(self.toks)

    def next(self):
        t = self.peek()
        if t is None:
            raise AsmError("unexpected end of line", self.line)
        self.i += 1
        return t

    def is_op(self, text, k=0):
        t = self.peek(k)
        return t is not None and t.kind == "op" and t.text == text

    def is_kw(self, *names, k=0):
        t = self.peek(k)
        return t is not None and t.kind == "kw" and t.text in names

    def accept_op(self, text):
        if self.is_op(text):
            self.i += 1
            return True
        return False

    def accept_kw(self, *names):
        if self.is_kw(*names):
            return self.next().text
        return None

    def expect_op(self, text):
        if not self.accept_op(text):
            got = self.peek().text if self.peek() else "end of line"
            raise AsmError(f"expected '{text}', got '{got}'", self.line)

    def expect_kw(self, *names):
        kw = self.accept_kw(*names)
        if kw is None:
            got = self.peek().text if self.peek() else "end of line"
            raise AsmError(f"expected one of {', '.join(names)}; got '{got}'", self.line)
        return kw

    def comma(self):
        self.accept_op(",")

    # expression -> nested tuples, evaluated by _eval()
    def expression(self, level=0):
        if level == len(_BINOPS):
            return self.unary()
        left = self.expression(level + 1)
        while True:
            t = self.peek()
            if t is not None and t.kind == "op" and t.text in _BINOPS[level]:
                self.i += 1
                right = self.expression(level + 1)
                left = ("bin", t.text, left, right)
            else:
                return left

    def unary(self):
        if self.accept_op("-"):
            return ("neg", self.unary())
        if self.accept_op("::"):
            return ("rev", self.unary())
        return self.value()

    def value(self):
        t = self.next()
        if t.kind == "num":
            return ("num", t.value)
        if t.kind == "id":
            return ("sym", t.text)
        if t.kind == "op" and t.text == "(":
            e = self.expression()
            self.expect_op(")")
            return e
        raise AsmError(f"expected a value, got '{t.text}'", self.line)


def _eval(expr, symbols, line, _stack=()):
    kind = expr[0]
    if kind == "num":
        return expr[1]
    if kind == "sym":
        name = expr[1]
        if name in _stack:
            raise AsmError(f"circular definition of '{name}'", line)
        if name not in symbols:
            raise AsmError(f"undefined symbol '{name}'", line)
        v = symbols[name]
        if isinstance(v, tuple):
            v = _eval(v, symbols, line, _stack + (name,))
        return v
    if kind == "neg":
        return -_eval(expr[1], symbols, line, _stack)
    if kind == "rev":
        return isa.bitrev32(_eval(expr[1], symbols, line, _stack))
    _, op, a, b = expr
    a = _eval(a, symbols, line, _stack)
    b = _eval(b, symbols, line, _stack)
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "*":
        return a * b
    if op == "/":
        if b == 0:
            raise AsmError("division by zero", line)
        return a // b
    if op == "|":
        return a | b
    if op == "&":
        return a & b
    if op == "^":
        return a ^ b
    if op == "<<":
        return a << b
    return a >> b


# --------------------------------------------------------------------------
# Instruction parsing: each returns a closure that encodes once symbols exist
# --------------------------------------------------------------------------
_IN_SRC = {"pins": 0, "x": 1, "y": 2, "null": 3, "status": 5, "isr": 6, "osr": 7}
_OUT_DST = {"pins": 0, "x": 1, "y": 2, "null": 3, "pindirs": 4, "pc": 5, "isr": 6, "exec": 7}
_MOV_DST = {"pins": 0, "x": 1, "y": 2, "pindirs": 3, "exec": 4, "pc": 5, "isr": 6, "osr": 7}
_MOV_SRC = {"pins": 0, "x": 1, "y": 2, "null": 3, "status": 5, "isr": 6, "osr": 7}
_SET_DST = {"pins": 0, "x": 1, "y": 2, "pindirs": 4}


def _rng(value, lo, hi, what, line):
    if not lo <= value <= hi:
        raise AsmError(f"{what} must be in the range {lo}..{hi}, got {value}", line)
    return value


def _parse_instruction(p, mnemonic):
    """Return f(symbols) -> (opcode, arg)."""
    line = p.line

    if mnemonic == "nop":
        return lambda s: (isa.OP_MOV, (isa.MOVD_Y << 5) | isa.SRC_Y)

    if mnemonic == "jmp":
        cond = isa.JMP_ALWAYS
        if p.is_op("!") and p.is_kw("x", k=1):
            p.i += 2
            cond = isa.JMP_NOT_X
        elif p.is_op("!") and p.is_kw("y", k=1):
            p.i += 2
            cond = isa.JMP_NOT_Y
        elif p.is_op("!") and p.is_kw("osre", k=1):
            p.i += 2
            cond = isa.JMP_NOT_OSRE
        elif p.is_kw("x") and p.is_op("--", k=1):
            p.i += 2
            cond = isa.JMP_X_DEC
        elif p.is_kw("y") and p.is_op("--", k=1):
            p.i += 2
            cond = isa.JMP_Y_DEC
        elif p.is_kw("x") and p.is_op("!=", k=1) and p.is_kw("y", k=2):
            p.i += 3
            cond = isa.JMP_X_NE_Y
        elif p.is_kw("pin"):
            p.i += 1
            cond = isa.JMP_PIN
        p.comma()
        target = p.expression()
        return lambda s: (isa.OP_JMP,
                          (cond << 5) | _rng(_eval(target, s, line), 0, 31, "jmp target", line))

    if mnemonic == "wait":
        polarity = ("num", 1)
        if not p.is_kw("irq", "gpio", "pin", "jmppin"):
            polarity = p.value()
        src = p.expect_kw("irq", "gpio", "pin", "jmppin")
        if src == "jmppin":
            offset = ("num", 0)
            if p.accept_op("+"):
                offset = p.value()
            return lambda s: (isa.OP_WAIT,
                              (_rng(_eval(polarity, s, line), 0, 1, "wait polarity", line) << 7)
                              | (isa.WAIT_JMPPIN << 5)
                              | _rng(_eval(offset, s, line), 0, 3, "jmppin offset", line))
        if src == "irq" and p.is_kw("prev", "next"):
            raise AsmError("'irq prev/next' needs more than one PIO block; not supported", line)
        p.comma()
        index = p.value()
        rel = bool(p.accept_kw("rel")) if src == "irq" else False

        def enc(s):
            pol = _rng(_eval(polarity, s, line), 0, 1, "wait polarity", line)
            if src == "irq":
                idx = _rng(_eval(index, s, line), 0, 7, "irq number", line) | (0x10 if rel else 0)
                code = isa.WAIT_IRQ
            else:
                idx = _rng(_eval(index, s, line), 0, 31, "pin number", line)
                code = isa.WAIT_GPIO if src == "gpio" else isa.WAIT_PIN
            return isa.OP_WAIT, (pol << 7) | (code << 5) | idx
        return enc

    if mnemonic in ("in", "out"):
        table = _IN_SRC if mnemonic == "in" else _OUT_DST
        operand = table[p.expect_kw(*table)]
        p.comma()
        count = p.value()
        op = isa.OP_IN if mnemonic == "in" else isa.OP_OUT
        return lambda s: (op, (operand << 5)
                          | (_rng(_eval(count, s, line), 1, 32, "bit count", line) & 0x1F))

    if mnemonic in ("push", "pull"):
        # Contextual so existing labels named peek keep assembling.
        if mnemonic == "pull" and not p.at_end() and p.peek().text.lower() == "peek":
            p.next()
            return lambda s: (isa.OP_PUSHPULL, isa.PULL_PEEK)
        cond_kw = "iffull" if mnemonic == "push" else "ifempty"
        cond = bool(p.accept_kw(cond_kw))
        blk = p.accept_kw("block", "noblock")
        block = blk != "noblock"
        arg = (0x80 if mnemonic == "pull" else 0) | (int(cond) << 6) | (int(block) << 5)
        return lambda s: (isa.OP_PUSHPULL, arg)

    if mnemonic == "mov":
        dst = _MOV_DST[p.expect_kw(*_MOV_DST)]
        p.comma()
        mop = isa.MOV_OP_NONE
        if p.accept_op("!") or p.accept_op("~"):
            mop = isa.MOV_OP_INVERT
        elif p.accept_op("::"):
            mop = isa.MOV_OP_REVERSE
        src = _MOV_SRC[p.expect_kw(*_MOV_SRC)]
        return lambda s: (isa.OP_MOV, (dst << 5) | (mop << 3) | src)

    if mnemonic == "irq":
        if p.is_kw("prev", "next"):
            raise AsmError("'irq prev/next' needs more than one PIO block; not supported", line)
        mode = p.accept_kw("clear", "wait", "nowait", "set") or "set"
        index = p.value()
        rel = bool(p.accept_kw("rel"))
        clear = mode == "clear"
        wait = mode == "wait"

        def enc(s):
            idx = _rng(_eval(index, s, line), 0, 7, "irq number", line) | (0x10 if rel else 0)
            return isa.OP_IRQ, (int(clear) << 6) | (int(wait) << 5) | idx
        return enc

    if mnemonic == "set":
        dst = _SET_DST[p.expect_kw(*_SET_DST)]
        p.comma()
        value = p.value()
        return lambda s: (isa.OP_SET, (dst << 5)
                          | _rng(_eval(value, s, line), 0, 31, "set value", line))

    raise AsmError(f"unknown instruction '{mnemonic}'", line)


# --------------------------------------------------------------------------
# Assembler driver
# --------------------------------------------------------------------------
class _Builder:
    def __init__(self, name, global_syms, global_public):
        self.prog = Program(name)
        self.syms = dict(global_syms)   # name -> int or unresolved expression
        self.public_names = list(global_public)
        self.items = []                 # (line, text, encoder|None, word|None, side, delay)
        self.wrap_target = None
        self.wrap = None
        self.local = set()

    def addr(self):
        return len(self.items)

    def define(self, name, value, public, line, is_label=False):
        if name in self.local:
            raise AsmError(f"symbol '{name}' is already defined", line)
        self.local.add(name)
        self.syms[name] = value
        if is_label:
            self.prog.labels[name] = value
        if public:
            self.public_names.append(name)

    def finish(self):
        prog = self.prog
        n = len(self.items)
        size = prog.sideset_size
        data_bits = prog.sideset_bits
        delay_max = (1 << (5 - size)) - 1
        for line, text, encoder, word, side, delay in self.items:
            if encoder is None:
                w = _rng(_eval(word, self.syms, line), 0, 0xFFFF, ".word value", line)
            else:
                op, arg = encoder(self.syms)
                d = _eval(delay, self.syms, line) if delay is not None else 0
                if not 0 <= d <= delay_max:
                    raise AsmError(f"delay must be in the range 0..{delay_max} "
                                   f"with this .side_set, got {d}", line)
                field_ = d
                if side is not None:
                    if size == 0:
                        raise AsmError("'side' used without a .side_set directive", line)
                    sv = _eval(side, self.syms, line)
                    if not 0 <= sv < (1 << data_bits):
                        raise AsmError(f"side-set value must fit in {data_bits} bit(s), got {sv}", line)
                    field_ |= sv << (5 - size)
                    if prog.sideset_opt:
                        field_ |= 0x10
                elif size and not prog.sideset_opt:
                    raise AsmError("this program requires 'side' on every instruction "
                                   "(.side_set is not optional)", line)
                w = isa.encode(op, arg, field_)
            prog.instructions.append(w)
            prog.lines.append((line, text))
        prog.wrap_target = self.wrap_target if self.wrap_target is not None else 0
        prog.wrap = self.wrap if self.wrap is not None else max(n - 1, 0)
        if n > 32:
            raise AsmError(f"program '{prog.name}' has {n} instructions; the maximum is 32")
        if prog.origin >= 0 and prog.origin + n > 32:
            raise AsmError(f"program '{prog.name}' has {n} instructions at .origin {prog.origin}, "
                           f"only {32 - prog.origin} fit")
        for name, v in self.syms.items():
            prog.symbols[name] = _eval(("sym", name), self.syms, None)
        for name in self.public_names:
            prog.public[name] = prog.symbols[name]
        return prog


def assemble(source):
    """Assemble pioasm source text. Returns {program_name: Program}."""
    source = _strip_blocks(source)
    programs = {}
    global_syms = {}
    global_public = []
    global_version = [0]
    cur = None

    def need_program(what, line):
        if cur is None:
            raise AsmError(f"{what} must come after a .program directive", line)
        return cur

    for lineno, raw in enumerate(source.split("\n"), start=1):
        toks = _lex_line(raw, lineno)
        if not toks:
            continue
        p = _Parser(toks, lineno)
        text = raw.strip()

        # ---- label declarations: [public|*] name ':' ----------------------
        public = False
        save = p.i
        if p.is_kw("public") or p.is_op("*"):
            if p.is_kw("public") and p.is_op(":", k=1):              # `public:` is a label named public
                raise AsmError("'public' cannot be used as a label: it is one of the assembler's own words", lineno)
            p.i += 1
            public = True
        t = p.peek()
        if t is not None and t.kind == "id" and p.is_op(":", k=1):
            b = need_program("label", lineno)
            p.i += 2
            b.define(t.text, b.addr(), public, lineno, is_label=True)
            if p.at_end():
                continue
        elif t is not None and t.kind in ("kw", "num") and t.text[:1].isalpha() and p.is_op(":", k=1):
            # `next:`, `zero:`: say why, instead of "unexpected 'next'"
            raise AsmError(f"'{t.text}' cannot be used as a label: it is one of the assembler's own words", lineno)
        else:
            p.i = save

        t = p.next()
        if t.kind == "directive":
            d = t.text
            if d == ".program":
                name_tok = p.next()
                if name_tok.kind in ("kw", "num") and name_tok.text[:1].isalpha():
                    # as pioasm: none of the assembler's own words names a program
                    raise AsmError(f"'{name_tok.text}' cannot be used as a program name: "
                                   "it is one of the assembler's own words", lineno)
                if name_tok.kind != "id":
                    raise AsmError("expected a program name", lineno)
                name = name_tok.text
                if name in programs:
                    raise AsmError(f"program '{name}' already exists", lineno)
                if cur is not None:
                    programs[cur.prog.name] = cur.finish()
                cur = _Builder(name, global_syms, global_public)
                cur.prog.pio_version = global_version[0]
                programs[name] = None
            elif d == ".define":
                pub = False
                if p.is_kw("public") or p.is_op("*"):
                    p.i += 1
                    pub = True
                name_tok = p.next()
                if name_tok.kind != "id":
                    why = ": it is one of the assembler's own words" if name_tok.text[:1].isalpha() else ""
                    raise AsmError(f"'{name_tok.text}' cannot be used as a symbol name{why}", lineno)
                expr = p.expression()
                if cur is None:
                    if name_tok.text in global_syms:
                        raise AsmError(f"symbol '{name_tok.text}' is already defined", lineno)
                    global_syms[name_tok.text] = expr
                    if pub:
                        global_public.append(name_tok.text)
                else:
                    cur.define(name_tok.text, expr, pub, lineno)
            elif d == ".origin":
                b = need_program(".origin", lineno)
                b.prog.origin = _rng(_eval(p.value(), b.syms, lineno), 0, 31, ".origin", lineno)
            elif d == ".side_set":
                b = need_program(".side_set", lineno)
                if b.items:
                    raise AsmError(".side_set must come before the first instruction", lineno)
                count = _eval(p.value(), b.syms, lineno)
                opt = bool(p.accept_kw("opt", "optional"))
                pindirs = bool(p.accept_kw("pindirs"))
                size = count + (1 if opt else 0)
                if count < 0 or size > 5:
                    raise AsmError("at most 5 side-set bits are available "
                                   "(4 with 'opt')", lineno)
                b.prog.sideset_size = size
                b.prog.sideset_opt = opt
                b.prog.sideset_pindirs = pindirs
            elif d == ".wrap_target":
                b = need_program(".wrap_target", lineno)
                b.wrap_target = b.addr()
            elif d == ".wrap":
                b = need_program(".wrap", lineno)
                if not b.items:
                    raise AsmError(".wrap cannot come before the first instruction", lineno)
                b.wrap = b.addr() - 1
            elif d == ".word":
                b = need_program(".word", lineno)
                b.items.append((lineno, text, None, p.value(), None, None))
            elif d == ".pio_version":
                tok = p.next()
                version = {"rp2040": 0, "rp2350": 1}.get(tok.text.lower(), tok.value)
                if not isinstance(version, int) or version not in (0, 1):
                    raise AsmError(".pio_version must be 0, 1, rp2040 or rp2350", lineno)
                if cur is None:
                    global_version[0] = version
                else:
                    cur.prog.pio_version = version
            elif d in (".lang_opt", ".clock_div", ".fifo", ".mov_status",
                       ".set", ".out", ".in"):
                b = need_program(d, lineno)
                b.prog.config.setdefault(d[1:], []).append(
                    " ".join(tk.text for tk in toks[p.i:]))
                p.i = len(toks)
            else:
                raise AsmError(f"unknown directive {d}", lineno)
        elif t.kind == "kw" and t.text in ("jmp", "wait", "in", "out", "push", "pull",
                                           "mov", "irq", "set", "nop"):
            b = need_program("instruction", lineno)
            encoder = _parse_instruction(p, t.text)
            side = delay = None
            while not p.at_end():
                if p.accept_kw("side", "sideset", "side_set"):
                    if side is not None:
                        raise AsmError("side-set given twice", lineno)
                    side = p.value()
                elif p.accept_op("["):
                    if delay is not None:
                        raise AsmError("delay given twice", lineno)
                    delay = p.expression()
                    p.expect_op("]")
                else:
                    raise AsmError(f"unexpected '{p.peek().text}'", lineno)
            b.items.append((lineno, text, encoder, None, side, delay))
        else:
            raise AsmError(f"unexpected '{t.text}'", lineno)

        if not p.at_end():
            raise AsmError(f"unexpected '{p.peek().text}'", lineno)

    if cur is not None:
        programs[cur.prog.name] = cur.finish()
    return programs


def assemble_one(source, name=None):
    """Assemble source that holds one program (or pick one by name)."""
    progs = assemble(source)
    if name is not None:
        return progs[name]
    if len(progs) != 1:
        raise AsmError(f"expected exactly one program, found {len(progs)}: {', '.join(progs)}")
    return next(iter(progs.values()))


def main(argv=None):
    import argparse
    import json
    import sys
    ap = argparse.ArgumentParser(prog="mimic-asm", description="Assemble PIO source for Mimic")
    ap.add_argument("source", nargs="+")
    ap.add_argument("-f", "--format", choices=["listing", "hex", "json", "py"], default="listing",
                    help="py: a Python module for a board without an assembler")
    args = ap.parse_args(argv)
    progs = {}
    for source in args.source:
        try:
            with open(source) as f:
                progs.update(assemble(f.read()))
        except AsmError as e:
            print(f"{source}: {e}", file=sys.stderr)
            return 1
    if args.format == "json":
        print(json.dumps({n: {"instructions": [f"{w:04x}" for w in p.instructions],
                              "origin": p.origin, "wrap_target": p.wrap_target, "wrap": p.wrap,
                              "sideset": {"size": p.sideset_size, "optional": p.sideset_opt,
                                          "pindirs": p.sideset_pindirs},
                              "public": p.public} for n, p in progs.items()}, indent=2))
    elif args.format == "py":
        print(f"# Generated by mimic-asm from {', '.join(args.source)}; do not edit.")
        print("from mimic.program import Program\n")
        for n, p in progs.items():
            print(f"{n} = {p.to_source()}")
    else:
        for n, p in progs.items():
            if args.format == "hex":
                print("\n".join(f"{w:04x}" for w in p.instructions))
            else:
                print(f".program {n}   ; wrap_target={p.wrap_target} wrap={p.wrap} "
                      f"side_set={p.sideset_size}{' opt' if p.sideset_opt else ''}")
                print(p.listing())
                print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
