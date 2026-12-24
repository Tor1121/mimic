# SPDX-License-Identifier: Apache-2.0
"""Reconcile the stored results of the proof and replay runners with a staged source tree."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from extract import HERE, file_hashes, identify, require
from faults import FAULTS
from pins import Session, decode, digest, malformed_controls
from prove import CHECK_FILES, WITNESSES, check_log, job
from release import CASES, RECORD, tape
from replay import FIELDS, encode, predict, rows
from storage import compare


def proof_values(vcd, net):
    key, = re.findall(r"(?m)^\$var wire \d+ (\w+) \\" + net + r" \$end$", vcd)
    return [int(x, 2) for x in re.findall(r"(?m)^b?([01]+) ?" + key + r"$", vcd)]


def witnesses(root):
    def expect(name, **tracks):
        record = (root / f"{name}.vcd").read_text()
        for net, want in tracks.items():
            actual = proof_values(record, net)
            if name == "handoff":
                actual = actual[1:]  # the value before the first write is arbitrary
            require(actual == want, f"Wrong {name} assignment on {net}")

    expect("reset", rst_n=[0, 1, 1, 1], meta=[0, 0, 1, 1], core_n=[0, 0, 0, 1],
           raw_out=[0]*4, raw_oe=[0]*4, uio_out=[0]*4, uio_oe=[0]*4)
    expect("handoff", raw_out=[0x745a]*2 + [0x740f]*2, raw_oe=[0xac]*2 + [0x33]*2,
           uio_out=[0x5a]*2 + [0x0f]*2, uio_oe=[0xac]*2 + [0x33]*2)
    expect("overrides", irq_pin=[1, 1], irq=[1, 1], core_out=[0, 0], uo_out=[12, 3])


def cuts(root, kind, latch, stimulus, expected, src):
    folder = root / kind
    module = json.loads((folder / "pad.json").read_bytes())["modules"]["pad_dut"]
    package, = src.glob("tt_um_*.v")
    origin = folder.resolve() if kind == "edited" else src
    locations = {c["attributes"].get("src", "").split(":")[0] for c in module["cells"].values()}
    for f in [src / "mimic_cfg.v", origin / "mimic_core.v", origin / package.name]:
        require(str(f) in locations, f"Source missing from cut {f}")
    if kind != "reset":
        script = (folder / "read.ys").read_text()
        require(("-DMIMIC_IHP_CELLS" in script) == latch and str(src / "mimic_sm.v") in script
                and f"hierarchy -check -top {package.stem}" in script, "Different elaboration")
        require("Found and reported 0 problems." in (folder / "read.log").read_text(), "Bad hierarchy")
    ports = module["ports"]
    width = len(ports["other"]["bits"])
    require((folder / "proof.ys").read_text() == job(width, latch, kind), "Different query")
    check_log((folder / "proof.log").read_text(), folder, kind, latch)
    if kind == "clean":
        witnesses(folder)
    require((folder / "inputs.hex").read_bytes() == stimulus, "Different cut tape")
    labels = [None] if kind != "reset" else ["reset_high"]
    if kind == "edited":
        labels.extend(case[0] for case in FAULTS)
    lines = [l.split()[1:] for l in (folder / "observed.txt").read_text().splitlines()
             if l.startswith("sample ")]
    require(len(lines) == len(labels)*len(expected), "Missing cut samples")
    events = [name for name, _ in rows()]
    failed = {}
    for i, line in enumerate(lines):
        test, t = divmod(i, len(expected))
        require(line[:2] == [str(test), str(t)], "Sample out of order")
        for field, got, want in zip(FIELDS, line[2:], expected[t], strict=True):
            require(re.fullmatch("[0-9a-fA-F]+", got), f"Unknown bit on {field}")
            if int(got, 16) != want:
                failed.setdefault(labels[test], [t, events[t], field, want, int(got, 16)])
    require(failed.keys() == set(labels)-{None}, "Unexpected or missing errors")
    return failed


def proof(root, variant, source, src):
    receipt = json.loads((root / "receipt.json").read_bytes())
    inputs = list(rows())
    stimulus = "".join(encode(r) for _, r in inputs).encode()
    expected = list(predict(inputs))
    checks = file_hashes(HERE / f for f in CHECK_FILES)
    for storage in ["ff", "latch"]:
        failed = {}
        for kind in ["clean", "edited", "reset"]:
            failed.update(cuts(root / storage, kind, storage == "latch", stimulus, expected, src))
        require(receipt == dict(variant=variant, source=source, check_files=checks,
                 assertions={"ff": 17, "latch": 19}, witnesses=list(WITNESSES),
                 replay_clocks=len(inputs), stimulus_sha256=sha256(stimulus).hexdigest(),
                 first_mismatch=["sample", "event", "field", "expected", "observed"],
                 faults_detected=failed), f"Incorrect {storage} receipt")
    return dict(assertions=receipt["assertions"], witnesses=list(WITNESSES),
                clocks=len(inputs), inputs_sha256=receipt["stimulus_sha256"], faults=list(failed))


def core(root, variant, source, chip):
    lines = Path(str(root) + ".log").read_text().splitlines()
    binary = chip / "verif/replay/obj_dir/Vreplay_top"
    sim = sha256(binary.read_bytes()).hexdigest()
    required = [f"{variant} source {source} simulator SHA-256 {sim}"]
    for name in CASES:
        packet, start, visible = tape(name)
        require((root / f"{name}.bus").read_bytes() == packet and len(packet) == 246*RECORD.size,
                f"Wrong core tape {name}")
        pairs = " ".join(f"{x:02x}/{oe:02x}" for x, oe in visible)
        required.append(f"{name} 246 clocks, first autonomous clock {start} {pairs}")
    for sm, pair in enumerate(["0e/33", "0f/32", "96/33", "0f/c9"]):
        require((root / f"fail-sm{sm}.bus").read_bytes() == tape("together", sm)[0],
                "Wrong changed word")
        required.append(f"one-bit SM{sm} edit caught on clock 235, {pair}")
    require(lines == required, "Missing or different core result")
    return dict(cases=list(CASES), clocks_each=246, failed_inputs=4,
                release_sha256=sha256((root / "together.bus").read_bytes()).hexdigest())


def package(root, variant, source):
    logs = Path(str(root) + ".log").read_text().splitlines()
    require(logs[:2] == [f"{variant} {source}", "Emulator matches 7 tapes and detects 4 faults at clock 235"],
            "Missing model results")
    result = {}
    for case, sm in [("clean", None), ("wrong", 3)]:
        session = Session(tape("together", sm)[0])
        folder = root / case
        require((folder / "pins.hex").read_text() == "".join(f"{x:x}\n" for x in session.drive),
                "Different SPI trace")
        observed = decode((folder / "observed.txt").read_text())
        t = session.start + 3
        hit = session.first(observed)
        if case == "clean":
            require(hit is None, "Pin mismatch")
            result.update(clocks=len(observed), handoff=t, damaged_captures=session.controls(observed),
                          malformed_records=malformed_controls(session))
        else:
            require(hit == (t, "enable") and observed[t] & 0xffff == 0x0fc9,
                    "Expected input fault to affect enables on the handoff")
        sha = digest(observed)
        require(f"{case} {len(observed)} clocks, output SHA-256 {sha}" in logs, "Different pin data")
        result[case + "_sha256"] = sha
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--proof-only", action="store_true", help="audit cut proofs and their fixed replays")
    p.add_argument("chip", type=Path)
    p.add_argument("proof", type=Path)
    for name in ["core", "pins", "latch"]:
        p.add_argument(name, type=Path, nargs="?")
    args = p.parse_args()
    extras = [bool(x) for x in (args.core, args.pins, args.latch)]
    if extras != [not args.proof_only]*3:
        p.error("Supply core, pins and latch directories together or use --proof-only without them")
    rtl = args.chip.resolve() / "src"
    v, src = identify(rtl)
    result = dict(variant=v, source=src, files=file_hashes(HERE / f for f in CHECK_FILES),
                  proof=proof(args.proof, v, src, rtl))
    if not args.proof_only:
        sys.path.insert(0, str(args.chip.resolve() / "sw"))
        support = ["release.py", "release.pio", "pins.py", "pins.sv", "storage.py", "review.py"]
        result["files"].update(file_hashes(HERE / f for f in support))
        result.update(core=core(args.core, v, src, args.chip), pins=package(args.pins, v, src),
                      paired_storage=compare(rtl, args.pins, args.latch))
    print(json.dumps(result, indent=2))
