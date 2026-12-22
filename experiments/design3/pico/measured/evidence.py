# SPDX-License-Identifier: Apache-2.0
"""Archived observations and the earlier hypotheses. No chip or serial imports."""
import ast
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
ROOT = HERE.parents[3]
SILICON = ROOT / "verif/silicon"
DEC22 = HERE / "2026-12-22"
sys.path.insert(0, str(LAB))
import check_edges as edges
import check_feedback as feedback
import check_force as force
import check_interactions as interactions
import check_latency as latency
import check_pico as pins
import check_status as status
import timing_pair as timing

RAW = "raw.txt"
EXTRA = "pico-2026-12-22-extra.txt"
FLAGS = "pio_txstall-2026-12-22.txt"
HASHES = {
    RAW: "842d99a4eba66a0d857f26f8a3278cf3727069d3047ff03c98daac94ecedf70d",
    EXTRA: "daa309680ec212b804d2e4d1f1cf6e7ae72be4d96d08b8630bee8a583838a594",
    FLAGS: "cc886d5b3ef20637c5104d09f07e87e4f24faca575785fc418556860d615cd78",
}
PROBES = ("check_pico check_edges check_feedback check_force check_status check_interactions "
          "check_latency check_immediate on_pico on_pico_status on_pico_latency timing_pair probe").split()
PROBE_HASH = "9007d95af8b563537d6e5541183e688ae7ae87251f25a09fd9fef33483b2667c"
RANDOM_HASH = "44e7e42317a0e0f004c78304234888787ace3b8000954732a1d341be85bffddd"


def checked(data, digest):
    if sha256(data).hexdigest() != digest:
        raise ValueError("archive digest mismatch")
    return data.decode("utf-8")


def read(name):
    return checked((DEC22 / name).read_bytes(), HASHES[name])


def relative(values):
    """The portable observation is the relative issue time between two stores."""
    latency.classify([values] * 16)
    idle, start, longer, forced, forced_longer = values
    return idle, longer - start, start - forced, forced_longer - forced


def same(group, actual, observed):
    if group == "D3T":
        return relative(actual) == relative(observed)
    return actual == observed


@dataclass(frozen=True)
class Observation:
    group: str
    key: str
    source: str
    observed: object
    prediction: object = None
    alternative: object = None


def scalar(text, start, source, tag, predicted, alternative=None):
    # Use the original strict parser for the IDs and record boundaries,
    # and parse each observed word separately, without filling missing rows.
    pins.check_log(text, predicted, tag)
    if alternative is not None:
        pins.check_log(text, alternative, tag)
    for i, line in enumerate(text.splitlines()[1:-1], start + 1):
        _, _, key, raw = line.split()
        yield Observation(tag, key, f"{source}:{i}", int(raw, 16), predicted[key],
                          None if alternative is None else alternative[key])


def recent(raw, extra):
    rows = raw.splitlines()
    if len(rows) != 507 or rows[0] != "D3I RP2040 1 20002927 125000000" or "Pico W" not in rows[1]:
        raise ValueError("wrong board, clock or group length")
    pos = 3
    for tag, prior, alt in (
        ("D3", pins.predictions(), None),
        ("D3S", status.predictions(), None),
        ("D3E", edges.predictions(), None),
        ("D3X", force.predictions(), force.predictions(True)),
    ):
        start, pos = pos, pos + len(prior) + 2
        block = "\n".join(rows[start:pos])
        if tag == "D3S":
            data = status.check_log(block)
            for i, (key, values) in enumerate(data.items(), start + 2):
                yield Observation(tag, key, f"{RAW}:{i}", values, prior[key])
        else:
            yield from scalar(block, start + 1, RAW, tag, prior, alt)
    latency.check_log("\n".join(rows[pos:]))
    for i, line in enumerate(rows[pos + 1:-1], pos + 2):
        _, key, *counts = line.split()
        yield Observation("D3T", key, f"{RAW}:{i}", tuple(map(int, counts)),
                          (0, 8, 9, 7, 8), (0, 8, 9, 8, 9))

    second = extra.splitlines()
    if len(second) != 142 or "CHIP_ID 20002927, 125 MHz" not in second[0]:
        raise ValueError("wrong supplementary file")
    for n, title in ((3, "pio_restart_edge.py"), (9, "pio_inject_delay.py"),
                     (14, "check_interactions.py"), (68, "check_feedback.py")):
        if title not in second[n - 1]:
            raise ValueError(f"missing section {title}")
    indices = (4, 5, 6, 7, 10, 11, 12)
    vector = timing.parse("\n".join(rows[:3] + [second[i - 1] for i in indices]))
    names = ("same", "offset", "sm0", "sm1", "none", "restart", "inject")
    for j, i in enumerate(indices):
        group = "restart" if j < 4 else "delay"
        yield Observation(group, names[j], f"{EXTRA}:{i}", vector[j], timing.QUEUED[j], timing.DIRECT[j])
    yield from scalar("\n".join(second[14:66]), 15, EXTRA, "D3P",
                      interactions.predictions(), interactions.predictions(True))
    yield from scalar("\n".join(second[68:]), 69, EXTRA, "D3F2",
                      feedback.predictions(2, 4), feedback.predictions(1, 3))


def flags():
    lines = read(FLAGS).splitlines()
    for line, key in ((6, "noblock"), (7, "block"), (9, "no-pull"), (10, "ready"), (11, "empty")):
        label, *values = re.findall(r"^([^|=]+)|[=:] (\d+)", lines[line - 1])
        assert label[0].strip()
        vector = tuple(int(v) for _, v in values)
        assert len(vector) == (1 if line < 9 else 2)
        yield Observation("TXSTALL", key, f"{FLAGS}:{line}", vector)


def legacy():
    # The original text describes five agreements and explicitly gives D.
    script = SILICON / "pio_corner_cases.py"
    text = checked(script.read_bytes(), "129feee30283e1e417aad1f76191df2bc3f9931fda356b543e8d3510eac438b9")
    for node in ast.parse(text).body:
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and ast.unparse(node.value.func) == "report":
            args = node.value.args
            name, value = ast.literal_eval(args[0]), ast.literal_eval(args[2])
            # D was corrected from 1 to 0 after the measurement. Preserve the pre-fix answer.
            yield Observation("corners", name, f"{script.name}:{node.lineno}", value, 1 if name == "D" else value)

    source = ROOT / "sw/tests/test_silicon.py"
    text = checked(source.read_bytes(), "41f0b810a45a700f6b020899333b1c1469fb9c412384d0b954cad44fbe42d3ea")
    node, = [node for node in ast.parse(text).body if isinstance(node, ast.Assign)
             and ast.unparse(node.targets[0]) == "MEASURED"]
    for key, value in zip(node.value.keys, node.value.values, strict=True):
        program, a, b = ast.literal_eval(key)
        # The stored lists contain multiplications and additions, so only
        # decode the two repeated literals. No execution of a test module.
        def expand(expr):
            assert isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Mult)
            return ast.literal_eval(expr.left) * ast.literal_eval(expr.right)
        assert isinstance(value.op, ast.Add)
        data = tuple(expand(value.left) + expand(value.right))
        yield Observation("IN", f"{program}-{a}{b}", f"{source.name}:{key.lineno}",
                          data, (a,) * 5 + (b,))

    script = SILICON / "pio_reserved-2026-12-13.txt"
    text = checked(script.read_bytes(), "c41f1b4e0587ca37104abceaa485b16b755406ed5b09a0364c4950d264f98e12")
    for i, line in enumerate(text.splitlines(), 1):
        m = re.match(r"^(\S+)\s+got (0x\w+)\s+mimic (0x\w+)\s+no-op (0x\w+)", line)
        if m:
            yield Observation("reserved", m[1], f"{script.name}:{i}", *(int(x, 16) for x in m.groups()[1:]))


def archived_programs():
    """Extract each of the 300 programs from the actual checked-in batches."""
    paths = sorted((SILICON / "random").glob("batch_*.py"))
    checked(b"".join(p.read_bytes() for p in paths), RANDOM_HASH)
    for path in paths:
        text = path.read_text()
        lines = text.splitlines()
        functions = {}
        for node in ast.parse(text).body:
            if isinstance(node, ast.FunctionDef) and node.name.startswith("p"):
                decorator, = node.decorator_list
                opts = {kw.arg: ast.literal_eval(kw.value) for kw in decorator.keywords}
                body = "\n".join(line[4:] for line in lines[node.lineno:node.end_lineno])
                functions[node.name] = (body, opts)
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and (
                    ast.unparse(node.value.func) == "CASES.append"):
                k, program, *rest = node.value.args[0].elts
                level, x, y, tx, expected, _ = map(ast.literal_eval, rest)
                key = f"{ast.literal_eval(k):03d}"
                obs = Observation("random", key, f"{path.name}:{node.lineno}", expected, expected)
                yield obs, (*functions[program.id], level, x, y, tx)


def archive():
    checked(b"".join((LAB / f"{s}.py").read_bytes() for s in PROBES), PROBE_HASH)
    observations = [*recent(read(RAW), read(EXTRA)), *flags(), *legacy()]
    observations.extend(obs for obs, _ in archived_programs())
    assert len(observations) == len({(row.group, row.key) for row in observations}) == 944
    return observations
