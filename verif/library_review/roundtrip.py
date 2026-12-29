"""Run with PYTHONPATH=sw. Fail if any canonical instruction changes."""
from collections import Counter
from mimic import asm, isa


def canonical(op, arg):
    hi, i = divmod(arg, 32)
    if op == isa.OP_WAIT:
        return (True, True, not i & 8, i < 4)[hi % 4]
    if op == isa.OP_IN:
        return hi != 4
    if op == isa.OP_PUSHPULL:
        return not i or arg == isa.PULL_PEEK
    if op == isa.OP_MOV:
        return i % 8 != 4 and i < 24
    if op == isa.OP_IRQ:
        return hi < 3 and not i & 8
    if op == isa.OP_SET:
        return hi in (0, 1, 2, 4)
    return True


def check():
    errors = Counter()
    count = 0
    for opt in (False, True):
        for size in range(int(opt), 6):
            for dirs in ("", " pindirs") if size else ("",):
                header = ".program check\n"
                if size:
                    header += f".side_set {size-int(opt)}{' opt' if opt else ''}{dirs}\n"
                for word in range(65536):
                    op, arg = word >> 13, word & 255
                    ds = word >> 8 & 31
                    if opt and 0 < ds >> (5-size) and ds < 16:
                        continue  # ignored data bits when side-set disabled
                    if not canonical(op, arg):
                        continue
                    count += 1
                    line = isa.disassemble(word, size, opt)
                    try:
                        if asm.assemble_one(header + line).instructions == [word]:
                            continue
                    except asm.AsmError:
                        pass
                    key = (op, arg >> 5)
                    if not errors[key]:
                        print(hex(word), header, line)
                    errors[key] += 1
    print(count, "checked,", sum(errors.values()), "failures by opcode and high argument", errors)
    assert not errors


if __name__ == "__main__":
    check()
