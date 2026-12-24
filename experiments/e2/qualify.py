# SPDX-License-Identifier: Apache-2.0
"""Re-read three local routes and apply the timing floors without rounding."""
from pathlib import Path
import sys

from physical import review, require


def qualify(rows):
    require(len(rows) == 3, "Three independent results required")
    require(len({row["src"] for row in rows}) == 1, "Mixed source trees")
    require(all(row["clock_rule"] == rows[0]["clock_rule"] for row in rows), "Mixed clock settings")
    require(all(row.get("signal_layers") == rows[0].get("signal_layers") for row in rows), "Mixed layer settings")
    require(len({row["metrics"]["initial"] for row in rows}) == 3, "Repeated placement density")
    for key in ("def", "gds", "odb"):
        require(len({r["verified_sha256"][key] for r in rows}) == 3, "Repeated " + key)
    for r in rows:
        require(r["min_setup_ns"] >= .50 and r["min_hold_ns"] >= .15, "Insufficient timing margin")
    return max(rows, key=lambda r: (r["min_hold_ns"], r["min_setup_ns"]))


if __name__ == "__main__":
    winner = qualify([review(Path(arg).resolve()) for arg in sys.argv[1:]])
    print("Highest minimum hold", winner["metrics"]["initial"], winner["verified_sha256"]["gds"])
