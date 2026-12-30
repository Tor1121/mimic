import test_alectov1 as t


def run(check, pairs, listen):
    def burst(row, count, skip):
        marks = []
        for bits in [row[skip:]] + [row] * count:
            if marks:
                marks.append((450, 9030))
            marks.extend((390 if i % 2 else 510, 4050 if b == '1' else 2040)
                         for i, b in enumerate(bits))
        return pairs(marks + [(300, 12000)])

    bad = t.T[:-1] + str(1 - int(t.T[-1]))
    check(burst(t.T, 6, 17), burst(bad, 6, 20), [t.TEMP], burst(t.T, 2, 13))
    assert listen(burst(t.R, 8, 35)) == [t.RAIN]
