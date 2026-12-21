"""Run all four unchanged proof scripts, then check the active receiver too."""
import argparse
from collections import Counter
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import subprocess
import sys

import inventory


def completed(lines):
    """Match a pass to its own job, including the original negative control."""
    labels = set()
    current = None
    bad = "mimic_store.v:263:17 == -> !="
    for line in lines:
        if line.startswith(("mimic_", "SPI reset premises")):
            if current is not None:
                raise ValueError(f"Missing result for {current}")
            current = line
        if line.startswith("SBY ") and "] DONE (" in line:
            wanted = "FAIL, rc=2" if current == bad else "PASS, rc=0"
            if not current or current in labels or not line.endswith(f"DONE ({wanted})"):
                raise ValueError(f"Unexpected result for {current}: {line}")
            if current != bad:
                labels.add(current)
            current = None
    if current is not None:
        raise ValueError(f"Unfinished proof at {current}")
    return labels


def controlled(lines):
    """Every SAT comparison must also detect the corresponding bad circuit."""
    labels = set()
    if len(lines) % 3:
        raise ValueError("Unfinished control")
    for i in range(0, len(lines), 3):
        name, control, result = lines[i:i+3]
        if (not name.startswith("mimic_") or name in labels or
                not control.startswith("  control at ") or result != "PASS, control detected"):
            raise ValueError(f"Missing or duplicate control for {name}")
        labels.add(name)
    return labels


def support(edit, labels):
    """Twelve sites are covered by common properties rather than individual jobs."""
    if edit in labels:
        return edit
    place = edit.split()[0]
    groups = {
        "mimic_sm": ("mimic_sm.v:520:74", "mimic_sm.v:523:76",
                     "mimic_sm.v:552:78", "mimic_sm.v:814:13"),
        "mimic_sm.v:602:35 and 615:37": ("mimic_sm.v:602:35", "mimic_sm.v:615:37"),
        "mimic_store": ("mimic_store.v:148:91", "mimic_store.v:217:14", "mimic_store.v:339:97"),
        # The sequencer comparison includes the storage and repeated-write assertions.
        "mimic_seq.v:53:25 7'd0 -> 7'd1": ("mimic_core.v:400:35", "mimic_cfg.v:52:22"),
    }
    for key, places in groups.items():
        if place in places and key in labels:
            return key
    raise ValueError(f"Missing proof for {edit}")


def audit(out, rows):
    labels = set()
    for name, count in (("window-prove", 19), ("unnoticed-prove", 9),
                        ("unnoticed-review", 10), ("unnoticed-step", 30)):
        lines = (out / (name + ".log")).read_text().splitlines()
        passed = controlled(lines) if name == "unnoticed-step" else completed(lines)
        if len(passed) != count or labels & passed:
            raise ValueError(f"Incomplete or duplicate jobs in {name}")
        if name == "window-prove" and (
                lines.count("mimic_store.v:263:17 == -> !=") != 1 or
                not any("Assert failed" in line for line in lines)):
            raise ValueError("No failing store control")
        labels.update(passed)
    active = controlled((out / "active.log").read_text().splitlines())
    if active != {"mimic_mrx.v:54:21 1'b0 -> 1'b1"} or not active <= labels:
        raise ValueError("Missing receiver comparison with 48 MHz support")
    for latch in (0, 1):
        p = out / f"repeated-{latch}.log"
        n = out / f"repeated-{latch}-control.log"
        if ("Induction step proven: SUCCESS!" not in p.read_text() or
                "model found: FAIL!" not in n.read_text()):
            raise ValueError("Incomplete moved-site comparison")
    if len(rows) != 72 or sum(r["edit"] in labels for r in rows) != 60:
        raise ValueError("Expected 60 individual sites and 12 covered by common properties")
    for row in rows:
        support(row["edit"], labels)


def run(root, output):
    if not os.environ.get("PDK_SRAM"):
        raise ValueError("Use the SRAM library's Verilog directory, including the functional model")
    tools = root / "verif/mutation"
    for name, count in (("window/prove", 19), ("unnoticed/prove", 9),
                        ("unnoticed/review", 10), ("unnoticed/step", 30)):
        log = output / (name.replace("/", "-") + ".log")
        with log.open("w") as dest:
            subprocess.run([sys.executable, "-B", tools / (name + ".py")], cwd=root,
                           stdout=dest, stderr=subprocess.STDOUT, check=True)
        text = log.read_text()
        if name == "unnoticed/step":
            if text.count("PASS, control detected") != count:
                raise ValueError("Missing negative control")
        else:
            if "SKIP" in text or text.count("DONE (PASS, rc=0)") != count:
                raise ValueError(f"Missing proof in {name}")
            if name == "window/prove":
                if (text.count("DONE (FAIL, rc=2)") != 1 or
                        "mimic_store.v:263:17" not in text or "Assert failed" not in text):
                    raise ValueError("No counterexample at the store control")
        print(name, count, flush=True)

    # step.py also needs to pass exactly as shipped. Independently repeat
    # the receiver comparison with the parameter used by the real core.
    sys.path[:0] = [str(tools / "unnoticed"), str(tools)]
    import step
    ordinary = step.circuit

    def active(block, copy):
        if block != "mrx":
            raise ValueError("Expected receiver")
        original = ordinary(block, copy)
        key = "hierarchy -check -top mimic_mrx"
        if original.count(key) != 1:
            raise RuntimeError("Missing receiver top")
        return original.replace(key, key + " -chparam SUPPORT_48 1")

    step.circuit = active
    try:
        with (output / "active.log").open("w") as log, redirect_stdout(log):
            step.run(["mrx"])
    finally:
        step.circuit = ordinary
    print("Receiver active comparison and control passed", flush=True)


def main(output):
    output.mkdir(exist_ok=True, parents=True)
    with inventory.candidate() as (root, mutate):
        cases = inventory.old(root, mutate)
        print(len(cases), dict(Counter(tag for m, tag in cases)), flush=True)
        run(root, output)
        rows = [dict(edit=m[4], proof=tag, mutant_sha256=inventory.digest(mutate, m))
                for m, tag in cases]
        (output / "historical.json").write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    main(parser.parse_args().output.resolve())
