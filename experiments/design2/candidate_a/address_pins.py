"""Program both endpoints over SPI and check all reply edges on RTL or routed gates."""
import argparse
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from endpoints import arm
import bus_oracle

HERE = Path(__file__).resolve().parent


def setup(program):
    from mimic.host import Host
    from mimic.spi import SpiBus

    commands = []

    def send(data):
        if not data[0] & 128 or len(data) not in (3, 5):
            raise ValueError("unexpected transaction")
        commands.append(data)
        return bytes(len(data))

    words = arm(Host(SpiBus(send)), program)
    padding = 32768 - 96 - 24 - sum(16 + 64*len(s) for s in commands)
    if padding < 10:
        raise ValueError("setup does not fit")
    lines = [f"repeat ({padding}) tick();"]
    lines += [f"write_spi({len(s)*8}, 40'h{s.hex()});" for s in commands]
    return "\n".join(lines)+"\n", words, len(commands)


def run(chip, netlist, programs, work):
    sys.path.insert(0, str(chip / "sw"))
    top, = re.findall(r'^  top_module: +"?(\w+)', (chip / "info.yaml").read_text(), re.M)
    cmd = ["iverilog", "-g2012", "-DDUT="+top, "-s", "bench", "-o", "image"]
    if netlist is None:
        digest = "rtl"
        cmd += ["-I"+str(chip / "src"), *sorted((chip / "src").glob("*.v"))]
    else:
        ref = Path(os.environ["PDK_ROOT"]) / "ihp-sg13cmos5l/libs.ref"
        cells, ram = [ref / ("sg13cmos5l_" + k) / "verilog" for k in ("stdcell", "sram")]
        data = netlist.read_bytes()
        if netlist.suffix == ".gz":
            data = gzip.decompress(data)
        digest = sha256(data).hexdigest()
        (work / "gate.v").write_bytes(data)
        cmd += ["-DFUNCTIONAL", "-DSIM", cells / "sg13cmos5l_udp.v", cells / "sg13cmos5l_stdcell.v",
                ram / "RM_IHPSG13_1P_core_behavioral_bm_bist.v", ram / "RM_IHPSG13_1P_1024x16_c2_bm_bist.v",
                "gate.v"]
    for program in programs:
        script, words, transfers = setup(program)
        (work / "setup.vh").write_text(script)
        subprocess.run([*cmd, HERE / "address_pins.sv"], cwd=work, check=True)
        log = work / (program + ".log")
        with log.open("w") as out:
            subprocess.run(["vvp", "image"], cwd=work, stdout=out, check=True)
        lines = log.read_text().splitlines()
        if [s for s in lines if s.startswith("DONE")] != ["DONE 475159"]:
            raise ValueError("wrong number of clocks")
        result = bus_oracle.audit(program, lines)
        result.update(instructions=words, spi=transfers, nl=digest, clocks=475159,
                      setup_sha256=sha256(script.encode()).hexdigest())
        print(json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chip", type=Path)
    parser.add_argument("programs", nargs="+", choices=("two", "poll", "three"))
    parser.add_argument("--gates", type=Path)
    parser.add_argument("--keep", type=Path)
    a = parser.parse_args()
    if a.keep:
        a.keep.mkdir()
        run(a.chip.resolve(), a.gates, a.programs, a.keep.resolve())
    else:
        with TemporaryDirectory() as place:
            run(a.chip.resolve(), a.gates, a.programs, Path(place))
