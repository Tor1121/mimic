# SPDX-License-Identifier: Apache-2.0
"""Exercise the readers on temporary fixtures without running the full circuit."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from run import inherited
from validate import (COUNT, RAM, LATCHES, coverage, inspect, require,
                      warning_plan, workload)


def reject(label, function, *args):
    try:
        function(*args)
    except (ValueError, AssertionError):
        print("Rejected", label)
    else:
        raise ValueError("Accepted damage to " + label)


def fake_net(count):
    lines = ["module fake (clk);"]
    for i in range(count):
        family = "dlhrq" if i < LATCHES else "dfrbpq"
        lines.append(f" sg13cmos5l_{family}_1 u{i} (.Q(q{i}), .RESET_B(rst));")
    lines += [" sg13cmos5l_lgcp_1 gate (.CLK(clk));",
              " sg13cmos5l_tielo low (.L_LO(zero));",
              f" {RAM} mem (.A_BIST_CLK(zero), .A_BIST_EN(zero));", "endmodule"]
    return "\n".join(lines) + "\n"


def fake_delays(work, count):
    # Only the grammar consumed by the SDF and simulator-output readers.
    # Never passed to a simulator or to the receipt writer.
    paths, sdf, log = [], [], []
    for name in [f"u{i}" for i in range(count)] + ["gate"]:
        paths.append(f"{name} CLK Q 100 200")
        sdf.extend([f"  (INSTANCE {name})", "    (IOPATH CLK Q (0.1) (0.2))", "  (TIMINGCHECK"])
        log.append(f"SDF WARNING: trial.sdf:{len(sdf)}: TIMINGCHECK not supported.")
    sdf.extend(["    (COND A", "     (IOPATH CLK Q (0.1) (0.2)))"])
    log.append(f"SDF WARNING: trial.sdf:{len(sdf)-1}: COND not supported.")
    sdf += ["  (INSTANCE mem)", "    (IOPATH A_CLK A_DOUT (0.2) (0.3))"]
    paths += ["mem A_CLK A_DOUT 200 300", "mem A_BIST_CLK A_DOUT 1000 1000"]
    for bit in range(16):
        sdf.append(f"    (INTERCONNECT mem.A_DOUT[{bit}] u{bit}.D (0.01) (0.02))")
        tag = f"SDF INFO: trial.sdf:{len(sdf)}: "
        log += [tag + f"INTERCONNECT with port1 = mem.A_DOUT index = {bit}, port2 = u{bit}.D index = 0",
                tag + "Created a vpiInterModPath", tag + "Putting delay: 0.010000 for index 0",
                tag + "Putting delay: 0.020000 for index 1"]
    pins = "00000000 00000000 00000000"
    log += ["AUDIT_DONE", "EARLY time=10416 bit=23 reset=x q=x",
            f"PROBE time=10416 resets=1 unknown=1 pins={pins}",
            f"PROBE time=110416 resets=0 unknown=0 pins={pins}",
            "ARMED time=110416 pins=9000 state=11000 reset=11000",
            "READOUT 65 1 35 34", "READOUT 64 1 34 34", "READOUT 65 0 35 34",
            f"COMPLETE rises=99822 commands=243 samples=8920 replies=104 state={count}",
            "DETECTED pin 2079802065", "DETECTED state 2079802265", "RECOVERED"]
    for filename, data in [("trial.sdf", sdf), ("paths.txt", paths), ("run.log", log), ("vvp.exit", ["0"])]:
        (work / filename).write_text("\n".join(data) + "\n")


def test(work, chip, variant):
    count = COUNT[variant]
    archived = inherited(work, chip, count)
    req = work / "requests.vh"
    commands = req.read_text()
    req.write_text(commands.replace("32'hffffffff", "32'hfffffffe", 1))
    reject("one SPI comparison mask", workload, req)
    net = fake_net(count)
    (work / "dut.v").write_text(net)
    (work / "chip.v").write_text(net)
    archived.connections(work)
    header = (work / "timed.vh").read_text()
    monitored = coverage(net, header, count)
    for pin in ("Q", "RESET_B", "A_REN"):
        reject("monitor " + pin, coverage, net, header.replace("." + pin + ";", ".bad;", 1), count)
    for label, old, new in [("duplicate", "u1 (", "u0 ("), ("latch", "dlhrq", "dfrbpq"),
                            ("other cell", "tielo", "dlhq"), ("missing Q", ".Q(", ".Y(")]:
        reject(label, coverage, net.replace(old, new, 1), header, count)
    fake_delays(work, count)
    expected = warning_plan(work / "trial.sdf", monitored)
    result = inspect(work, count, "fast", expected, archived)
    require(result["macro"]["warnings"] == count+2, "Wrong fixture totals")
    reject("unmonitored timing check", warning_plan, work / "trial.sdf", monitored - {"gate"})
    log = work / "run.log"
    good = log.read_text()
    for label, old, new in [
        ("duplicate warning", "trial.sdf:3:", "trial.sdf:6:"),
        ("missing warning", "SDF WARNING: trial.sdf:3:", "absent"),
        ("unexpected diagnostic", "AUDIT_DONE", "WARNING: no delay\nAUDIT_DONE"),
        ("late control", "2079802265", "2079802266"),
        ("missed response", "replies=104", "replies=103"),
        ("wrong CRC", "65 0 35", "65 1 35"),
        ("missing control", "RECOVERED", ""),
        ("wrong state width", f"state={count}", "state=5534"),
        ("unknown after reset", "unknown=0", "unknown=1"),
        ("missing memory bit", "index = 15,", "index = 14,"),
        ("wire delay", "0.020000", "0.022000"),
    ]:
        require(old in good, label)
        log.write_text(good.replace(old, new, 1))
        reject(label, inspect, work, count, "fast", expected, archived)
    log.write_text(good)
    paths = work / "paths.txt"
    paths.write_text(paths.read_text().replace("100 200", "110 200", 1))
    reject("cell delay", inspect, work, count, "fast", expected, archived)
    print(variant, "fixture and damage checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chip", type=Path)
    parser.add_argument("variant", choices=COUNT)
    args = parser.parse_args()
    if not __debug__:
        parser.error("assertions are required")
    with TemporaryDirectory() as folder:
        test(Path(folder), args.chip.resolve(), args.variant)
