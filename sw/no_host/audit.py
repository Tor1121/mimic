"""Check a saved change-only CSV with just the standard library."""
import csv
import gzip
import sys


def audit(path):
    prev_cs, prev_clk = 1, 0
    after = edges = writes = 0
    exchanges = []
    cut = last = None
    active = False
    with gzip.open(path, "rt") as f:
        for row in csv.DictReader(f):
            cs, clk = int(row["cs_n"]), int(row["sck"])
            if int(row["stopped"]):
                if cut is None:
                    cut = int(row["cycle"])
                after += prev_cs and not cs
                edges += clk != prev_clk
                assert cs and not clk, row
                active |= bool(int(row["mimic_low"]) or int(row["td_oe"]))
            else:
                assert cut is None, "cutoff went away"
                if prev_cs and not cs:
                    value = answer = bits = 0
                if not cs and clk and not prev_clk:
                    value = value * 2 + int(row["mosi"])
                    answer = answer * 2 + int(row["miso"])
                    bits += 1
                if not prev_cs and cs:
                    assert bits in (24, 40), (bits, row)
                    last = value.to_bytes(bits // 8, "big")
                    exchanges.append((last, answer.to_bytes(bits // 8, "big")))
                    writes += last[0] == 0x9c   # STORE_DATA
            prev_cs, prev_clk = cs, clk
    assert last in (bytes.fromhex("800f000000"), bytes.fromhex("800b000000")), last
    assert exchanges and writes and cut and active and not after and not edges
    print(path, "cut", cut, "SPI transactions before", len(exchanges), "after", after,
          "store writes", writes, "last MOSI", last.hex())
    return exchanges


if __name__ == "__main__":
    for filename in sys.argv[1:]:
        audit(filename)
