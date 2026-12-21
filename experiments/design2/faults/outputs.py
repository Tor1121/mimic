"""Ask which receiver edits change a frame flag, valid flag or a valid bit."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import inventory
import preamble


def waves(rate):
    from mimic.peers_eth import Cable
    period = 48 if rate else 40
    # A start delimiter, then four bits. Alter one edge by a whole or
    # fractional clock. A malformed edge sequence is also a useful case.
    times = (0, 2, 4, 6, 8, 10, 12, 13, 14, 16, 18, 20, 22)
    reference = [round(period * t / 10) for t in times]
    yield "marker", list(preamble.levels(reference))
    if rate == 2:
        yield "gap", list(preamble.levels([0, 9, 19, 28, 48, 57, 67, 72, 76, 81]))
    cable = Cable(sample_ns=500 / period, seed=17)
    cable.send(bytes(range(60)), gap=1000, jitter=3.5)
    yield "packet", [cable.sample() for _ in range(5800)]
    for move in (-1, 2, 1, -2, 3, -3, 4, -4):
        for k in (1, 5, 6, 8, 10):
            times = reference.copy()
            times[k] += move
            if times[k-1] < times[k] < times[k+1]:
                yield f"edge {k} by {move}", list(preamble.levels(times))
        displaced = [0] + [t + move for t in reference[1:]]
        yield f"all but first by {move}", list(preamble.levels(displaced))


def limits(rate):
    # Two boundary cases found by a breadth-first walk over half samples.
    # Both have too little clean preamble for the receiver to start.
    if rate == 2:
        yield "phase 19", list(preamble.levels([0, 8, 18, 27, 36, 51, 55, 59, 64]))
        yield "phase 5", list(preamble.levels([0, 10, 18, 27, 39, 44, 54, 58, 64]))
    if rate == 0:
        yield "reader waiting", list(preamble.levels([0, 8, 16, 24, 32, 40, 48, 52, 56, 64]))


def expected(rate, wave, ready=True):
    from mimic.model import mrx_sample, MRX_DATA
    # One pad, two sampling edges. Align the two rising-edge synchronizer
    # stages and the falling-edge sampler exactly as the core sees them.
    state = (0,) * 6
    sync0 = sync1 = n1 = valid = bit = 0
    for j in range(0, len(wave), 2):
        mid, rise = wave[j:j+2]
        got = start = 0
        for sample in (sync1, n1):
            state, action, _ = mrx_sample(state, sample, rate)
            if action == "start":
                start = 1
            if isinstance(action, tuple):
                if got:
                    raise ValueError("Two data bits in one clock")
                got, bit = 1, action[1]
        valid = int(got or (valid and not ready and not start))
        yield rate, j // 2, mid, rise, ((state[1] == MRX_DATA) << 2) | (valid << 1) | bit
        sync1, sync0, n1 = sync0, rise, mid


def stimulus(extra=False):
    data, names = [], []
    for mode in (0, 1, 2):
        for name, wave in (limits if extra else waves)(mode):
            for phase in (0, 1):
                rows = list(expected(mode, ([0] + wave[:-1]) if phase else wave,
                                     ready=name != "reader waiting"))
                if name == "reader waiting" and rows[-1][-1] & 6 != 2:
                    raise ValueError("No pending bit")
                if name.startswith("phase ") and any(row[-1] & 6 for row in rows):
                    raise ValueError("Unexpected frame or bit on broken preamble")
                if name in ("marker", "packet"):
                    bits = sum((row[-1] >> 1) & 1 for row in rows)
                    if bits != (4 if name == "marker" else 512):
                        raise ValueError((mode, name, phase, bits))
                data += rows
                names.extend([(name, phase)] * len(rows))
    return data, names


def visible(a, b):
    return a >> 1 != b >> 1 or bool(a & 2 and a != b)


def read_log(text, vectors, ids):
    results = {}
    lines = text.splitlines()
    if not lines or lines[-1] != f"done {len(vectors)}":
        raise ValueError("Incomplete output comparison")
    for line in lines[:-1]:
        name, *values = line.split()
        i, j, a, b = map(int, values)
        if (name != "found" or i not in ids or i in results or not 0 <= j < len(vectors)
                or not 0 <= b <= 7 or a != vectors[j][-1] or not visible(a, b)):
            raise ValueError(line)
        results[i] = j, a, b
    return results


def first_hits(sweeps, ids, proved):
    found = {}
    for batch, record in enumerate(sweeps):
        seen = set(map(int, record["found"]))
        if (record["edits"] != len(ids) or sorted(ids - seen) != record["quiet"]
                or seen - ids or seen & proved):
            raise ValueError("Missing, duplicate or inconsistent receiver observation")
        for i, hit in record["found"].items():
            found.setdefault(int(i), [batch, *hit])
    if ids - set(found) != proved:
        raise ValueError("A quiet trace is not a proof")
    return found


def validate(root, sweeps, ids, proved):
    if len(sweeps) != 2:
        raise ValueError("Expected ordinary and boundary cases")
    sys.path.insert(0, str(root / "sw"))
    try:
        for extra, record in enumerate(sweeps):
            vectors, waves_run = stimulus(extra)
            text = "".join(" ".join(map(str, row)) + "\n" for row in vectors)
            if (hashlib.sha256(text.encode()).hexdigest() != record["stream_sha256"]
                    or len(vectors) != record["clocks"] or record["src"] != inventory.SPEC["source"]):
                raise ValueError("Wrong receiver, vectors or clocks")
            expected_values = {(m, w, p, t): a for (m, t, _, _, a), (w, p) in zip(vectors, waves_run)}
            if len(expected_values) != len(vectors):
                raise ValueError("Ambiguous input sequence")
            for mode, wave, phase, tick, a, b in record["found"].values():
                if (expected_values.get((mode, wave, phase, tick)) != a
                        or not 0 <= b < 8 or not visible(a, b)):
                    raise ValueError("Missing output difference")
    finally:
        sys.path.pop(0)
    return first_hits(sweeps, ids, proved)


def run(path, extra=False):
    with inventory.candidate() as (root, mutate), tempfile.TemporaryDirectory() as tmp:
        sys.path.insert(0, str(root / "sw"))
        work = Path(tmp)
        vectors, names = stimulus(extra)
        stream = "".join(" ".join(map(str, row)) + "\n" for row in vectors)
        (work / "inputs.txt").write_text(stream)
        edits = [mutate.NONE, *inventory.changed(mutate)]
        ids = [i for i, m in enumerate(edits) if m[0] == "mimic_mrx.v"]
        print(len(ids), "edits,", len(vectors), "clocks each", flush=True)
        gold = mutate.SRC / "mimic_mrx.v"
        files = [gold]
        instances = []
        for index, i in enumerate([0, *ids]):
            original = "mimic_mrx"
            module = original
            if i:
                with tempfile.TemporaryDirectory() as plant:
                    s = (mutate.planted(edits[i], plant) / gold.name).read_text()
                if s.count("module " + original) != 1:
                    raise RuntimeError(i)
                module = f"edit{i}"
                f = work / f"{module}.v"
                f.write_text(s.replace("module " + original, "module " + module))
                files.append(f)
            instances.append(f"""assign number[{index}] = {i};
{module} #(.SUPPORT_48(1)) u{index}(.clk(clk), .rst_n(rst_n), .on(on),
    .line(line), .line_s(sync1), .take(take), .rate48(rate),
    .frame(pins[{index}][2]), .valid(pins[{index}][1]), .bit_o(pins[{index}][0]));""")
        (work / "bank.vh").write_text("\n".join(instances) + "\n")
        test = inventory.HERE / "outputs.sv"
        reader = ["-DWAIT_FOR_READER"] if extra else []
        subprocess.run(["iverilog", "-g2012", "-s", "outputs", f"-DCOUNT={len(ids)}", *reader,
                        "-o", "image", *files, test], cwd=work, check=True)
        proc = subprocess.run(["vvp", "image"], cwd=work, text=True, capture_output=True)
        if proc.returncode:
            raise RuntimeError(proc.stdout[-600:] + proc.stderr[-500:])
        found = read_log(proc.stdout, vectors, ids)
        rows = {}
        for i, (j, a, b) in sorted(found.items()):
            mode, clock = vectors[j][:2]
            wave, phase = names[j]
            rows[str(i)] = [mode, wave, phase, clock, a, b]
        result = dict(src=inventory.SPEC["source"], clocks=len(vectors), edits=len(ids),
                      stream_sha256=hashlib.sha256(stream.encode()).hexdigest(), found=rows,
                      quiet=sorted(set(ids)-set(found)))
        print(len(found), Counter(n[0] for n in rows.values()), "quiet", result["quiet"])
        path.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--extra", action="store_true")
    args = parser.parse_args()
    run(args.output.resolve(), args.extra)
