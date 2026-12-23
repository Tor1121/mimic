# SPDX-License-Identifier: Apache-2.0
"""Check the one-word timing repair against the original direct RTL sweeps."""
import json
from pathlib import Path
from struct import pack_into, unpack_from
import subprocess
import sys

from check_forward import ACK, DM, DP, PAIR
import every_bit
import job_offsets
from later import digest, need
from mimic.asm import assemble

HERE = Path(__file__).resolve().parent


def verify_change(work):
    taps = {}
    for layer, folder in (("command", "portable"), ("reply", "reply")):
        record = json.loads((HERE/(layer+".json")).read_bytes())
        name, sha, tree = record["layer"]
        path = work / folder
        need(digest(HERE/name) == sha, "Patch digest")
        need(subprocess.check_output(["git", "write-tree"], cwd=path, text=True).strip() == tree,
             "Different staged tree")
        subprocess.run(["git", "diff", "--quiet", tree], cwd=path, check=True)
        progs = assemble((path/"sw/examples/e2_command.pio").read_text())
        taps[layer] = {n: v.instructions for n, v in progs.items()}
    old, new = taps.values()
    need(old.keys() == new.keys(), "Missing program")
    changed = [(k, i, a, b) for k in old for i, (a, b) in enumerate(zip(old[k], new[k], strict=True)) if a != b]
    need(changed == [("forward", 0, 0x38c1, 0x3ac1)], "Wrong instruction change")
    return dict(tree=tree, patch=sha, words_changed=changed)


def adjust(data):
    """Move SM3's ACK only. Leave the UART schedule and all bus reads intact."""
    job = bytearray(data)
    index = 395*16
    need(unpack_from("<BBI", job, index+4) == (3, 0x10, 0x38c1), "Wrong IMEM write")
    pack_into("<I", job, index+6, 0x3ac1)
    active = every_bit.SPAN
    enables = job[active.start+12:active.stop:16]
    if PAIR in enables:
        start = enables.index(PAIR)
        values = [1 << DP] + [v << DM for v in ACK for _ in range(4)]
        for pos, default, seq in ((10, 1 << DP, values), (12, 0, [PAIR]*len(values))):
            job_offsets.insert(job, pos, default, start, start+2, seq)
    need(job[active.stop:] == data[active.stop:] and job[active.start+11:active.stop:16] ==
         data[active.start+11:active.stop:16], "Changed UART or readback")
    return job


def verify(work):
    report = verify_change(work)
    for sweep, name in ((every_bit.check, "every-bit"), (job_offsets.sweep, "job-offsets")):
        old = json.loads((HERE/"evidence"/(name+".json")).read_text())
        if name == "every-bit":
            # Compare against the archived JSON form. Histogram keys are
            # integer clock counts in memory and decimal strings on disk.
            current = json.loads(json.dumps(sweep(work/"base", reply=adjust)))
            expected = {k: (v+2 if k in ("usb", "both") else v) for k, v in old["rejected_controls"].items()}
            need(current["rejected_controls"] == expected, "Different error sensitivity")
            old["rejected_controls"] = expected
            pairs = [(old[k], current[k]) for k in ("eth", "usb", "both")]
        else:
            current = sweep(work/"base", reply_guard=adjust)
            pairs = [(old["cases"][k], v) for k, v in current["cases"].items()]
        for before, after in pairs:
            need(before["sha256"] != after["sha256"], "Same trace despite new program")
            before["sha256"] = after["sha256"]
        need(old == current, f"Different {name} coverage")
        report[name] = current
    return report


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1]).resolve()), indent=2))
