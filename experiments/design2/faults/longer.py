"""Look for a reachable failure of the original receiver assertions beyond induction."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile

import campaign
import inventory

DEPTH = 128
TASKS = ("mrx_track", "mrx48", "mrx")


def check(root, mutate, out, i, edit, task):
    file = "mimic_mrx.v"
    if i and edit[0] != file:
        raise ValueError("This check targets the receiver")
    with tempfile.TemporaryDirectory() as tmp:
        src = mutate.planted(edit, tmp)
        work = src.parent / "verif/formal"
        work.mkdir(parents=True)
        old = root / "verif/formal"
        props = old / (task + "_props.v")
        shutil.copyfile(props, work / props.name)
        # Leave the standing properties, assumptions and circuit intact.
        # Change only how far the solver searches and which engine it uses.
        script = (old / (task + ".sby")).read_text().split("[script]\n")[1]
        # Select only the 'prove' copy of properties with task prefixes.
        # In particular, exclude the separate, deliberately failing model.
        script = "\n".join(s.removeprefix("prove: ") for s in script.splitlines()
                           if not s.startswith(("cover: ", "boundary: "))) + "\n"
        (work / "deep.sby").write_text(f"""[options]
mode bmc
depth {DEPTH}
multiclock on
[engines]
abc bmc3
[script]
{script}""")
        log = out / f"{i:03d}.log"
        log.write_text(edit[4] + "\n")
        code, text = campaign.invoke(["sby", "-f", "deep.sby"], work, log, "deep")
        job = work / "deep"
        for f in (props, src / file):
            if f.read_bytes() != (job / "src" / f.name).read_bytes():
                raise ValueError("Wrong proof inputs")
        traces = [p for p in job.glob("engine_*/trace.vcd") if p.stat().st_size]
        hit = campaign.formal_result(code, text, bool(traces))
        row = dict(index=i, edit=edit[4], depth=DEPTH, task=task,
                   mutant_sha256=hashlib.sha256((src / file).read_bytes()).hexdigest())
        if not i:
            if hit or traces:
                raise RuntimeError("Unmodified receiver failed")
            return dict(row, verdict="clean")
        if not hit:
            if traces:
                raise RuntimeError(f"Trace despite passing verdict on {i}")
            return dict(row, verdict="no witness")
        loc = re.search(r"failed assertion [^\n]+ at " + re.escape(hit) + r"[-.\d]+ step (\d+)", text)
        if not loc or not (0 <= int(loc[1]) < DEPTH):
            raise RuntimeError("No reachable assertion location")
        return dict(row, verdict="witness", detail=hit, step=int(loc[1]))


def run(output, ids, task):
    output.mkdir(parents=True, exist_ok=True)
    with inventory.candidate() as (root, mutate):
        edits = [mutate.NONE, *inventory.changed(mutate)]
        for i in [0, *ids]:
            row = check(root, mutate, output, i, edits[i], task)
            print(i, row["verdict"], row.get("detail"), row.get("step"), flush=True)
            (output / f"{i:03d}.json").write_text(json.dumps(row, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("ids", type=int, nargs="+")
    parser.add_argument("--task", choices=TASKS, default=TASKS[0])
    args = parser.parse_args()
    run(args.output.resolve(), args.ids, args.task)
