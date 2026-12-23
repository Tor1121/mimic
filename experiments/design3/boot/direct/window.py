# SPDX-License-Identifier: Apache-2.0
"""Publish on consecutive clocks around the end of this particular IN token."""
from argparse import ArgumentParser
from pathlib import Path

from run import CASES, run


def trials():
    # The IN pair is released at relative clock 41905 in the wire observation.
    # IRQ_FORCE is 30 clocks after the first STORE_PTR write. Subtract that
    # distance here so the label refers to the actual register write.
    return {f"{key}-{edge}": ("ok", edge-30, CASES[key][2])
            for key in ("valid", "ones")
            for edge in range(41905-40, 41905+25)}


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("wire", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    run(a.wire.resolve(), a.out.resolve(), trials())
