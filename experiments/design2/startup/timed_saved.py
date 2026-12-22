"""Read the saved verdict with extracted delays and check every memory response."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent


def unpack(source, path):
    with (gzip.open if source.suffix == ".gz" else open)(source, "rb") as inp, path.open("xb") as out:
        shutil.copyfileobj(inp, out)
    with path.open("rb") as inp:
        return hashlib.file_digest(inp, "sha256").hexdigest()


def connections(work):
    from check import monitor

    source = (work / "dut.v").read_text()
    stored = monitor(source, work)
    if len(stored) != 5534:
        raise ValueError("storage count")
    # The existing timing audit looks for the top named tb.user_project.
    text = (work / "connections.vh").read_text()
    header = text.replace(" chip(", " user_project(").replace(" = chip.", " = user_project.")
    header += "wire [5533:0] resets;\n"
    for index, (_, cell) in enumerate(stored):
        header += f"assign resets[{index}] = user_project.{cell} .RESET_B;\n"
    name, = re.findall(r"^\s*RM_IHP\w+\s+(\w+)\s*\(", source, re.M)
    for signal, pin, width in (
            ("ram_clk", "CLK", 1), ("men", "MEN", 1), ("ren", "REN", 1), ("wen", "WEN", 1),
            ("address", "ADDR", 10), ("ram_in", "DIN", 16), ("ram_out", "DOUT", 16)):
        bus = f"[{width-1}:0] " if width > 1 else ""
        header += f"wire {bus}{signal} = user_project.{name}.A_{pin};\n"
    (work / "timed.vh").write_text(header)


def transcript(path, samples):
    # Run the detector controls only after the last real transaction.
    end = 100000 + 99822 * 20834 + 10417
    times = [end + 100, end + 300]
    with path.open(errors="replace") as stream:
        result = [line.rstrip() for line in stream
                  if line.startswith(("READOUT", "COMPLETE", "FATAL", "AUDIT_DONE",
                                      "DETECTED", "RECOVERED"))]
    if result != [
            "AUDIT_DONE", "READOUT 65 1 35 34", "READOUT 64 1 34 34", "READOUT 65 0 35 34",
            f"COMPLETE rises=99822 commands=243 samples={samples} replies=104 state=5534",
            f"DETECTED pin {times[0]}", f"DETECTED state {times[1]}", "RECOVERED"]:
        raise ValueError(f"unexpected timed transcript {result[:12]}")
    return times


def startup(lines):
    """Check what reset had reached after half a period and before the first rise."""
    lines = [s.rstrip() for s in lines if s.startswith(("EARLY", "PROBE", "ARMED"))]
    if len(lines) < 3:
        raise ValueError("Missing startup observation")
    bits = []
    for line in lines[:-3]:
        match = re.fullmatch(r"EARLY time=10416 bit=(\d+) reset=[01xz] q=[xz]", line)
        if not match or int(match[1]) >= 5534:
            raise ValueError("Unexpected early bit " + line)
        bits.append(int(match[1]))
    initial = re.fullmatch(r"PROBE time=10416 resets=(\d+) unknown=(\d+) pins=([01xz]{8} [01xz]{8} [01xz]{8})",
                           lines[-3])
    ready = re.fullmatch(r"PROBE time=110416 resets=0 unknown=0 pins=([01]{8} [01]{8} [01]{8})", lines[-2])
    times = re.fullmatch(r"ARMED time=110416 pins=(\d+) state=(\d+) reset=(\d+)", lines[-1])
    if not initial or not ready or not times:
        raise ValueError("Invalid reset probes")
    late, unknown = map(int, initial.group(1, 2))
    pins, state, reset = map(int, times.groups())
    if (max(pins, state, reset) >= 110417 or max(late, unknown) > 5534
            or bool(late) != (reset > 10416) or bool(unknown) != (state > 10416)
            or len(bits) != min(12, unknown) or bits != sorted(set(bits))):
        raise ValueError("Inconsistent reset times or bit count")
    return dict(late=late, unknown=unknown, early_bits=bits, pins_ps=pins, state_ps=state,
                reset_ps=reset, initial_pins=initial[3], armed_pins=ready[1])


def simulate(chip, nl, sdf, corner, work):
    sys.path[:0] = [str(chip / "sw"), str(chip / "sw/tests")]
    sys.path.insert(0, str(HERE.parent / "delays"))
    from last_pins import stimulus
    import annotation
    import memory

    prep = chip / "flow" / "sdf"
    ref = Path(os.environ["PDK_ROOT"]) / "ihp-sg13cmos5l/libs.ref"
    cells, ram = [ref / ("sg13cmos5l_" + kind) / "verilog" for kind in ("stdcell", "sram")]

    def run(*cmd):
        subprocess.run(cmd, cwd=work, check=True)

    record = dict(nl_sha256=unpack(nl, work / "chip.v"), sdf_sha256=unpack(sdf, work / "corner.sdf"))
    run(sys.executable, "-B", prep / "prepare.py", "chip.v", "corner.sdf", corner)
    connections(work)
    stimulus(work, 48)
    commands = (work / "requests.vh").read_bytes()
    widths = list(map(int, re.findall(rb"^spi\((\d+),", commands, re.M)))
    if len(widths) != 243 or set(widths) != {24, 40}:
        raise ValueError("transfer count")
    record["commands_sha256"] = hashlib.sha256(commands).hexdigest()
    run("iverilog-vpi", prep / "audit.c")
    delay = "-Tmin" if corner == "fast" else "-Tmax"
    run("iverilog", "-g2012", "-gspecify", "-ginterconnect", delay, "-o", "image",
        "-s", "tb", "-s", "annotate", cells / "sg13cmos5l_udp.v", cells / "sg13cmos5l_stdcell.v",
        ram / "RM_IHPSG13_1P_core_behavioral_bm_bist.v", ram / "RM_IHPSG13_1P_1024x16_c2_bm_bist.v",
        "dut.v", HERE / "timed_saved.sv")

    log = work / "run.log"
    # Keep the two streams separate while the simulator runs. A diagnostic
    # can otherwise land in the middle of a long block of timing messages.
    errors = work / "stderr.log"
    with log.open("wb") as out, errors.open("wb") as err:
        p = subprocess.run(["vvp", "-M.", "-maudit", "image", "-sdf-verbose"],
                           cwd=work, stdout=out, stderr=err)
    with log.open("ab") as out, errors.open("rb") as err:
        out.write(b"\n")
        shutil.copyfileobj(err, out)
    warnings = 0
    with log.open(errors="replace") as stream:
        for line in stream:
            if line.startswith(("PROBE", "EARLY", "ARMED", "FIRST", "FATAL", "ERROR",
                                "READOUT", "COMPLETE", "DETECTED", "RECOVERED")):
                print(line.strip(), flush=True)
            if ("SDF WARNING:" in line and "TIMINGCHECK not supported." not in line
                    and "COND not supported." not in line):
                if warnings < 5:
                    print("Unexpected warning", line.strip(), flush=True)
                warnings += 1
    if warnings:
        raise ValueError(f"{warnings} unrecognized timing warnings")
    times = transcript(log, sum(widths))
    with log.open(errors="replace") as stream:
        record["reset"] = startup(stream)
    p.check_returncode()
    record.update(samples=sum(widths), rises=99822, replies=104, state=5534,
                  control_ps=times, timing=annotation.inspect(work, corner),
                  macro=memory.inspect(work, work / "chip.v"))
    print(json.dumps(record, sort_keys=True), flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions for the annotation check")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chip", type=Path)
    parser.add_argument("netlist", type=Path)
    parser.add_argument("sdf", type=Path)
    parser.add_argument("corner", choices=("fast", "slow"))
    parser.add_argument("--keep", type=Path)
    args = parser.parse_args()
    inputs = (args.chip.resolve(), args.netlist, args.sdf, args.corner)
    if args.keep:
        args.keep.mkdir()
        simulate(*inputs, args.keep.resolve())
    else:
        with TemporaryDirectory() as tmp:
            simulate(*inputs, Path(tmp))
