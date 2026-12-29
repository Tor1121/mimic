"""Organiser only. Verify commitments offline or replay the private send proofs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

import pool5
from round4 import HERE, ROOT, rows
from score5 import same


def faults(controls):
    if controls == "none":
        return []
    names = controls.split("+")
    if len(set(names)) != len(names) or any(not re.fullmatch("[A-Za-z]+", n) for n in names):
        raise ValueError("invalid proof controls")
    return names


def profiles():
    return [r for r in rows(HERE / "review5.tsv") if r[2] == "pass"]


def validate():
    refs = rows(HERE / "refs5.tsv")
    proofs = rows(HERE / "proof5.tsv")
    selected = profiles()
    names = [r[1] for r in selected]
    families = {r[3] for r in selected}
    if (len(names) != len(set(names)) or len(names) != len(families)
            or names != [r[0] for r in refs] or names != [r[0] for r in proofs]
            or names != [r[1] for r in rows(HERE / "inventory5.tsv") if r[-1] == "keep"]
            or set(names) != {p.stem for p in (HERE / "descriptions5").glob("*.txt")}):
        raise ValueError("inconsistent proof coverage")
    for profile, ref, proof in zip(selected, refs, proofs, strict=True):
        _, name, _, _, checks, _, _, _ = profile
        _, generator, description, timings, good, controls, rejected, transcript = proof
        count = len(faults(checks)) - int(checks == "identity")
        if (good != "3" or controls != checks or rejected != str(count)
                or [description, timings] != ref[3:]
                or sha256(pool5.description(name).encode()).hexdigest() != description
                or not all(re.fullmatch("[a-f0-9]{64}", h) for h in (generator, transcript, *ref[2:]))):
            raise ValueError(f"invalid proof: {name}")


def check(events, expected, number, field, value, fault):
    if fault and fault != "identity":
        if events:
            raise ValueError("fault was accepted")
        return
    if not expected or not all(e.get("model") and same(e.get(field), value) for e in expected):
        raise ValueError("missing intended reading")
    if fault == "identity":
        # This word conveys a session ID. No checksum failure is possible.
        expected = [dict(e, id=e["id"] ^ 1) for e in expected]
    if not same(events, [dict(e, protocol=number) for e in expected]):
        raise ValueError("judge output differs from intended message")


def valid_pulses(data):
    lines = data.splitlines()
    return (lines[:3] == [b";pulse data", b";version 1", b";timescale 1us"]
            and 1 <= len(lines) - 4 <= 1200 and lines[-1] == b";end"
            and all(re.fullmatch(rb"[0-9]{1,6} [0-9]{1,6}", line)
                    and all(1 <= int(t) <= 100000 for t in line.split())
                    for line in lines[3:-1]))


def replay(work, program, profile, ref):
    number, name, _, _, controls, field, bounds, _ = profile
    low, high = map(int, bounds.split("-"))
    values = [low, (low + high) // 2, high]
    if high - low < 2:
        raise ValueError("need three distinct proof values")
    cases = [(x, 0, "") for x in values]
    cases.extend((low, i, label) for i, label in enumerate(faults(controls), 1))
    seen = set()
    transcript = sha256()
    rejected = 0
    with TemporaryDirectory() as directory:
        path = Path(directory) / "proof.ook"
        for value, index, fault in cases:
            result = subprocess.run([sys.executable, "-I", program, str(value), str(index)],
                                    cwd=directory, check=True, capture_output=True, timeout=10)
            pulses = result.stdout
            if not valid_pulses(pulses) or pulses in seen:
                raise ValueError(f"invalid or duplicate proof message: {name}")
            seen.add(pulses)
            if not fault:
                expected = json.loads(result.stderr)
                if value == low:
                    first = expected
            elif result.stderr:
                raise ValueError("unexpected fault output")
            path.write_bytes(pulses)
            output = pool5.judge(work, "-R", number, "-M", "protocol", "-F", "json",
                                 "-s", "1000000", "-r", path)
            events = pool5.messages(output)
            check(events, first if fault else expected, int(number), field, value, fault)
            rejected += int(bool(fault) and fault != "identity")
            transcript.update(pulses + b"\0" + json.dumps(events, sort_keys=True).encode() + b"\0")
    return [name, sha256(program.read_bytes()).hexdigest(), *ref[3:], "3", controls,
            str(rejected), transcript.hexdigest()]


def main(work, private):
    validate()
    devices = pool5.catalogue(work)
    for profile, proof in zip(profiles(), rows(HERE / "proof5.tsv"), strict=True):
        number, name = profile[:2]
        program = (private / (name + ".py")).resolve()
        if program.is_relative_to(ROOT) or sha256(program.read_bytes()).hexdigest() != proof[1]:
            raise ValueError(f"expected external committed generator: {name}")
        ref, _, _ = pool5.references(devices[int(number)])
        if ref not in rows(HERE / "refs5.tsv") or replay(work, program, profile, ref) != proof:
            raise ValueError(f"proof mismatch: {name}")
        print(name, "verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("private", type=Path)
    args = parser.parse_args()
    main(args.work.resolve(), args.private.resolve())
