import test_wt450 as t


def run(check, pairs, listen):
    m = t.reading(4, 2, temperature=20.9375)
    def wire(flip):
        return bytes(t.signal(t.runs(t.bits(m, flip=flip))))
    check(wire(0), wire(1), [dict(m, temperature_C=20.938)])
