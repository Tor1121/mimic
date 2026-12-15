"""Run the old-program check with a negative control.

    python3 verif/equiv/legacy_control.py /path/to/baseline/src src

This pair should agree for old programs and have at least one difference
when control writes for the new features are enabled.
"""

import argparse
from pathlib import Path

import legacy


def compare(old, new):
    legacy.main(old, new, all_writes=False)
    try:
        legacy.main(old, new, all_writes=True)
    except RuntimeError as error:
        if "Networks are NOT EQUIVALENT." not in str(error):
            raise
        print("Control passed. Unrestricted writes exposed a difference.")
    else:
        raise AssertionError("Expected a difference on a new register write")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old", type=Path)
    parser.add_argument("new", type=Path)
    compare(**vars(parser.parse_args()))
