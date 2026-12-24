#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Replay the unedited E1/Pico suite against E2, outside the published ledger."""
import argparse
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from weakref import WeakKeyDictionary

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "measured"
RECEIPT = HERE / "e2_check.json"
BIN = "verif/replay/obj_dir/Vreplay_top"
SOURCES = json.loads((HERE.parent / "identity.json").read_bytes())["variants"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pytest_configure(config):
    """Tap the same E1 steps that the recorder sends to the E2 binary."""
    import recorder
    from mimic.store import MimicStore
    path = Path(os.environ["D3_E2"]) / "sw/mimic"
    spec = importlib.util.spec_from_file_location("d3_e2", path / "__init__.py")
    package = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = package
    spec.loader.exec_module(package)
    from d3_e2 import model
    from d3_e2.store import MimicStore as Second
    require(Path(model.__file__).resolve() == path / "model.py" and Second is not MimicStore,
            "need independent E2 software")
    live = WeakKeyDictionary()
    config.d3_counts = [0, 0]
    original = recorder._send

    def compare(obj, core, pins, bus, mid, expected):
        require(type(obj) is MimicStore, "unexpected simulator")
        if obj not in live:
            live[obj] = Second()
            config.d3_counts[0] += 1
        e2 = live[obj]
        actual = e2.step(pins, bus, mid)
        require((actual, e2.pads_out, e2.pads_oe) == (expected, obj.pads_out, obj.pads_oe),
                "E2 model differs from E1 at step %d" % config.d3_counts[1])
        require(not any(sm.wdt_en for sm in (*core.sm, *e2.core.sm)), "watchdog unexpectedly enabled")
        config.d3_counts[1] += 1
        original(obj, core, pins, bus, mid, expected)

    recorder._send = compare


def pytest_sessionfinish(session, exitstatus):
    if exitstatus == 0:
        with Path("models.json").open("x") as f:
            json.dump(session.config.d3_counts, f)


def reference():
    sys.path.insert(0, str(ARCHIVE))
    import evidence as E
    import matrix as M
    rows = E.archive()
    results = M.rows_from_table((ARCHIVE / "rows.tsv").read_text())["E1"]
    logs = [line.split("\t", 1)[1] for line in (ARCHIVE / "native.tsv").read_text().splitlines()
            if line.startswith("E1\t")]
    n, chips, clocks = M.check_receipt(logs, "E1")
    diff = [f"{r.group}/{r.key}" for r in rows if not E.same(r.group, results[r.group, r.key], r.observed)]
    digest = json.dumps(sorted(results.items()), sort_keys=True, separators=(",", ":")).encode()
    receipt = dict(sources={k: SOURCES[k]["src"] for k in ("e1", "e2")}, tests=n, chips=chips,
                   clocks=clocks, observations=len(results), differences=diff,
                   values_sha256=sha256(digest).hexdigest(),
                   tests_sha256=sha256("\n".join(sorted(logs)).encode()).hexdigest())
    return results, logs, receipt


def rerun(e1, e2, work):
    work.mkdir()
    for name, root in (("e1", e1), ("e2", e2)):
        subprocess.run(["git", "diff", "--quiet", "--exit-code", SOURCES[name]["tree"],
                        "--", "src", "sw/mimic", "verif/replay"], check=True, cwd=root)
    # Enabled watchdog control from the separate recovery test. This checks
    # the actual binaries, since a source-tree ID cannot identify a build.
    sys.path.insert(0, str(HERE.parent / "merge"))
    import watchdog
    setup = watchdog.build(64, 0xdf24)
    data = watchdog.finish(setup, 2)
    watchdog.check(e1 / BIN, data, len(setup) // watchdog.RECORD.size + 2)
    watchdog.check(e2 / BIN, data, None)
    print("Enabled watchdog distinguishes E1 and E2", flush=True)
    results, logs, receipt = reference()
    import matrix as M
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTEST_ADDOPTS="-p no:cacheprovider",
               PYTHONPATH=os.pathsep.join(map(str, (e1 / "sw", e2 / "verif/replay", HERE))),
               D3_E2=str(e2), PICO_CHIP="E1", REPLAY_SIM=str(e2 / BIN), TMPDIR=str(work),
               NEW_TRACE=str(work / "trace"), REPLAY_LOG=str(work / "test.tsv"))
    subprocess.run([sys.executable, "-B", "-m", "pytest", "--noconftest", "--rootdir", ARCHIVE,
                    "-q", "-s", "-x", "-p", "recorder", "-p", "e2_check",
                    ARCHIVE / "replay_pico.py", ARCHIVE / "replay_older.py"],
                   check=True, env=env, cwd=work)
    require(json.loads((work / "models.json").read_bytes()) == [receipt["chips"], receipt["clocks"]],
            "incomplete E2 model run")
    require(sorted((work / "test.tsv").read_text().splitlines()) == sorted(logs), "test receipts differ")
    require(M.load_trace(work / "trace", "E1") == results, "E1 observations differ")
    with (work / "e2_check.json").open("x") as f:
        print(json.dumps(receipt, indent=2), file=f)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, nargs=3, metavar=("E1", "E2", "FRESH"))
    args = parser.parse_args()
    record = rerun(*(x.resolve() for x in args.run)) if args.run else reference()[2]
    if not args.run or RECEIPT.exists():
        require(json.loads(RECEIPT.read_bytes()) == record, "receipt differs from E1 ledger")
    print(json.dumps(record, indent=2))
