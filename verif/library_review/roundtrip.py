"""Check every word, including raw encodings and ignored side-set bits."""
from mimic import asm, isa


def check():
    count = 0
    for opt in (False, True):
        for size in range(int(opt), 6):
            for dirs in ("", " pindirs") if size else ("",):
                header = ".program check\n"
                if size:
                    header += f".side_set {size-int(opt)}{' opt' if opt else ''}{dirs}\n"
                for base in range(0, 65536, 32):
                    words = list(range(base, base + 32))
                    lines = [isa.disassemble(w, size, opt) for w in words]
                    got = asm.assemble_one(header + "\n".join(lines)).instructions
                    assert got == words, (header, words, lines, got)
                    count += len(words)
    print(count, "word and side-set combinations checked")


if __name__ == "__main__":
    check()
