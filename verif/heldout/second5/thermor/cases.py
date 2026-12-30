import test_thermor as t


def run(check, pairs, listen):
    def block(rows):
        marks = [(450, 1460)] + [(1420, 1460)] * 18 + [(1420, 5820)]
        for byte in rows:
            for bit in '0' + f'{byte:08b}'[::-1]:
                marks.append((2100, 788) if bit == '0' else (668, 2214))
            marks[-1] = marks[-1][0], 5107 if bit == '0' else 6535
        marks[-1] = marks[-1][0], 21000
        return pairs(marks)

    rows = t.weather(86)
    good = block(rows)
    rows[3] ^= 1
    check(good, block(rows), t.expected(86))
