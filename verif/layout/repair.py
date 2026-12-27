"""Incremental electrical repair in the same LibreLane environment as the build.

    python3 verif/layout/repair.py /build /build/repaired [--strengthen] [--hold] [--follow]

The first directory needs the original design files, checks, netlist and
pre-fill routing database. The second must be new or empty. Keep the original run
available for the tools to resolve the paths in its state files. Use
--strengthen to try larger cells on slow paths before routing. Check
the final slacks, including hold, even if every electrical limit passes.
Use --hold to delay register data on a build with short paths. The
selection includes inputs with less than 0.18 ns of hold slack. One delay
cell per affected net may cost setup slack or leave a hold violation.
Use --follow for an extra sizing pass if the first still predicts a
setup failure. It implies --strengthen and rechecks the worst path as
each gate changes. All estimates use the old wires.
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

if __package__:
    from .electrical import cells, explain
    from .minimum import DELAY, choose_delays
else:
    from electrical import cells, explain
    from minimum import DELAY, choose_delays


def configuration(merged, nets, sizes=None, delays=None):
    config = json.loads(merged)
    if not nets and not sizes:
        raise ValueError("No electrical violations to repair")
    config["meta"]["substituting_steps"]["-OpenROAD.DetailedRouting"] = "Mimic.SplitLongNets"
    config.update(settings(nets, sizes, delays))
    return config


def settings(nets, sizes=None, delays=None):
    """The three step inputs, computed entirely from the measured route."""
    if not set(delays or {}).issubset(nets):
        raise ValueError("Missing net for hold repair")
    return {
        "MIMIC_REPAIR_NETS": nets,
        "MIMIC_REPAIR_SIZES": [s for inst, pair in (sizes or {}).items() for s in (inst, *pair)],
        "MIMIC_HOLD_PINS": [pin for pins in (delays or {}).values() for pin in pins],
    }


def verify_buffers(before, after, nets, sizes=None, delays=None):
    """Bypass the new buffers and compare every original instance and connection."""
    old = {name: (cell, pins) for name, cell, pins in cells(before)}
    new = {name: (cell, pins) for name, cell, pins in cells(after)}
    for inst, (weaker, stronger) in (sizes or {}).items():
        kind, pins = old[inst]
        prefix, drive = weaker.rsplit("_", 1)
        if kind != weaker or stronger != f"{prefix}_{2*int(drive)}":
            raise ValueError(f"Invalid size change for {inst}")
        old[inst] = stronger, pins
    delays = delays or {}
    delayed = set()
    buffers = {}
    diode = "sg13cmos5l_antennanp"
    for name in new.keys() - old.keys():
        kind, pins = new[name]
        if kind == diode:
            continue
        expected = DELAY if pins.get("A") in delays else "sg13cmos5l_buf_4"
        if kind != expected or set(pins) != {"A", "X"}:
            raise ValueError(f"Unexpected new instance {name}")
        buffers[pins["X"]] = pins["A"]
    if sorted(buffers.values()) != sorted(nets):
        raise ValueError("Expected one new buffer per selected net")
    loaded = set()
    for name, (kind, pins) in old.items():
        cell, links = new[name]
        if kind != cell or pins != {p: buffers.get(n, n) for p, n in links.items()}:
            raise ValueError(f"Connection changed at {name}")
        if kind != diode:
            loaded.update(buffers.keys() & links.values())
            for port, net in links.items():
                if buffers.get(net) in delays:
                    delayed.add(f"{name}/{port}")
    if loaded != buffers.keys():
        raise ValueError("A new branch has no original logic load")
    if delayed != {pin for group in delays.values() for pin in group}:
        raise ValueError("Unexpected load on a new delay cell")
    return len(old), len(buffers)


def routed_netlist(run):
    state, = run.glob("*-openroad-detailedrouting/state_out.json")
    return Path(json.loads(state.read_text())["nl"]).read_text()


def plan(build, strengthen, hold, follow):
    nets = explain(build)
    delays = choose_delays(build) if hold else {}
    for net in sorted(delays.keys() & set(nets)):
        # The buffer for the electrical limit delays this input as well.
        print(f"One buffer for both faults on {net}")
        del delays[net]
    nets.extend(delays)
    sizes = {}
    if strengthen or follow:
        if __package__:
            from .strength import choose
        else:
            from strength import choose
        sizes = choose(build, follow=follow)
    return nets, sizes, delays


def repair(build, output, strengthen=False, hold=False, follow=False):
    run = build / "runs/wokwi"
    drt, = run.glob("*-openroad-detailedrouting")
    state = drt / "state_out.json"
    if not Path(json.loads(state.read_text())["odb"]).is_file():
        raise FileNotFoundError("The routed, pre-fill database must still be present")
    resolved = (run / "resolved.json").read_text()
    flow = json.loads(resolved)
    source = Path(flow["DESIGN_DIR"])
    if flow["STD_CELL_LIBRARY"] != "sg13cmos5l_stdcell":
        raise ValueError("The buffer and load policy is specific to sg13cmos5l")
    nets, sizes, delays = plan(build, strengthen, hold, follow)
    config = configuration((source / "config_merged.json").read_text(), nets, sizes, delays)
    output.mkdir(exist_ok=True)
    if any(output.iterdir()):
        raise FileExistsError(f"Output directory is not empty: {output}")
    custom = output / "config.json"
    custom.write_text(json.dumps(config, indent=2))
    target = output / "runs/wokwi"
    target.mkdir(parents=True)
    scripts = Path(__file__).resolve().parents[2] / "src"
    paths = [str(scripts), *filter(None, os.getenv("PYTHONPATH", "").split(os.pathsep))]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(paths), PYTHONDONTWRITEBYTECODE="1")
    cmd = [sys.executable, "-m", "librelane", "--manual-pdk", "--pdk-root", flow["PDK_ROOT"],
           "--pdk", flow["PDK"], "--design-dir", str(source), "--run-tag", "wokwi",
           "--force-run-dir", str(target), "--hide-progress-bar", "-j", "4",
           "--from", "Mimic.SplitLongNets", "--with-initial-state", str(state),
           "--to", "OpenROAD.STAPostPNR", str(custom)]
    with (output / "flow.log").open("w") as log:
        subprocess.run(cmd, cwd=source.parent, stdout=log, stderr=subprocess.STDOUT,
                       env=env, check=True)
    updated = json.loads((target / "resolved.json").read_text())
    if updated != configuration(resolved, nets, sizes, delays):
        raise ValueError("Other flow settings changed during repair")
    sta, = target.glob("*-openroad-stapostpnr/state_out.json")
    metrics = json.loads(sta.read_text())["metrics"]
    for key in ("route__drc_errors", "antenna__violating__nets", "antenna__violating__pins",
                "design__critical_disconnected_pin__count", "route__antenna_violation__count"):
        if metrics[key] != 0:
            raise ValueError(f"Routed check failed for {key}")
    original, added = verify_buffers(routed_netlist(run), routed_netlist(target), nets, sizes, delays)
    print(f"Checked {original:,} original cells, {len(sizes)} resized, "
          f"{added-len(delays)} new buffers and {len(delays)} new delay cells")
    if hold and metrics["timing__hold_vio__count"]:
        raise SystemExit("Hold violations remain")
    if explain(output):
        raise SystemExit("Electrical violations remain")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--strengthen", action="store_true", help="also size gates on slow paths")
    parser.add_argument("--hold", action="store_true", help="delay short data paths")
    parser.add_argument("--follow", action="store_true", help="also size gates on new critical paths")
    args = parser.parse_args()
    repair(args.build.resolve(), args.output.resolve(), args.strengthen, args.hold, args.follow)
