# SPDX-License-Identifier: Apache-2.0
"""Exercise workloads archived separately from E1's ordinary program suites."""
from argparse import ArgumentParser
import gzip
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from later import PINS, ROOT, check_input, digest, need

LAB = ROOT / "experiments/design3"
OLD = LAB / "additions"
sys.path.insert(0, str(OLD))
import receipt
import deadlines
import disconnect

INPUTS = {
    "additions": (receipt.UPSTREAM, receipt.EXTRAS),
    "deadlines": (deadlines.REFERENCE, tuple(deadlines.FILES)),
    "quiet": ("6034bc5cc17e9226092f7fc50cb24db48e83c659",
              ("sw/tests/test_no_host.py", "sw/no_host", "test/no_host.py"))
}


def load(path):
    return json.loads(path.read_bytes())


def verify_inputs(mode, staged, chip):
    check_input(staged, "base")
    tree = PINS["base"]
    rev, files = INPUTS[mode]
    source = load(ROOT / "experiments/e2/identity.json")["src"]
    need(receipt.git("rev-parse", tree + ":src").decode().strip() == source, "Changed circuit")
    extra = receipt.spec(rev, *files)
    need(extra and not receipt.spec(tree, *files), "Unexpected input file")
    original = receipt.spec(tree, "src", "sw", "verif/replay", "docs/protocols.md", "test",
                            "flow/fpga/de10_standard/vga/vga.pio")
    if mode != "quiet":
        need(receipt.spec(tree, "verif/replay") == receipt.spec(rev, "verif/replay"), "Changed recorder")
    binary = staged / deadlines.SIM
    need(binary.is_file() and not binary.is_symlink(), "Missing executable")
    for path, expected in {**original, **extra}.items():
        f = chip / path
        data = f.read_bytes()
        need(not f.is_symlink() and sha1(f"blob {len(data)}\0".encode()+data).hexdigest() == expected, path)
        if path.startswith(("src/", "verif/replay/")):
            ref = staged / path
            need(not ref.is_symlink() and ref.read_bytes() == data, "Different simulator input")
            if path.endswith((".v", ".vh", ".cpp", "Makefile")):
                need(ref.stat().st_mtime_ns <= binary.stat().st_mtime_ns, "Newer circuit")
    return dict(tree=tree, src=source, upstream=rev, inputs=extra,
                simulator_sha256=digest(binary) if mode != "quiet" else None)


def run(mode, staged, out):
    chip = out / "chip"
    out.mkdir()
    chip.mkdir()
    rev, files = INPUTS[mode]
    for options in ((PINS["base"],), (rev, "--", *files)):
        subprocess.run(["tar", "-x", "-C", chip], input=receipt.git("archive", *options), check=True)
    rec = verify_inputs(mode, staged, chip)
    (out / "inputs.json").write_text(json.dumps(rec, indent=2)+"\n")
    sw = chip / "sw"
    env = dict(os.environ, PYTEST_ADDOPTS="-p no:cacheprovider", PYTHONDONTWRITEBYTECODE="1",
               PYTHONPATH=f"{chip}/verif/replay:{sw}", REPLAY_SIM=str(staged/deadlines.SIM),
               REPLAY_LOG=str(out/"recorder.tsv"))
    for name in ("PYTHONOPTIMIZE", "COCOTB_TEST_FILTER", "COCOTB_TESTCASE", "TESTCASE", "MODULE"):
        env.pop(name, None)

    def execute(cwd, log, *args):
        with (out / log).open("xb") as stream:
            subprocess.run(args, stdout=stream, stderr=subprocess.STDOUT, cwd=cwd, env=env, check=True)

    test = [sys.executable, "-B", "-m", "pytest", "-q", "--color=no", "-rs"]
    if mode == "additions":
        execute(sw, "log", *test, "-p", "recorder", "tests/test_additions.py", "tests/test_fits.py")
        env.update(REPLAY_LOG=str(out / "jobs.tsv"), FIT_LOG=str(out / "jobs.jsonl"))
        env["PYTHONPATH"] += f":{sw}/tests:{LAB}/overlap:{LAB}/report:{LAB}/loop:{ROOT}"
        execute(OLD, "jobs.log", *test, "-p", "recorder", "check48.py")
    elif mode == "deadlines":
        execute(sw, "test.log", *test, "-p", "recorder", "tests/test_deadlines.py")
    else:
        env.update(PYTHONPATH=f"{sw}:{sw}/board:{sw}/tests:{sw}/no_host", TRACE_DIR=str(out/"measured"))
        execute(sw, "model.log", *test, "tests/test_no_host.py")
        execute(chip/"test", "chip.log", "make", "COCOTB_TEST_MODULES=no_host", "SIM_BUILD=sim_build/no-host",
                "SIM=icarus", "COCOTB_PLUSARGS=-none", "FST=-none")
        execute(chip/"test", "audit.log", sys.executable, "-B", "../sw/no_host/audit.py",
                *(out / f"measured/{k}.csv.gz" for k in ("i2c", "ethernet")))


def verify(mode, staged, out):
    chip = out / "chip"
    rec = verify_inputs(mode, staged, chip)
    need(load(out / "inputs.json") == rec, "Different inputs")
    if mode == "additions":
        ref = load(OLD / "evidence.json")
        need(rec["inputs"] == ref["extra_blobs"] and receipt.helper_digest() == ref["helpers_sha256"],
             "Different tests")
        result = receipt.results(out)
        need(all(ref[k] == v for k, v in result.items()), "Workload changed relative to E1")
        rec.update({k: result[k] for k in ("summary", "jobs_sha256", "upstream_sha256")}, matched_jobs=len(result["details"]))
    elif mode == "deadlines":
        ref = load(OLD / "deadlines-e1.json")
        summary = deadlines.check_cases(receipt.counts(out / "recorder.tsv", out / "test.log"))
        need(summary == ref["summary"] and rec["inputs"] == ref["files"] and
             digest(out / "recorder.tsv") == ref["recorder"], "Different reply trials")
        rec.update(summary=summary, recorder=ref["recorder"])
    else:
        ref = load(OLD / "after.json")
        need(rec["upstream"] == ref["reference"], "New reference")
        need(re.search(r"^7 passed in ", (out / "model.log").read_text(), re.M), "Missing model test")
        need("TESTS=2 PASS=2 FAIL=0 SKIP=0" in (out / "chip.log").read_text(), "Missing pin test")
        need(digest(OLD/"disconnect.py") == ref["driver"], "Expansion driver")
        rec.update(model_tests=7, pin_tests=2, csv_sha256={}, expanded_sha256={})
        for key in ("i2c", "ethernet"):
            example = ref["examples"][key]
            raw = gzip.decompress((out / f"measured/{key}.csv.gz").read_bytes())
            trace = chip / f"sw/no_host/traces/{key}.csv.gz"
            need(digest(trace) == example["trace_sha256"] and raw == gzip.decompress(trace.read_bytes()),
                 "Changed CSV waveform")
            # expand() reads the same hash-pinned compressed file and fills
            # every omitted clock. The E1 receipt hashes this binary stream.
            data, cutoff, transactions = disconnect.expand(key)
            need(cutoff == example["cutoff"] and transactions == example["transactions"] and
                 len(data) == example["clocks"] * disconnect.SIZE, "E1 clock counts")
            need(sha256(data).hexdigest() == example["expanded_sha256"], "E1 waveform mismatch")
            rec["csv_sha256"][key] = sha256(raw).hexdigest()
            rec["expanded_sha256"][key] = sha256(data).hexdigest()
    return rec


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("mode", choices=[*INPUTS, "pages"])
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    root = args.work.resolve()
    base = root / "base"
    if args.mode == "pages":
        check_input(root / "e1", "e1")
        check_input(base, "base")
        result = load(root / "fair.json")
        expected = load(LAB / "fair/evidence/e1-programs.json")
        need(result == dict(expected, replay_sha256=digest(base / deadlines.SIM)), "Page replay mismatch")
    else:
        output = root / ("legacy-" + args.mode)
        if not args.check:
            run(args.mode, base, output)
        result = verify(args.mode, base, output)
    print(json.dumps(result, indent=2))
