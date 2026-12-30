import test_martec_mplcd as t


def run(check, pairs, listen):
    def row(bits, gap):
        marks = [(655, 415) if b == '0' else (300, 760) for b in bits]
        marks[-1] = marks[-1][0], gap
        return pairs(marks)

    a, b = t.ROWS[:2]
    bad = a[:-1] + str(1-int(a[-1]))
    held = row(a, 9560) * 3 + row(a, 13000)
    check(held * 2, row(bad, 9560) + row(bad, 13000), [t.reading(2)] * 2,
          row(b, 13000)[1800:])
    assert listen(row(a, 9560) + row(b, 13000)) == []
    assert listen(row(a, 10000) + row(a, 13000)) == []
