import test_funkbus_remote as t


def run(check, pairs, listen):
    m = t.reading(195)
    bits = t.protect(t.payload(m))
    check(t.samples(bits, 40, 4000), t.samples(t.flip(bits, 47), 40, 4000), [m])
