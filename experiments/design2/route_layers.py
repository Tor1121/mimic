"""Compare the same rounds of two detailed routes before they add antenna diodes."""
import argparse
import json
from pathlib import Path
import re

from first_route import iterations
from prepare import HERE


def measure(text, last):
    """Stop at the chosen round of the first invocation, even on a partial log."""
    prefix = "+ detailed_route -droute_end_iter "
    _, sep, first = text.partition(prefix)
    if not sep or not first.startswith("60 -or_seed 42 "):
        raise ValueError("The number of rounds or starting seed differs")
    first = first.partition(prefix)[0].partition("+ check_antennas")[0]
    if last < 0:
        raise ValueError("Negative round")
    # DRT-0267 closes the table. A progress line alone gives no layer counts.
    preamble, start, first = first.partition("[INFO DRT-0195]")
    if not start or "DRT-0199]" in preamble or "DRT-0200]" in preamble:
        raise ValueError("Missing first round")
    blocks = (start + first).split("[INFO DRT-0267]")
    if len(blocks) <= last + 1:
        raise ValueError("Incomplete route log")
    chosen = blocks[:last + 1]
    counts = iterations("\n".join(chosen))
    if "skipped_iterations" in counts:
        raise ValueError("A required round was skipped")
    result = []
    for block, total in zip(chosen, counts["violations_by_iteration"], strict=True):
        data = block.split("DRT-0199]")[-1]
        table = data.partition("Viol/Layer")[2].strip().splitlines()
        columns = table[0].split() if table else []
        if len(set(columns)) != len(columns) or any(
                not re.fullmatch(r"(?:Metal|Via|TopMetal|TopVia)\d+", c) for c in columns):
            raise ValueError("Unrecognized or duplicate layer")
        layers = dict.fromkeys(columns, 0)
        shorts = 0
        seen = set()
        for line in table[1:]:
            key, *raw = line.rsplit(None, len(columns))
            if key in seen or not all(v.isdecimal() for v in raw):
                raise ValueError("Bad violation row")
            seen.add(key)
            for layer, n in zip(columns, map(int, raw), strict=True):
                layers[layer] += n
                if key == "Short" and layer == "Metal4":
                    shorts = n
        if sum(layers.values()) != total:
            raise ValueError("Layer counts do not add up to the report")
        result.append([total, layers.get("Metal2", 0), layers.get("Metal4", 0), shorts])
    return result


def compare(trial, old, new):
    def read(name):
        return json.loads((HERE / name).read_bytes())

    base = read("failed/" + trial + "-placement.json")
    guide = read("timing/first_guides.json")[trial + "route"]
    stamp = base["before_repair_sha256"]
    if stamp["odb"] != guide["before"] or stamp["def"] != guide["after_def_sha256"]:
        raise ValueError("The routing inputs do not have the same placement")
    before = measure(old, 15)
    after = measure(new, 15)
    actual = base.get("before_antenna_repair", base)["violations_by_iteration"]
    if [row[0] for row in before] != actual[:16]:
        raise ValueError("The control log is from another run")
    return dict(trial=trial, placement_sha256=stamp["odb"], changed=guide["changes"],
                columns=["all", "Metal2", "Metal4", "shorts_Metal4"], before=before, after=after)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("trial", choices=["store", "fifth"])
    cli.add_argument("original", type=Path)
    cli.add_argument("revised", type=Path)
    args = cli.parse_args()
    print(json.dumps(compare(args.trial, args.original.read_text(), args.revised.read_text()), indent=2))
