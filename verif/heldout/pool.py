#!/usr/bin/env python3
"""The held-out round: the pool of protocols and the draw (docs/held-out.md).

    python3 verif/heldout/pool.py                  the pool, one name a line
    python3 verif/heldout/pool.py draw HEX         the eight drawn by that randomness
    python3 verif/heldout/pool.py round            which drand round, and when

This file is the rule. It was committed before the round it names, and the
draw is whatever it prints for that round's randomness.

The pool: every decoder of sigrok's libsigrokdecode at one commit (the
snapshot beside this file) that reads raw logic levels (`inputs` is
`logic`: the others sit on top of another decoder and are not a protocol
on wires of their own), less the measuring tools (tag `Util`), less the
protocols this repository already speaks (touched.tsv, each with where).

The draw: the decoders of the pool ranked by SHA-256 of the randomness (as
the 64 hex characters drand publishes, lower case) followed by a colon and
the decoder's name; the first eight. Nobody chooses anything after the
randomness exists.

The randomness: drand's quicknet (rounds of 3 s; anybody can fetch and
verify a round), the first round at or after the time below.
"""
import datetime
import hashlib
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
SNAPSHOT = HERE / "decoders-71f4514.tsv"
SIGROK_COMMIT = "71f451443029322d57376214c330b518efd84f88"
N = 8

CHAIN = "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"      # drand quicknet
GENESIS, PERIOD = 1692803367, 3
WHEN = datetime.datetime(2026, 12, 10, 12, 0, 0, tzinfo=datetime.timezone.utc)


def rows(path):
    return [line.split("\t") for line in path.read_text().splitlines() if line and not line.startswith("#")]


def touched():
    return {r[0]: r[1] for r in rows(HERE / "touched.tsv")}


def pool():
    out = []
    for name, inputs, tags, _ in rows(SNAPSHOT):
        if inputs != "logic" or "Util" in tags.split(",") or name in touched():
            continue
        out.append(name)
    return sorted(out)


def draw(randomness, n=N):
    randomness = randomness.strip().lower()
    if len(randomness) != 64 or any(c not in "0123456789abcdef" for c in randomness):
        raise ValueError("the randomness is 64 hex characters")
    ranked = sorted(pool(), key=lambda name: hashlib.sha256((randomness + ":" + name).encode()).hexdigest())
    return ranked[:n]


def drand_round(when=WHEN):
    """The first round at or after `when`. (Round 1 is at the genesis time.)"""
    seconds = int(when.timestamp()) - GENESIS
    return -(-seconds // PERIOD) + 1


def main(argv):
    if len(argv) == 1:
        print("\n".join(pool()))
    elif argv[1] == "draw" and len(argv) == 3:
        print("\n".join(draw(argv[2])))
    elif argv[1] == "round":
        r = drand_round()
        print("drand quicknet, round %d, %s" % (r, WHEN.isoformat()))
        print("https://api.drand.sh/%s/public/%d" % (CHAIN, r))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
