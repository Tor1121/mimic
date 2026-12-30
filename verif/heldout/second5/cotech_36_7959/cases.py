import test_cotech_36_7959 as t


def run(check, pairs, listen):
    # All three reserved regions nonzero.
    bits = t.message(bytes.fromhex('f0 74 25 3e 13 b4 d2 f4 3d 39 1c e3 2b'))
    def wire(word):
        halves = [int(c) for b in word for c in (b, str(1-int(b)))]
        return bytes(halves[int(i / 19.6)] for i in range(round(len(halves)*19.6))) + bytes(500)
    check(wire(bits), wire(bits[:-1] + str(1-int(bits[-1]))), [t.expected(7)])
