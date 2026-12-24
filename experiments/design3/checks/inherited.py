# SPDX-License-Identifier: Apache-2.0
"""Check two complete, fixed SPI workloads from the tagged candidate."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ORIGIN = "773f7fb7de14f41ede6586c1e976e08766734a80"
ROOT = Path(__file__).resolve().parents[3]
PIN_COUNT = dict(c2=5724, d2=5726, e1=5742)
ACK = [("65", "0", "40", "35"), ("65", "1", "40", "35"), ("64", "1", "39", "34")]


def require(test, reason):
    if not test:
        raise ValueError(reason)


def files(work):
    archive = subprocess.check_output(["git", "archive", ORIGIN, "experiments/design2"], cwd=ROOT)
    subprocess.run(["tar", "-x", "-C", work], input=archive, check=True)
    source = work/"experiments/design2/candidate_a"
    prior = json.loads((source/"identity.json").read_bytes())
    require(prior["src"] == "9ee3be291a15e3c1265f8ba729b41dde86263eca", "Different reference")
    return source


def script(path, *args, cwd):
    data = subprocess.check_output([sys.executable, "-B", path, *args], cwd=cwd)
    return json.loads(data)


def gated_switch(source, chip, work, nl, count):
    # The old gate runner pins its own number of storage cells. Reuse
    # the exact command generator, monitor and HDL in an additional runner.
    sys.path.insert(0, str(source))
    import saved_switch
    from check import monitor
    sys.path[:0] = [str(chip / part) for part in ("sw", "sw/tests")]
    result = saved_switch.stimulus(work)
    raw = nl.read_bytes()
    cells = monitor(raw.decode(), work)
    require(len(cells) == count and len({n for _, n in cells}) == count, "Wrong state count")
    require(sum("_dlhrq_" in t for t, _ in cells) == 2963, "Wrong latch count")
    pdk = Path(os.environ["PDK_ROOT"])/"ihp-sg13cmos5l/libs.ref"
    std, mem = [pdk/("sg13cmos5l_"+name)/"verilog" for name in ("stdcell", "sram")]
    subprocess.run(["iverilog", "-g2012", "-DFUNCTIONAL", "-DSIM", "-s", "saved_crc",
                    "-o", "image", std/"sg13cmos5l_udp.v", std/"sg13cmos5l_stdcell.v", nl,
                    mem/"RM_IHPSG13_1P_core_behavioral_bm_bist.v",
                    mem/"RM_IHPSG13_1P_1024x16_c2_bm_bist.v", source.parent/"startup/last_pins.sv"],
                   cwd=work, check=True)
    for mode in ("pin", "state", "normal"):
        run = subprocess.run(["vvp", "image", "+"+mode], cwd=work, text=True, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT)
        output = run.stdout
        if mode != "normal":
            require(run.returncode and f"unknown {mode} after rise 150" in output, output[-520:])
            continue
        require(not run.returncode and "ERROR" not in output, output[-520:])
        replies = re.findall(r"^PACKET bytes=(\d+) ok=(\d+) poll=(\d+) writes=34 reads=(\d+)$", output, re.M)
        require(replies == ACK, output[-520:])
        (clocks, transfers, saved), = re.findall(
            r"^PASS saved bit rises=(\d+) transfers=(\d+) state=(\d+)$", output, re.M)
        require(int(saved) == count and int(transfers) == result["transfers"], "Missed state or requests")
        result.update(nl=sha256(raw).hexdigest(), clocks=int(clocks), state=count, injected_x=["pin", "state"])
    return json.loads(json.dumps(result))


def run(chip, variant, work, nl=None, only=None):
    source = files(work)
    result = dict(reference=ORIGIN, variant=variant, nl=sha256(nl.read_bytes()).hexdigest() if nl else "rtl")
    if only != "address":
        where = work/"switch"
        where.mkdir()
        want = json.loads((source/"switch.json").read_bytes())["rtl"]
        if nl:
            want.update(nl=result["nl"], state=PIN_COUNT[variant])
            got = gated_switch(source, chip, where, nl, PIN_COUNT[variant])
        else:
            got = script(source/"saved_switch.py", chip, cwd=where)
        require(want == got, f"Different receive window: {got}")
        result["switch"] = got
        print("Three receive windows and two fault controls passed", flush=True, file=sys.stderr)
    if only != "switch":
        where = work/"address"
        where.mkdir()
        pins = json.loads((source/"endpoints.json").read_bytes())["pins"]
        want, = [p for p in pins if p["program"] == "two"]
        want["nl"] = result["nl"]
        got = script(source/"address_pins.py", chip, "two", *(["--gates", nl] if nl else []), cwd=where)
        require(want == got, f"Different reply trace: {got}")
        result["address"] = got
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chip", type=Path)
    parser.add_argument("variant", choices=PIN_COUNT)
    parser.add_argument("--gates", type=Path)
    parser.add_argument("--only", choices=["switch", "address"])
    args = parser.parse_args()
    with TemporaryDirectory() as place:
        results = run(args.chip.resolve(), args.variant, Path(place),
                      args.gates.resolve() if args.gates else None, args.only)
    print(json.dumps(results, indent=2))
