import test_bresser_3ch as t


def run(check, pairs, listen):
    m = t.reading(42, button=1)
    check(pairs(t.burst(m)), pairs(t.burst(m, corrupt=True)), [t.reported(m)])
