"""Host driver for the two-writer silicon experiment. See machines.md."""
import argparse
import contextlib
import io
import pathlib
import runpy
import subprocess
import sys
import types
from unittest.mock import patch

HERE = pathlib.Path(__file__).resolve().parent
SCRIPT = HERE / "pio_machines.py"
EXPECTED = HERE / "machines_expected.txt"
SW = HERE.parents[1] / "sw"


def model_paths():
    for path in (SW, SW / "tests"):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))


def rehearse(ids=None, model=None, source=None):
    model_paths()
    from test_silicon_irq_release import Registers, R
    regs = Registers(1 << R.PIO_COMPAT_MEASURED_LSB)
    if model:
        regs.chip = model()
        regs.chip.write(R.PIO_COMPAT, 1 << R.PIO_COMPAT_MEASURED_LSB)
    regs.GLOBAL = dict(regs.GLOBAL)
    regs.GLOBAL.update({60: R.DBG_PADOUT, 64: R.DBG_PADOE})

    def settle(us):
        for _ in range(320):
            regs.chip.step(regs.chip.pads_out & regs.chip.pads_oe)

    fake = types.SimpleNamespace(mem32=regs, freq=lambda: 125000000)
    out = io.StringIO()
    with patch.dict(sys.modules, machine=fake), patch("time.sleep_us", settle, create=True), \
            contextlib.redirect_stdout(out):
        if source:
            exec(source, {"__name__": "__main__"})
        elif ids is None:
            runpy.run_path(str(SCRIPT), run_name="__main__")
        else:
            runpy.run_path(str(SCRIPT))["main"](ids)
    assert all(x == 5 for x in regs.pads.values())
    return out.getvalue()


def board():
    with patch.dict(sys.modules, machine=types.SimpleNamespace(mem32=None, freq=None)), \
            patch("time.sleep_us", None, create=True):
        return runpy.run_path(str(SCRIPT))


def parse(raw, ids):
    lines = iter(raw.splitlines())
    if not next(lines, "").startswith("# clock "):
        raise ValueError("missing clock")
    rows = {}
    for k in ids:
        for trial in range(2):
            fields = list(map(int, next(lines, "").split()))
            if fields[:2] != [k, trial] or len(fields) < 25:
                raise ValueError(f"missing or malformed {k} trial {trial}")
            rows[k, trial] = fields[2:]
    if list(lines) != ["# done"]:
        raise ValueError("incomplete or extra output")
    return rows


def samples(row):
    return [(word >> bit) & 3 for word in row[5:13] for bit in range(30, -1, -2)]


def compare(predictions, raw, ids):
    got = parse(raw, ids)
    bad = {}
    for k in ids:
        if got[k, 0] != got[k, 1]:
            bad[k] = "repeats differ"
    control = samples(got[-1, 0])
    edge = control.index(3)
    delay = edge - samples(predictions[-1]).index(3)
    if -1 in bad or not 0 <= delay <= 8 or control != [0]*edge + [3]*(128-edge):
        raise ValueError("unstable or invalid pin control")
    for k in ids:
        want, have = predictions[k], got[k, 0]
        if want[:5] + want[13:] != have[:5] + have[13:]:
            bad.setdefault(k, "state")
        trace = ([0]*delay + samples(want))[:128]
        if samples(have) != trace:
            pos = next(j for j, v in enumerate(samples(have)) if v != trace[j])
            bad.setdefault(k, f"sample {pos} expected {trace[pos]} got {samples(have)[pos]}")
    if -1 in bad:
        raise ValueError("control state mismatch")
    return delay, bad


def predict(raw, ids):
    rows = parse(raw, ids)
    result = {}
    for k in ids:
        a = rows[k, 0]
        assert a == rows[k, 1], k
        assert a[0] >> 20 == 8 and a[4] == 0 and a[13] == 1, k
        second = 18 + (a[0] & 15) + ((a[0] >> 4) & 15)
        assert a[second] == 16 and a[1] == 0, k
        result[k] = a
    return result


def coverage(config):
    from collections import Counter
    counts = Counter()
    for k in range(config["COUNT"]):
        pair = config["case"](k)
        assert sum(len(sm[-1])+1 for sm in pair) + 1 <= 32
        counts["shared_pin"] += pair[0][1] == pair[1][1]
        flags = []
        for i, (start, pin, dirs, div, shift, child, tx, words) in enumerate(pair):
            counts[f"div_{div/256:g}"] += 1
            counts["autopush"] += (shift >> 16) & 1
            counts["autopull"] += (shift >> 17) & 1
            counts["wrap"] += 1
            assert start + len(words) < (16 if not i else 32)
            for word in words + [child, start]:
                op = word & 0xe0ff
                kind = {0xa042: "nop", 0xa081: "mov_exec", 0xa002: "mov_pins",
                        0x4044: "in_y", 0x8020: "push", 0x80a0: "pull",
                        0x6001: "out_pins", start: "jmp"}.get(op)
                if op >> 13 == 7:
                    kind = "set_y" if op & 64 else "set_pins"
                if op >> 13 in (1, 6):
                    kind = {0xc000: "irq_set", 0xc020: "irq_wait", 0xc040: "irq_clear",
                            0x20c0: "wait_irq"}[op & ~31]
                    assert not op & 8
                    if kind in ("irq_wait", "wait_irq"):
                        flags.append((op & 4) | ((op + (i if op & 16 else 0)) & 3))
                    if op & 16:
                        counts[kind + "_relative"] += 1
                assert kind is not None
                counts[kind] += 1
                if word & 0x1000:
                    counts["side_dir" if dirs else "side_level"] += 1
                counts["delayed"] += bool(word & 0x700)
        assert flags[0] == flags[1]
        counts[f"shared_irq_{flags[0]}"] += 1
    print(dict(sorted(counts.items())))


def mutant(name):
    # Fresh module in memory, no imports of the replacement by other tests.
    changes = {
        "old": ("if self.measured and sm.phase and not irq & (1 << sm.wait_index):",
                "if False:"),
        "repeat": ("waiting = bool(irq & (1 << sm.wait_index))",
                   """waiting = bool(irq & (1 << sm.wait_index))
            if waiting and not sm.side_pindir:
                e.pins_mask = e.pins_val = 1 << sm.sideset_base"""),
        "priority": ("for i, e in enumerate(effects):\n            self.pad_out",
                     "for i, e in enumerate(reversed(effects)):\n            self.pad_out"),
        "short": ("or skip else delay", "or skip else max(delay-1, 0)"),
    }
    source = (SW / "mimic/model.py").read_text()
    before, after = changes[name]
    assert source.count(before) == 1
    source = source.replace(before, after)
    model_paths()
    scope = dict(__package__="mimic", __name__="mimic.model")
    exec(compile(source, name, "exec"), scope)
    return scope["Mimic"]


def collect(port, script, output):
    cmd = [sys.executable, "-u", "-m", "mpremote", "connect", port, "run", str(script)]
    with output.open("x", encoding="ascii") as log, subprocess.Popen(
            cmd, stdout=subprocess.PIPE, text=True) as proc:
        for line in proc.stdout:
            log.write(line)
            if line.startswith("#") or line.partition(" ")[0] in PROGRESS:
                print(line.rstrip(), flush=True)
                log.flush()
        if proc.wait():
            raise RuntimeError(f"mpremote failed, partial output in {output}")
    return output.read_text()


PROGRESS = {str(n) for n in range(0, 2048, 100)}


def reduced(k, removed):
    # Keep addresses, direction transitions and IRQ handshake intact.
    source = SCRIPT.read_text().replace("main(range(-1, COUNT))", f"main((-1, {k}))")
    return source.replace("pair = case(k)", f"""pair = case(k)
            if k >= 0:
                for i, j in {removed!r}:
                    pair[i][-1][j] = NOP""")


def shrink(k, config, oracle):
    ids = (-1, k)
    pair = config["case"](k)

    def symptom(removed):
        source = reduced(k, removed)
        predictions = predict(rehearse(ids, source=source), ids)
        _, bad = compare(predictions, oracle(source), ids)
        if bad.get(k) == "repeats differ":
            raise ValueError("cannot shrink unstable readings")
        return bad.get(k, "").split(" ")[0]

    target = symptom([])
    if not target:
        raise ValueError("case did not reproduce")
    removed = []
    for i, sm in enumerate(pair):
        for j, word in enumerate(sm[-1]):
            if word >> 13 in (1, 6) or word == config["NOP"] or (sm[2] and
                    (word & 0x1000 or word == 0xe000)):
                continue
            if symptom(removed + [(i, j)]) == target:
                removed.append((i, j))
    print(k, target, "replaced by NOP", removed)
    return reduced(k, removed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest="command", required=True)
    for name in ("coverage", "predict", "rehearse", "mutants"):
        cmds.add_parser(name)
    for name in ("run", "compare", "shrink"):
        sub = cmds.add_parser(name)
        if name != "compare":
            sub.add_argument("port")
        if name == "shrink":
            sub.add_argument("case", type=int)
        sub.add_argument("path", type=pathlib.Path)
    args = parser.parse_args()
    config = board()
    ids = range(-1, config["COUNT"])
    if args.command == "coverage":
        coverage(config)
        return
    if args.command == "predict":
        rows = predict(rehearse(), ids)
        with EXPECTED.open("x") as out:
            print("# MEASURED compatibility model predictions only. Pico measurements pending.", file=out)
            for k in ids:
                print(k, *rows[k], file=out)
        return
    rows = [list(map(int, line.split())) for line in EXPECTED.read_text().splitlines()
            if not line.startswith("#")]
    if [row[0] for row in rows] != list(ids):
        raise ValueError("incomplete predictions")
    predictions = {row[0]: row[1:] for row in rows}
    if args.command == "mutants":
        for name in ("old", "repeat", "priority", "short"):
            small = range(-1, 32)
            _, bad = compare(predictions, rehearse(small, mutant(name)), small)
            assert bad, name
            print(name, len(bad), "of 32, first", min(bad), bad[min(bad)])
        return
    if args.command == "shrink":
        if args.case not in ids or args.case < 0:
            parser.error("invalid case")
        args.path.mkdir()
        trials = iter(range(100))

        def oracle(source):
            path = args.path / str(next(trials))
            script = path.with_suffix(".py")
            script.write_text(source)
            return collect(args.port, script, path.with_suffix(".txt"))

        result = shrink(args.case, config, oracle)
        (args.path / "reduced.py").write_text(result)
        return
    if args.command == "rehearse":
        raw = rehearse()
    elif args.command == "run":
        raw = collect(args.port, SCRIPT, args.path)
    else:
        raw = args.path.read_text()
    delay, bad = compare(predictions, raw, ids)
    print("extra pin clocks", delay, "cases", len(ids)-1, "different", len(bad))
    for k, reason in bad.items():
        print(k, reason)
    if bad:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
