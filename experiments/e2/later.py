# SPDX-License-Identifier: Apache-2.0
"""Replay the seven later program deliveries at a pinned revision of main.

Keep test failures as failures. Compare the recorded inputs, test verdicts
and per-model clocks to the existing archive, including the broken ordering.
"""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]
REV = "d369219d12dfeaa5d33544c8aad8f9f680310ed1"
PINS = {"e1": "7b1f0c7a9351f63507c05f35999b32d04a915a90",
        "base": "42da2a23bbc94c41e45693db9f15b66cc2c42ab7"}
HELD = Path("verif/heldout")
WIRE = ("fsi", "mipi_rffe", "iec")
IR = ("xiaomi", "xmp", "epson", "humax_4phase")
JAR = "bd65fa947bf0698fc0c9eed50ad8ed2e300fae8c8bbbf33e71219956fb2b494e"


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def check_input(folder, name):
    tree = PINS[name]
    output = subprocess.check_output(["git", "write-tree"], cwd=folder, text=True)
    need(output.strip() == tree, "Unexpected staged input")
    subprocess.run(["git", "diff", "--quiet", tree], cwd=folder, check=True)


def marks(text):
    return sorted(re.findall(r"^(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS) (verif/heldout/\S+)", text, re.M))


def compare(folder, source, name, continuous=False):
    archived = source / HELD / "draw4/checks" / name
    ref = archived / ("receiver-first.tsv" if continuous else "replay.tsv")
    test = archived / ("receiver-first.txt" if continuous else "test.txt")
    rows = folder / "replay.tsv"
    need(ref.read_bytes() == rows.read_bytes(), f"Different recording {name}")
    data = [line.split("\t") for line in rows.read_text().splitlines()]
    expected = marks(test.read_text())
    actual = marks((folder / "test.log").read_text())
    need(len(actual) == len(data) and expected == actual, f"Different verdicts {name}")
    fails = [case for verdict, case in actual if verdict == "FAILED"]
    need(int((folder / "exit.code").read_text()) == int(bool(fails)), "Unexpected test exit")
    bad = [d[0] for d in data if d[3] != "identical"]
    need(len(bad) == (6 if name == "humax_4phase" and not continuous else 0), "RTL discrepancy")
    capture = folder / ("captures" if name in WIRE else "traces")
    manifest = (archived / "captures.sha256").read_text().splitlines()
    for row in manifest:
        fingerprint, filename = row.split(None, 1)
        need(digest(capture / filename) == fingerprint, "Different trace " + filename)
    return dict(tests=len(data), models=sum(int(d[1]) for d in data),
                clocks=sum(int(d[2]) for d in data), failed=fails, differences=bad,
                traces=len(manifest), recorder_sha256=digest(rows), manifest_sha256=digest(archived / "captures.sha256"))


def run(work, output, group, python, capture, circuit):
    check_input(work / "e1", "e1")
    check_input(work / "base", "base")
    sim = work / circuit / "verif/replay/obj_dir/Vreplay_top"
    binary = digest(sim)
    output.mkdir()
    source = output / "source"
    source.mkdir()
    with subprocess.Popen(["git", "archive", REV, HELD / "runs4", HELD / "runs4b", HELD / "draw4/checks"],
                          cwd=ROOT, stdout=subprocess.PIPE) as git:
        subprocess.run(["tar", "-xf", "-", "-C", source], stdin=git.stdout, check=True)
    need(git.returncode == 0, "Archive failed")
    if group == "wire":
        decoders = Path(os.environ["DECODERS"]).resolve()
        pin = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, cwd=decoders).strip()
        need(pin == "2e9e2c8e726df4ef5687d39b83d4f797cc44b574", "Unexpected decoder")
        subprocess.run(["git", "diff", "--quiet", "HEAD"], cwd=decoders, check=True)
        cases = [(name, False) for name in WIRE]
    else:
        need(digest(Path(os.environ["IRP_JAR"])) == JAR, "Wrong infrared decoder")
        cases = [(name, name == "humax_4phase") for name in IR] + [("humax_4phase", False)]
    records = {}
    for name, continuous in cases:
        label = name + ("-continuous" if continuous else "")
        scope = "runs4b" if group == "wire" else "runs4"
        path = HELD / scope / name / f"test_{name}.py"
        args = [str(path)]
        if continuous:
            args = [str(path) + "::test_" + f for f in ("receiver", "pads", "judge")]
        directory = output / label
        directory.mkdir()
        raw = directory / "captures"
        raw.mkdir()
        if group == "wire":
            shutil.copy2(capture, raw / "capture4")
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
                   PYTHONPATH=os.pathsep.join([str(work / "e1/sw"), str(work / "e1/verif/replay"),
                                               os.environ.get("PYTHONPATH", "")]),
                   REPLAY_SIM=str(sim), REPLAY_LOG=str(directory / "replay.tsv"), CAPTURE_DIR=str(raw))
        cmd = [python, "-u", "-B", "-m", "pytest", "-p", "no:cacheprovider", "-p", "recorder",
               "-v", "-s", "-rA", "--tb=short", "--rootdir=.", "--basetemp", directory / "traces", *args]
        with (directory / "test.log").open("x") as log:
            rc = subprocess.run(cmd, cwd=source, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
        (directory / "exit.code").write_text(f"{rc}\n")
        record = compare(directory, source, name, continuous)
        print(label, record["clocks"], "clocks,", len(record["failed"]), "failed,", len(record["differences"]),
              "differences, matching the archive", flush=True)
        records[label] = record
        need(digest(sim) == binary, "Simulator changed during replay")
        summary = dict(source=REV, stimulus=PINS["e1"], circuit=PINS[circuit], simulator_sha256=binary,
                       results=records)
        (output / (group + ".json")).write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("group", choices=("wire", "infrared"))
    p.add_argument("--python", default="pypy3")
    p.add_argument("--capture", type=Path)
    p.add_argument("--circuit", choices=sorted(PINS), default="base")
    args = p.parse_args()
    run(args.work.resolve(), args.output.resolve(), args.group, args.python, args.capture, args.circuit)
