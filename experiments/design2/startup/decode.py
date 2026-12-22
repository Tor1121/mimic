"""Find the unknown SPI bit in the original change-of-bus pin trace."""
import argparse
import gzip
from pathlib import Path


def locate(lines):
    cs, sck = "1", "0"
    rises = transfers = samples = 0
    width = sent = received = last = 0
    bad = []
    miso = "x"
    for line in lines:
        event, stamp, bits, *_ = line.split()
        t = int(stamp)
        if event == "r":
            rises += 1
            if set(bits) - set("01"):
                raise ValueError("unknown input")
        elif event == "h":
            select, clock, data = bits[-1], bits[-2], bits[-3]
            if (cs, select) == ("1", "0"):
                transfers += 1
                sent = received = width = 0
            if (sck, clock) == ("0", "1"):
                if select != "0" or miso not in "01":
                    raise ValueError("bad SPI sample")
                sent = sent * 2 + int(data)
                received = received * 2 + int(miso)
                width += 1
                samples += 1
                last = t
            cs, sck = select, clock
        elif event == "o":
            if rises and set(bits[:4] + bits[5:]) - set("01"):
                raise ValueError("another output is unknown")
            if bits[4] != miso:
                if bits[4] not in "01" and rises:
                    if width != 40 or sent != 0x1c << 32 or cs != "0":
                        raise ValueError("unexpected transaction")
                    reply = int.from_bytes((received & 0xffffffff).to_bytes(4, "big"), "little")
                    bad.append((transfers, last, reply, rises, t))
                if miso not in "01" and rises:
                    bad.append((rises, t))
                miso = bits[4]
    if len(bad) != 2 or len(bad[0]) != 5 or len(bad[1]) != 2:
        raise ValueError("expected one interval of unknown MISO")
    (index, sample, word, start, when), (stop, end) = bad
    return dict(transfers=transfers, samples=samples, transfer=index, last_sample_ps=sample,
                reply=word, first_unknown=start, start_ps=when, known_again=stop, end_ps=end)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    trace = parser.parse_args().trace
    with (gzip.open if trace.suffix == ".gz" else open)(trace, "rt") as stream:
        print(locate(stream))
