"""Compare a single planted receiver to the real one on both clock edges."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import inventory

DUT = "mimic_mrx"
NETS = "n0 n1 prev st q seen alt last phase_hi".split()


def write_proof(work, cover=False):
    controls = []
    for module in (DUT, "variant"):
        controls.append(f"chparam -set SUPPORT_48 1 {module}")
    expose = " ".join(f"{name}/w:{net}" for name in (DUT, "variant") for net in NETS)
    script = "\n".join(controls)
    (work / "proof.sby").write_text(f"""[options]
mode {"cover" if cover else "prove"}
depth {130 if cover else 12}
multiclock on
[engines]
smtbmc bitwuzla
[script]
read_verilog -formal original.v variant.v
{script}
proc
expose {expose}
read_verilog -formal receiver.v
prep -top compare
[files]
original.v
variant.v
receiver.v
""")


def check(mutate, m, index, output, cover=False):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        original = (mutate.SRC / "mimic_mrx.v").read_text()
        if m == mutate.NONE:
            text = original
        else:
            if m[0] != "mimic_mrx.v":
                raise ValueError(m[4])
            text = (mutate.planted(m, tmp) / m[0]).read_text()
            if text == original:
                raise ValueError("Identical sources")
        header = "module mimic_mrx"
        if text.count(header) != 1:
            raise ValueError(header)
        (work / "original.v").write_text(original)
        (work / "variant.v").write_text(text.replace(header, "module variant"))
        shutil.copyfile(inventory.HERE / "receiver.v", work / "receiver.v")
        if cover:
            # Require each mode to reach a genuine data bit. These are
            # additional goals, with exactly the original assumptions.
            f = work / "receiver.v"
            text = f.read_text()
            if text.count("endmodule") != 1:
                raise ValueError("Missing comparison")
            f.write_text(text.replace("endmodule", """
    always @($global_clock) if (warm == 2 && rst_n && gold == 7 && planted == 7) begin
        cover(rate == 0);
        cover(rate == 1);
        cover(rate == 2);
    end
endmodule"""))
        write_proof(work, cover)
        result = subprocess.run(["sby", "-f", "proof.sby"], cwd=work, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        log = result.stdout
        if cover:
            (output / "cover.log").write_text(log)
            hits = re.findall(r"Reached cover statement in step (\d+) at compare: receiver.v:(\d+)", log)
            if (result.returncode or "DONE (PASS, rc=0)" not in log or
                    len({line for _, line in hits}) != 3):
                raise RuntimeError("Missing mode: " + log[-400:])
            steps = [int(step) for step, line in sorted(hits, key=lambda x: int(x[1]))]
            (output / "cover.json").write_text(json.dumps(steps) + "\n")
            print("Received one in modes 0, 1, 2 at half steps", steps, flush=True)
            return
        (output / f"receiver-{index:03d}.log").write_text(log)
        row = dict(index=index, edit=m[4], mutant_sha256=hashlib.sha256(text.encode()).hexdigest())
        if (result.returncode == 0 and "DONE (PASS, rc=0)" in log and
                "successful proof by k-induction" in log):
            return dict(row, proof="induction")
        base = "\n".join(line for line in log.splitlines() if ".induction:" not in line)
        match = re.search(r"Assert failed in compare: (receiver.v:\d+\.\d+)", base)
        if (result.returncode == 2 and "DONE (FAIL, rc=2)" in log and match and
                any("induct" not in p.name and p.stat().st_size for p in work.glob("proof/engine_*/trace*.vcd"))):
            return dict(row, proof="counterexample", detail=match[1])
        raise RuntimeError("No proof or witness: " + log[-400:])


def run(output, ids, cover):
    output.mkdir(exist_ok=True, parents=True)
    with inventory.candidate() as (_, mutate):
        if cover:
            check(mutate, mutate.NONE, 0, output, cover=True)
        if not ids:
            return
        edits = [mutate.NONE, *inventory.changed(mutate)]
        # Change the output of the second sampler. An equality check that
        # accepts this fault cannot support an equivalence verdict.
        bad, = [i for i, m in enumerate(edits) if m[4].startswith("mimic_mrx.v:147:5 assign ")]
        for index in [0, bad, *ids]:
            row = check(mutate, edits[index], index, output)
            print(index, row["edit"], row["proof"], row.get("detail", ""), flush=True)
            if (index == bad and row["proof"] != "counterexample" or
                    index == 0 and row["proof"] != "induction"):
                raise ValueError("Failed control")
            (output / f"receiver-{index:03d}.json").write_text(json.dumps(row, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("ids", type=int, nargs="*")
    parser.add_argument("--cover", action="store_true")
    args = parser.parse_args()
    if not args.ids and not args.cover:
        parser.error("Specify row numbers or --cover")
    run(args.output.resolve(), args.ids, args.cover)
