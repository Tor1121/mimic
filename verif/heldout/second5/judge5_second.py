#!/usr/bin/env python3
"""Judge the second tries of round five: judge5.py, unchanged in what it compares.

    python3 verif/heldout/second5/judge5_second.py WORK EXPORT NAME...

EXPORT holds the programs to judge under verif/heldout/runs5. Three differences:
the corrected converter, no renaming of any field, and DRAIN as each driver states it.
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import judge5  # noqa: E402
import pads5  # noqa: E402
import pads5_second  # noqa: E402

judge5.MAP = {"rename": {}, "split": {}, "not_printed_by_the_judge": {}}
pads5.receive = pads5_second.receive
if __name__ == "__main__":
    judge5.main()
