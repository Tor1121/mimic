"""Try the standing 20 by 5,000 random lockstep campaign on selected rows."""
import argparse
import json
import os
from pathlib import Path

import campaign
import inventory


def run(output, ids):
    output.mkdir(parents=True, exist_ok=True)
    os.environ.update(SEED0="1", SEEDS="20", CYCLES="5000")
    os.environ.pop("LOCKSTEP_PROFILE", None)
    with inventory.candidate() as (root, mutate):
        sites = [mutate.NONE, *inventory.changed(mutate)]
        tasks = [f"test_lockstep.{test}.{mode}" for mode in ("flop", "latch")
                 for test in ("reset_state", "random_lockstep")]
        for i in [0, *ids]:
            print(i, sites[i][4], flush=True)
            row = campaign.check(root, mutate, output, i, sites[i], tasks)
            if not i:
                if row["verdict"] != "review" or row["passed"] != tasks:
                    raise ValueError("Clean source failed")
                row["verdict"] = "clean"
            print(i, row["verdict"], row.get("detail", ""), flush=True)
            (output / f"{i:03d}.json").write_text(json.dumps(row, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("ids", type=int, nargs="+")
    args = parser.parse_args()
    run(args.output.resolve(), args.ids)
