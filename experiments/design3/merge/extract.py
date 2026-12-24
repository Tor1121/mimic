# SPDX-License-Identifier: Apache-2.0
"""Keep the original drivers of the core and package outputs. Free leaf outputs."""
from collections import Counter
from hashlib import sha1, sha256
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
LEAVES = ["sm", "fifo", "store", "crc", "mrx", "seq", "spi"]
SM_OUTPUTS = ["pins_val", "pins_mask", "dirs_val", "dirs_mask"]
OBSERVE = {
    "raw_out": ("u_core.pad_out", 16), "raw_oe": ("u_core.pad_oe", 8),
    "inv_out": ("u_core.out_inv", 16), "inv_oe": ("u_core.oe_inv", 8),
    "core_out": ("u_core.pads_out", 16), "core_oe": ("u_core.pads_oe", 8),
    "core_n": ("u_core.rst_n", 1), "meta": ("rst_meta", 1),
    "irq_pin": ("u_core.irq_pin_en", 1), "irq": ("u_core.host_irq", 1),
}
INGRESS = {
    ("u_core.u_seq", key): (key, bits)
    for key, bits in [("sw_setup", 1), ("sw_go", 1), ("sw_addr", 7), ("sw_data", 32)]
}
INGRESS.update({("u_spi", k): (k, w) for k, w in [("miso", 1), ("dq_out", 3), ("dq_out_en", 1)]})


def require(condition, why):
    if not condition:
        raise ValueError(why)


def file_hashes(files):
    return {p.name: sha256(p.read_bytes()).hexdigest() for p in files}


def identify(src):
    """Recompute the flat source identity directly from the supplied files."""
    def object_id(kind, data):
        return sha1(f"{kind} {len(data)}\0".encode() + data).digest()

    names = sorted(src.iterdir())
    require(all(p.is_file() and not p.is_symlink() for p in names), "Expected staged flat src")
    data = b"".join(f"100644 {p.name}\0".encode() + object_id("blob", p.read_bytes()) for p in names)
    actual = object_id("tree", data).hex()
    ids = json.loads((HERE.parent / "identity.json").read_bytes())["variants"]
    variant, = [v for v in ["c2", "d2"] if ids[v]["src"] == actual]
    return variant, actual


def yosys(folder, name, script):
    job = folder / (name + ".ys")
    log = job.with_suffix(".log")
    job.write_text(script)
    with log.open("w") as f:
        done = subprocess.run(["yosys", "-Q", job.name], cwd=folder, stdout=f,
                              stderr=subprocess.STDOUT)
    report = log.read_text()
    if done.returncode:
        raise RuntimeError(f"{job} failed\n{report[-1500:]}")
    return report


def elaborate(src, folder, core, package, latch):
    # Define the build switch only for the outer module to select LATCH=1.
    # mimic_cfg itself uses its behavioral latch when testing that option.
    leaves = " ".join(f'"{src}/mimic_{name}.v"' for name in LEAVES)
    switch = "-DMIMIC_IHP_CELLS" if latch else ""
    yosys(folder, "read", f"""read_verilog -lib -I{src} {leaves}
read_verilog -defer -I{src} "{src}/mimic_cfg.v" "{core}"
read_verilog -defer {switch} "{package}"
hierarchy -check -top {package.stem}
proc
flatten
check -assert
write_json raw.json
""")


def cut(raw, out, package_name, latch, edited):
    """Replace only leaf output pins by independently variable inputs."""
    modules = json.loads(raw.read_bytes())["modules"]
    top = modules.pop(package_name)
    cells = top["cells"]
    ports = top["ports"]
    require(set(modules) == {"mimic_" + s for s in LEAVES}, "Unexpected module set")
    require(all(int(m["attributes"]["blackbox"], 2) for m in modules.values()), "Missing leaf")
    require(("damage" in ports) == edited, "Unexpected selector")
    counts = Counter(c["type"] for c in cells.values() if c["type"] in modules)
    require(counts == {m: 4 if m in ("mimic_sm", "mimic_fifo") else 1 for m in modules},
            "Wrong number of state machines or peripherals")
    require(int(cells["u_core.u_crc"]["parameters"]["LATCH"], 2) == latch,
            "Package used a different storage selection")
    incoming = {}
    for name in list(cells):
        cell = cells[name]
        if cell["type"] in modules:
            for port, bits in cell["connections"].items():
                if cell["port_directions"][port] == "output":
                    incoming[name, port] = bits
            if cell["type"] == "mimic_sm":
                i = int(cell["parameters"]["SM_ID"], 2)
                require(name == f"u_core.g_sm[{i}].u_sm" and
                        int(cell["parameters"]["MRX"], 2) == int(i == 0) and
                        int(cell["parameters"]["SUPPORT_COMPAT"], 2) == 1,
                        "Wrong state machine configuration")
            del cells[name]

    def add_port(name, direction, bits, width):
        require(name not in ports and len(bits) == width, f"Unexpected width of {name}")
        ports[name] = {"direction": direction, "bits": bits}

    # No two inputs may alias. In particular the high (non-pad) bits
    # of a machine output stay unconstrained even if unused downstream.
    inputs = [b for p in ports.values() if p["direction"] == "input" for b in p["bits"]]
    inputs += [b for signal in incoming.values() for b in signal]
    require(all(type(b) is int for b in inputs) and len(set(inputs)) == len(inputs),
            "Aliased or constant input at cut")
    for p in SM_OUTPUTS:
        rows = [incoming.pop((f"u_core.g_sm[{i}].u_sm", p)) for i in range(4)]
        require(all(len(row) == 32 for row in rows), "Truncated machine output")
        add_port(p, "input", sum(rows, []), 128)
    for src, (name, width) in INGRESS.items():
        add_port(name, "input", incoming.pop(src), width)
    for name, (net, width) in OBSERVE.items():
        add_port(name, "output", top["netnames"][net]["bits"], width)

    # Backward walk through every cell type, including state and reset.
    # No register is cut. Retain the exact original connections for
    # every driver. Unrelated PIO and FIFO logic need not enter SAT.
    drivers = {}
    for name, c in cells.items():
        for p, direction in c["port_directions"].items():
            if direction == "output":
                for b in c["connections"][p]:
                    require(b not in drivers, "Multiple drivers")
                    drivers[b] = name
    require(not (set(inputs) & drivers.keys()), "Cut an internal driver")
    work = [b for p in ports.values() if p["direction"] == "output" for b in p["bits"]]
    seen, used = set(), set()
    while work:
        bit = work.pop()
        if not isinstance(bit, int) or bit in seen:
            continue
        seen.add(bit)
        name = drivers.get(bit)
        if name is None or name in used:
            continue
        used.add(name)
        for p, direction in cells[name]["port_directions"].items():
            if direction == "input":
                work.extend(cells[name]["connections"][p])
    require(seen <= set(inputs) | drivers.keys(), "Unknown wire in output cone")
    if not edited:
        for p in SM_OUTPUTS:
            lanes = [i for i, b in enumerate(ports[p]["bits"]) if b in seen]
            n = 16 if p.startswith("pins_") else 8
            require(lanes == [32*i+j for i in range(4) for j in range(n)],
                    f"Unexpected lane connectivity from {p}")
    rest = sorted(b for bits in incoming.values() for b in bits if b in seen)
    require(rest, "Missing interrupt inputs")
    add_port("other", "input", rest, len(rest))
    kept = {n: cells[n] for n in sorted(used)}
    require(all(type(bit) is int or bit in ("0", "1")
                for c in kept.values() for bits in c["connections"].values() for bit in bits),
            "Unspecified bit constant in retained logic")
    for key in ("raw_out", "raw_oe", "inv_out", "inv_oe"):
        expect = "$dlatch" if latch and key.startswith("inv_") else "$adff"
        for bit in ports[key]["bits"]:
            driver = kept[drivers[bit]]
            require(driver["type"] == expect and bit in driver["connections"]["Q"],
                    f"Unexpected storage on {key}")
    nets = {n: {"bits": p["bits"], "hide_name": 0} for n, p in ports.items()}
    dut = {"ports": ports, "netnames": nets, "cells": kept}
    out.write_text(json.dumps({"modules": {"pad_dut": dut}}, separators=(",", ":")))
    return len(rest)
