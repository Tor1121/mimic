#!/usr/bin/env python3
"""The second held-out round: its pool and its draw (docs/held-out-2.md).

    python3 verif/heldout/round2.py                  the pool, one name a line
    python3 verif/heldout/round2.py draw HEX         the eight drawn by that randomness
    python3 verif/heldout/round2.py round            which drand round, and when

This file is the rule of the second round. It was committed before the
round it names, and the draw is whatever it prints for that round's
randomness.

The pool: the pool of the first round (pool.py beside this file: sigrok's
decoders at one commit that read raw logic levels, less the measuring
tools, less what this repository already spoke on December 9), less the
eight the first round drew. Nothing else is taken out: what the chip has
learnt to do since is not a reason to drop a protocol, and none of the 32
has been tried here.

The draw: as in the first round. The names of the pool are ranked by
SHA-256 of the randomness (the 64 hex characters drand publishes, lower
case) followed by a colon and the name; the first eight.

The randomness: drand's quicknet, the first round at or after the time
below.
"""
import datetime
import importlib.util
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("heldout_pool", HERE / "pool.py")
first = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(first)

N = 8
FIRST_ROUND = ("ir_irmp", "aud", "em4100", "am230x", "mcs48", "tdm_audio", "lpc", "xy2-100")
# (First registered as December 12, 20:00 UTC; moved earlier on December 11 before either time had come:
# docs/held-out-2.md, "The draw".)
WHEN = datetime.datetime(2026, 12, 11, 22, 0, 0, tzinfo=datetime.timezone.utc)
RUNS = HERE / "runs2"
SPECS = HERE / "specs2.tsv"


def pool():
    return sorted(set(first.pool()) - set(FIRST_ROUND))


def draw(randomness, n=N):
    randomness = randomness.strip().lower()
    if len(randomness) != 64 or any(c not in "0123456789abcdef" for c in randomness):
        raise ValueError("the randomness is 64 hex characters")
    import hashlib
    ranked = sorted(pool(), key=lambda name: hashlib.sha256((randomness + ":" + name).encode()).hexdigest())
    return ranked[:n]


def drand_round(when=WHEN):
    return first.drand_round(when)


def main(argv):
    if len(argv) == 1:
        print("\n".join(pool()))
    elif argv[1] == "draw" and len(argv) == 3:
        print("\n".join(draw(argv[2])))
    elif argv[1] == "round":
        r = drand_round()
        print("drand quicknet, round %d, %s" % (r, WHEN.isoformat()))
        print("https://api.drand.sh/%s/public/%d" % (first.CHAIN, r))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
