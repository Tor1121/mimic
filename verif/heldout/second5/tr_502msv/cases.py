import test_tr_502msv as t


def run(check, pairs, listen):
    def packet(bits):
        marks = [(730, 1308) if bit == '1' else (1392, 648) for bit in bits]
        marks[0] = 695, 1308
        marks[-1] = marks[-1][0], 14200
        return pairs(marks)

    bits = t._packet(1539, 6, 1)
    good = packet(bits)
    check(good * 3, packet(bits[:-1] + str(1-int(bits[-1]))), t._reading(1539, 6, 1) * 3,
          good[1900:])
