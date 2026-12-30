import test_wt1024 as t


def run(check, pairs, listen):
    def copy(data):
        marks = [(370, 600)] * 8 + [(9600, 4970)]
        marks.extend((665, 792) if b == '1' else (1838, 1090) for b in t.bits(data))
        return pairs(marks + [(665, 27500)])

    data = bytes.fromhex('52895abf3e33')
    first = copy(data)
    damaged = copy(data[:-1] + bytes([data[-1] ^ 1]))
    check(first * 2, damaged * 2, [t.reading(41, 3, -5.4)], first[5600:])
    assert listen(first + damaged) == []
    assert listen(first + copy(bytes.fromhex('5019909f46df'))) == []
