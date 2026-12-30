import test_vion_c6500 as t


def run(check, pairs, listen):
    case = t.CASES[0]
    first = t._data(*case)

    def burst(data, tail):
        marks = [(50, 131)] + [(278, 268), (142, 131)] * 3
        for n in (2, tail):
            marks += [(415, 404)] * 2
            marks += [(142, 131) if b else (278, 268) for b in t._bits(data) + [0]*n]
        marks[-1] = marks[-1][0], 10000
        return pairs(marks)

    damaged = first.copy()
    damaged[9] ^= 1
    good = burst(first, 1)
    expected = [t._expected(*case)]
    check(good, burst(damaged, 2), expected)
    assert listen(burst(first, 2)) == expected
