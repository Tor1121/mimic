# SPDX-License-Identifier: Apache-2.0
"""Check one real SPI upload and three video layers on RTL or routed gates."""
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

HERE = Path(__file__).resolve().parent


def transfers(variant, mode, alpha=5, sdk=False):
    from mimic.host import Host
    from mimic import regs as R
    from mimic.spi import SpiBus
    from scanline import arm

    tx = []

    def send(data):
        assert data[0] & 128 and len(data) in (3, 5)
        # Consecutive words for the instruction port or a TX queue
        # can use one SPI command. Never combine configuration writes.
        addr = data[0] & 127
        if tx and data[0] == tx[-1][0] and addr in streamable:
            tx[-1] += data[1:]
        else:
            tx.append(data)
        assert len(tx[-1]) <= 33
        return bytes(len(data))

    streamable = {R.IMEM_DATA, *(R.sm_reg(i, R.SM_TXF) for i in range(4))}
    arm(Host(SpiBus(send)), variant, mode, alpha, sdk)
    return tx


def run(chip, work, variant, mode, alpha, gate, latch, sdk):
    sys.path.insert(0, str(chip / "sw"))
    from scanline import check_trace, expected

    tx = transfers(variant, mode, alpha, sdk)
    script = "".join(f"send({len(b) * 8}, 264'h{b.hex()});\n" for b in tx)
    (work / "launch.vh").write_text(script)
    top, = re.findall(r'^  top_module: +"?(\w+)', (chip / "info.yaml").read_text(), re.M)
    command = ["iverilog", "-g2012", "-s", "bench", "-DDUT=" + top, "-o", "image"]
    kind = "ff"
    macro = "RM_IHPSG13_1P_1024x16_c2_bm_bist.v"
    if gate or latch:
        ref = Path(os.environ["PDK_ROOT"]) / "ihp-sg13cmos5l/libs.ref"
        cells = ref / "sg13cmos5l_stdcell/verilog"
        ram = ref / "sg13cmos5l_sram/verilog"
        command += ["-DFUNCTIONAL", "-DSIM", cells / "sg13cmos5l_udp.v", cells / "sg13cmos5l_stdcell.v",
                    ram / "RM_IHPSG13_1P_core_behavioral_bm_bist.v", ram / macro]
    if gate:
        source = gate.read_bytes()
        if gate.suffix == ".gz":
            source = gzip.decompress(source)
        (work / "gate.v").write_bytes(source)
        kind = sha256(source).hexdigest()
        command.append("gate.v")
    else:
        if latch:
            kind = "latch+macro"
            command += ["-DMIMIC_IHP_CELLS", "-DMIMIC_SRAM_MACRO"]
        # The same filename in src/ is a port declaration for synthesis.
        command.append("-I" + str(chip / "src"))
        command += sorted(p for p in (chip / "src").glob("*.v") if p.name != macro)
    subprocess.run(command + [HERE / "scan_pins.sv"], cwd=work, check=True)
    process = subprocess.run(["vvp", "image"], cwd=work, text=True, stdout=subprocess.PIPE)
    if process.returncode or "DONE " not in process.stdout:
        raise RuntimeError("incomplete simulation\n" + process.stdout[-1200:])
    lines = process.stdout.splitlines()
    done, = [int(s.split()[1]) for s in lines if s.startswith("DONE ")]
    assert done == 96 + 32 + sum(16 + 48 * len(b) for b in tx) + 96
    trace = [s.split()[1:] for s in lines if s.startswith("PIN ")]
    edges = [int(e) for e, _, _ in trace]
    assert edges == list(range(done - 97, done + 1))
    got = check_trace([int(v, 16) for _, v, _ in trace], [int(d, 16) for _, _, d in trace], mode, alpha, sdk)
    print(json.dumps(dict(mode=mode, circuit=kind, variant=variant, sdk=sdk, alpha=alpha, clocks=done,
                          transfers=len(tx), first=edges[0], pixels=got.hex(),
                          differences=sum(a != b for a, b in zip(got, expected("both", alpha))),
                          spi_sha256=sha256(script.encode()).hexdigest()), sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chip", type=Path)
    parser.add_argument("--variant", type=int, choices=(0, 1), default=0)
    parser.add_argument("--mode", choices=("both", "control", "sticky", "inline"), default="both")
    parser.add_argument("--alpha", type=int, choices=range(16), default=5)
    parser.add_argument("--sdk", action="store_true", help="SDK driver image at xscale 1 (variant 0)")
    build = parser.add_mutually_exclusive_group()
    build.add_argument("--gates", type=Path)
    build.add_argument("--latch", action="store_true", help="PDK latch cells and SRAM macro")
    args = parser.parse_args()
    if args.sdk and args.variant:
        parser.error("--sdk requires the default variant")
    with TemporaryDirectory() as folder:
        run(args.chip.resolve(), Path(folder), args.variant, args.mode, args.alpha, args.gates, args.latch, args.sdk)
