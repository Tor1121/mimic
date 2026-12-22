"""Replay the original board's first 349 transactions without its host interpreter."""
import argparse
import gzip
from hashlib import sha256
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
TABLE = HERE / "board-prefix.tsv"
MODES = ("open", "low", "high", "driven")


def readback(bits):
    """Return the data seen with X read as zero and the mask of unknown data."""
    if len(bits) != 40 or set(bits) - set("01x"):
        raise ValueError("Expected status and four bytes")
    data = bits[8:]
    mask = "".join("1" if c == "x" else "0" for c in data)

    def unpack(s):
        return int.from_bytes(int(s, 2).to_bytes(4, "big"), "little")

    return unpack(data.replace("x", "0")), unpack(mask)


def commands(mode):
    if mode not in MODES:
        raise ValueError(mode)
    rows = []
    # The reset ends at 2 us. Ten startup edges and one period check follow.
    start = 213 * 10417
    for row in TABLE.read_text().splitlines():
        number, end, cmd, data = row.split("\t")
        i, width = int(number), 4 * len(cmd)
        stamp = start + (width + 1) * 1000000
        if (i != len(rows) + 1 or width not in (24, 40) or len(data) != len(cmd)
                or (stamp + 500) // 1000 * 1000 != int(end)):
            raise ValueError("Bad recorded SPI request " + row)
        bits = format(int(data, 16), f"0{width}b")
        if i == 94:
            # The first data byte is the eight pads. Only pad 6 has a
            # peer on the board. The upper five dedicated inputs float too.
            if cmd != "0d00000000" or data != "f000060000":
                raise ValueError("Expected the pin read")
            if mode in ("open", "high"):
                pad0 = "1" if mode == "high" else "x"
                bits = bits[:8] + "x0xxxxx" + pad0 + "xxxxx" + bits[21:]
            if mode == "driven":
                bits = bits[:15] + "1" + bits[16:]
        if i in (348, 349) and mode == "open":
            # Status bit 0 is RX0 nonempty. The run flag and the ten
            # address bits are unknown in the final STREAM_RX reply.
            bits = bits[:7] + "x" + bits[8:]
            if i == 349:
                if cmd != "1f00000000" or data != "e00000f982":
                    raise ValueError("Expected the stream read")
                bits = bits[:8] + "x" * 8 + bits[16:22] + "xx" + bits[24:32] + "x" + bits[33:]
        rows.append((i, stamp, cmd, bits))
        start = stamp + 1000000
    if len(rows) != 349:
        raise ValueError("Incomplete SPI trace")
    return rows


def transcript(trace):
    """The first unknown is a data bit after the eight-bit PINS command."""
    def rises(t):
        return (t + 10417) // 20834

    first = True
    lines = []
    for i, stamp, cmd, bits in trace:
        if first and "x" in bits:
            first = False
            offset = bits.index("x")
            sample = stamp - (len(bits) - offset) * 1000000
            # The filtered slave shifts on the third rise after SCK falls.
            edge = rises(sample - 500000) + 3
            lines += [f"WIRE {i} {edge} {(2*edge-1)*10417}",
                      f"SAMPLE {i} {offset+1} {rises(sample)} {sample}"]
        lines.append(f"SPI {i} {stamp} {cmd} {bits}")
    end = trace[-1][1] + 1000000
    return lines + [f"FINISH {rises(end)} {end}"]


def verify(lines, trace):
    expected = transcript(trace)
    results = [s.rstrip() for s in lines if s.startswith(("SPI ", "WIRE ", "SAMPLE ", "FINISH ", "FATAL", "ERROR"))]
    if len(expected) != len(results):
        raise ValueError("Incomplete or failed board prefix")
    for want, got in zip(expected, results):
        if want != got:
            raise ValueError(f"Expected {want}, saw {got}")


def expected_log(nl):
    lines = ["Netlist " + nl]
    for mode in MODES:
        trace = commands(mode)
        samples = sum(len(t[-1]) for t in trace)
        lines += ["Mode " + mode] + transcript(trace)
        lines.append(f"Matched {len(trace)} commands and {samples} samples {mode}")
    return lines


def audit(lines, nl):
    """Hash only the observations. Local paths and compiler output can vary."""
    keys = ("Netlist ", "Mode ", "SPI ", "WIRE ", "SAMPLE ", "FINISH ", "Matched ", "FATAL", "ERROR")
    kept = [s.rstrip() for s in lines if s.startswith(keys)]
    if kept != expected_log(nl):
        raise ValueError("Missing or changed observation")
    return sha256(("\n".join(kept) + "\n").encode()).hexdigest()


def simulate(netlist, modes, work):
    from check import monitor

    pdk = Path(os.environ["PDK_ROOT"]) / "ihp-sg13cmos5l/libs.ref"
    std = pdk / "sg13cmos5l_stdcell/verilog"
    ram = pdk / "sg13cmos5l_sram/verilog"
    data = netlist.read_bytes()
    if netlist.suffix == ".gz":
        data = gzip.decompress(data)
    print("Netlist", sha256(data).hexdigest(), flush=True)
    (work / "chip.v").write_bytes(data)
    if len(monitor(data.decode(), work)) != 5534:
        raise ValueError("Unexpected chip")
    with (work / "commands.vh").open("w") as out:
        for i, _, cmd, _ in commands("low"):
            print(f"spi({i}, {4*len(cmd)}, 40'h{cmd});", file=out)
    subprocess.run(["iverilog", "-g2012", "-DFUNCTIONAL", "-DSIM", "-s", "prefix",
                    "-o", "prefix", std / "sg13cmos5l_udp.v", std / "sg13cmos5l_stdcell.v",
                    ram / "RM_IHPSG13_1P_core_behavioral_bm_bist.v",
                    ram / "RM_IHPSG13_1P_1024x16_c2_bm_bist.v", "chip.v", HERE / "board_prefix.sv"],
                   cwd=work, check=True)
    for mode in modes:
        print("Mode", mode, flush=True)
        run = subprocess.run(["vvp", "prefix", f"+mode={MODES.index(mode)}"],
                             cwd=work, capture_output=True, text=True)
        print(run.stdout, flush=True)
        if run.stderr:
            print(run.stderr, flush=True)
        run.check_returncode()
        verify(run.stdout.splitlines(), commands(mode))
        print("Matched 349 commands and 12824 samples", mode, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("netlist", type=Path)
    parser.add_argument("--audit", type=Path, help="check a full saved run against this netlist")
    parser.add_argument("--mode", choices=MODES, action="append")
    options = parser.parse_args()
    if options.audit:
        if options.mode:
            parser.error("a saved run must have all four modes")
        source = options.netlist.read_bytes()
        if options.netlist.suffix == ".gz":
            source = gzip.decompress(source)
        print(audit(options.audit.read_text().splitlines(), sha256(source).hexdigest()))
    else:
        with TemporaryDirectory() as folder:
            simulate(options.netlist, options.mode or MODES, Path(folder))
