# SPDX-License-Identifier: Apache-2.0
"""Bind two recorder outputs to the exact staged and upstream inputs."""
import argparse
from hashlib import sha1, sha256
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
UPSTREAM = "21c88f7e7f1ed4f8cab09aa5172944507686d4cf"
EXTRAS = ("sw/tests/test_additions.py", "sw/tests/test_fits.py", "sw/tools/fits.py",
          "docs/what-each-addition-buys.md")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=REPO)


def spec(tree, *names):
    result = {}
    for line in git("ls-tree", "-r", "-z", tree, "--", *names).split(b"\0"):
        if not line:
            continue
        entry, name = line.decode().split("\t", 1)
        _, kind, blob = entry.split()
        if kind != "blob":
            raise ValueError(name)
        result[name] = blob
    return result


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def helper_digest():
    files = {
        "design3/additions": "check48.py",
        "design3/overlap": ("traffic.py check_overlap.py audit.py fast_spi.py links.py live48.py "
                            "usb48.pio solo.py solo.pio checked_udp.pio wire_ipv4.py"),
        "design3/report": "bench.py relay.py relay.pio",
        "design3/loop": "single.py turn.py peers.py exchange.pio varying.py variable.pio kernel.json",
        "design2/ethernet48": "exchange.py line48.py tx48.pio",
        "design2/startup": "last_read.py",
    }
    names = sorted(Path(group, f) for group, paths in files.items() for f in paths.split())
    manifest = "".join(f"{digest(REPO/'experiments'/p)}  {p}\n" for p in names)
    return sha256(manifest.encode()).hexdigest()


def identity(variant, staged, folder):
    chip = folder/"chip"
    ids = json.loads((HERE.parent/"identity.json").read_bytes())["variants"][variant]
    tree = ids["tree"]
    if git("rev-parse", tree+":src").decode().strip() != ids["src"]:
        raise ValueError("Different RTL tree")
    original = spec(tree, "src", "sw", "verif/replay", "docs/protocols.md",
                    "flow/fpga/de10_standard/vga/vga.pio")
    extra = spec(UPSTREAM, *EXTRAS)
    if set(extra) != set(EXTRAS) or spec(tree, *EXTRAS):
        raise ValueError("Expected exactly four new files")
    replay = spec(UPSTREAM, "verif/replay")
    if replay != {n: b for n, b in original.items() if n.startswith("verif/replay/")}:
        raise ValueError("Changed recorder or simulator sources")
    simulator = staged/"verif/replay/obj_dir/Vreplay_top"
    if simulator.is_symlink() or not simulator.is_file():
        raise ValueError("Expected an executable built on this staged chip")
    for name, key in {**original, **extra}.items():
        f = chip/name
        data = f.read_bytes()
        if f.is_symlink() or sha1(f"blob {len(data)}\0".encode()+data).hexdigest() != key:
            raise ValueError(f"Changed file in test copy: {name}")
        if name.startswith("src/") or name in replay:
            reference = staged/name
            if reference.read_bytes() != data:
                raise ValueError(f"Different simulator input: {name}")
            if (name.endswith((".v", ".vh", ".cpp", "Makefile")) and
                    reference.stat().st_mtime_ns > simulator.stat().st_mtime_ns):
                raise ValueError(f"Simulator predates {name}")
    return dict(variant=variant, tree=tree, src=ids["src"], upstream=UPSTREAM, extra_blobs=extra,
                recorder_blob=replay["verif/replay/recorder.py"], simulator_sha256=digest(simulator),
                helpers_sha256=helper_digest())


def counts(tsv, log):
    rows = {}
    for line in tsv.read_text().splitlines():
        name, models, clocks, verdict = line.split("\t")
        if name in rows or verdict != "identical":
            raise ValueError(line)
        rows[name] = int(models), int(clocks)
    totals = (len(rows), sum(r[0] for r in rows.values()), sum(r[1] for r in rows.values()))
    data = log.read_text()
    result = re.findall(r"^replayed on the Verilog: (\d+) tests, (\d+) chips, (\d+) clocks$", data, re.M)
    passed = re.findall(r"^(\d+) passed in ", data, re.M)
    if result != [tuple(map(str, totals))] or passed != [str(len(rows))]:
        raise ValueError(f"Missing or inconsistent test results in {log}")
    if not rows or "left out" in data:
        raise ValueError(f"No tests or excluded models in {log}")
    return rows


def check_launches(jobs):
    common, late = jobs["full"], jobs["late"]
    for key in ("usb_first_1500_sha256", "usb_windows", "crc_steps", "loaded",
                "rx_stream", "tx_stream", "service_rx_pushes", "service_tx_pops",
                "host_tx_writes", "host_store_writes", "host_store_reads"):
        if common[key] != late[key]:
            raise ValueError(f"Changed {key} between full and delayed launches")
    for name in ("independent", "full", "late"):
        job = jobs[name]
        flags = [0, 1, 2, 5, 6, 7] if name == "full" else [0, 1, 2, 6, 7]
        if job["flags_high"] != flags:
            raise ValueError(f"Unexpected flags in {name}")
    if common["order"]["shared"] != 500 or common["order"]["violations"]:
        raise ValueError("Unsafe common launch")
    if late["order"]["shared"] != 500 or not late["order"]["violations"]:
        raise ValueError("Delayed launch did not overwrite live data")
    if (common["wire"]["fcs_sent"] != late["wire"]["fcs_sent"] or
            common["wire"]["fcs_sent"] != common["wire"]["fcs_computed"] or
            late["wire"]["fcs_sent"] == late["wire"]["fcs_computed"]):
        raise ValueError("Expected a wrong outgoing frame check on the delayed launch only")


def results(folder):
    upstream = counts(folder/"recorder.tsv", folder/"log")
    jobs = counts(folder/"jobs.tsv", folder/"jobs.log")
    summary = {}
    active = {}
    for group in (upstream, jobs):
        for name, pair in group.items():
            path, case = name.split("::")
            source = Path(path).name
            if source not in ("test_additions.py", "test_fits.py", "check48.py"):
                raise ValueError(f"Unexpected suite {source}")
            stats = summary.setdefault(source, dict(cases=0, models=0, clocks=0))
            stats["cases"] += 1
            stats["models"] += pair[0]
            stats["clocks"] += pair[1]
            static = source == "test_fits.py" or case == "test_catalogue"
            if (static and pair != (0, 0)) or (not static and min(pair) <= 0):
                raise ValueError(f"Wrong scope for {name}")
            if not static:
                active[case] = pair
    scope = {name: (r["cases"], r["models"]) for name, r in summary.items()}
    if scope != {"test_additions.py": (10, 41), "test_fits.py": (69, 0), "check48.py": (6, 5)}:
        raise ValueError(f"Wrong suite size {scope}")
    if summary["test_additions.py"]["clocks"] != 823248:
        raise ValueError("Unexpected wire trial length")
    details = [json.loads(line) for line in (folder/"jobs.jsonl").read_text().splitlines()]
    jobs = {r["job"]: r for r in details}
    if len(details) != 9 or len(jobs) != 9:
        raise ValueError("Missed a catalogue comparison or measured workload")
    check_launches(jobs)
    for name in ("independent", "full", "late", "forward", "variable_reply"):
        case = f"test_{name}" if name in ("forward", "variable_reply") else f"test_independent[{name}]"
        if (active[case] != (1, jobs[name]["replay_clocks"]) or
                not re.fullmatch("[0-9a-f]{64}", jobs[name]["replay_sha256"])):
            raise ValueError(f"Incomplete pin record for {name}")
    return dict(summary=summary, upstream_sha256=digest(folder/"recorder.tsv"),
                jobs_sha256=digest(folder/"jobs.tsv"),
                active_models_and_clocks={k: list(pair) for k, pair in active.items()},
                details=details)


def paired(folder, reference=None, *, include_e1=False):
    """Keep the common counters once after comparing complete receipts."""
    launches = {}
    common = []
    variants = ("c2", "d2", "e1") if include_e1 else ("c2", "d2")
    ids = json.loads((HERE.parent/"identity.json").read_bytes())["variants"]
    for v in variants:
        receipt = json.loads((folder/v/"receipt.json").read_bytes())
        if receipt.pop("variant") != v:
            raise ValueError(f"Wrong variant {v}")
        launches[v] = {key: receipt.pop(key) for key in ("tree", "src", "simulator_sha256")}
        if (any(launches[v][key] != ids[v][key] for key in ("tree", "src")) or
                not re.fullmatch(r"[0-9a-f]{64}", launches[v]["simulator_sha256"])):
            raise ValueError(f"Wrong simulator inputs for {v}")
        common.append(receipt)
    if any(item != common[0] for item in common[1:]):
        raise ValueError("Receipts differ outside their staged inputs")
    if len({stage["simulator_sha256"] for stage in launches.values()}) != len(variants):
        raise ValueError("Reused a replay executable among chips")
    if include_e1:
        for v in variants:
            # Reread both raw tables, simulation logs and the job details.
            for key, value in results(folder/v).items():
                if common[0][key] != value:
                    raise ValueError(f"Stale {v} result for {key}")
    record = dict(stages=launches, **common[0])
    if reference is not None:
        expected = json.loads(reference.read_bytes())
        # Build paths and compiler versions may affect the binaries.
        for v, stage in launches.items():
            expected["stages"][v]["simulator_sha256"] = stage["simulator_sha256"]
        if expected != record:
            raise ValueError("Inputs or results differ from the saved run")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    for name in ("inputs", "verify"):
        command = commands.add_parser(name)
        command.add_argument("variant", choices=("c2", "d2", "e1"))
        command.add_argument("staged", type=Path)
        command.add_argument("out", type=Path)
    pair = commands.add_parser("pair")
    pair.add_argument("out", type=Path)
    pair.add_argument("--reference", type=Path)
    pair.add_argument("--include-e1", action="store_true")
    args = parser.parse_args()
    if args.operation == "pair":
        record = paired(args.out, args.reference, include_e1=args.include_e1)
    else:
        record = identity(args.variant, args.staged, args.out)
    if args.operation == "verify":
        if json.loads((args.out/"inputs.json").read_bytes()) != record:
            raise ValueError("Inputs changed during replay")
        record.update(results(args.out))
    print(json.dumps(record, indent=2))
