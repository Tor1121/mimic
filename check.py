#!/usr/bin/env python3
"""Check the repository's claims yourself: one command, one line a claim.

    python3 check.py            everything this machine has the tools for
    python3 check.py quick      demos and docs, plus pico if available
    python3 check.py lockstep formal      the checks named
    python3 check.py --list     commands, missing tools and estimated times

Each check is a command you could type yourself; this script only runs
them in order, says which it had to leave out because a tool is missing,
and ends with a table. It exits with an error if a check fails, and also
if nothing could be run. A check that is left out is not a pass: the table
says so. docs/check-it-yourself.md has the claim behind each line and the
corresponding automatic job.

For hardware tools run tools/setup_env.sh and source ~/mimic-tools/env.sh.
See the page for extras such as Node 22 and npm for the emulator.
"""
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))


def have(*tools):
    return [t for t in tools if shutil.which(t) is None]


def module(name):
    return subprocess.run([sys.executable, "-c", "import " + name], capture_output=True).returncode != 0


def need_python(*mods):
    return lambda: ["the Python module " + m for m in mods if module(m)]


def need(*tools, mods=(), env=()):
    def missing():
        out = have(*tools) + ["the Python module " + m for m in mods if module(m)]
        out += ["%s (set by tools/setup_env.sh)" % e for e in env if not os.environ.get(e)]
        return out
    return missing


def need_linux():
    missing = have("sudo", "ip", "ping")
    if not sys.platform.startswith("linux"):
        missing.append("Linux")
    if not os.path.exists("/dev/net/tun"):
        missing.append("/dev/net/tun")
    if "sudo" not in missing and subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode:
        missing.append("sudo without a password")
    return missing


# These affect individual pytest cases. Keep running the rest of the suite.
def optional_missing(name):
    if name == "pico":
        return need(env=["PIO_THIRD_PARTY"])()
    if name == "software":
        missing = need("sigrok-cli", "micropython", "tclsh", env=["PIOASM", "PIO_EXAMPLES", "PIO_THIRD_PARTY"])()
        if not os.environ.get("MIMIC_DECODERS"):
            missing.append("MIMIC_DECODERS (see docs/protocols.md)")
        if not os.path.exists(os.path.join(ROOT, "verif/replay/obj_dir/Vreplay_top")):
            missing.append("make -C verif/replay")
        return missing
    return []


PY = sys.executable
# name, the claim in a few words, where to run, the command, what it needs, about how long, in `quick`
CHECKS = [
    ("demos", "Six protocols run against a model of the other end of the wire", "sw",
     [PY, "examples/demos.py"], need(), "45 s", True),
    ("docs", "Document checks include links, program sizes and protocol family counts", "sw",
     [PY, "-m", "pytest", "-q", "tests/test_docs.py", "tests/test_protocol_count.py",
      "tests/test_protocol_totals.py", "tests/test_device_counts.py", "tests/test_target_counts.py",
      "tests/test_batch_counts.py", "tests/test_reserve_counts.py", "tests/test_readme.py", "tests/test_demos.py"],
     need(mods=["pytest"]), "102 s", True),
    ("pico", "Raspberry Pi's own programs run unmodified, and assemble to the same words as with its assembler", "sw",
     [PY, "-m", "pytest", "-q", "tests/test_official_examples.py", "tests/test_official_examples_more.py",
      "tests/test_asm_vs_pioasm.py", "tests/test_third_party.py"],
     need(mods=["pytest"], env=["PIO_EXAMPLES", "PIOASM"]), "8 s", True),
    ("software", "Software tests, including protocol tests (check pytest for skips)", "sw",
     [PY, "-m", "pytest", "-q", "tests"], need(mods=["pytest"]), "102 min", False),
    ("emulator", "Model vs RP2040 emulator on 3,000 random cases by default", ".",
     ["make", "oracle"], need("make", "node", "npm"), "111 s", False),
    ("lint", "The Verilog is clean under Verilator's lint", ".",
     ["make", "lint"], need("verilator"), "2 s", False),
    ("lockstep", "The Verilog equals the model: every register, every clock, on random programs", ".",
     ["make", "lockstep"], need("iverilog", mods=["cocotb"]), "13 min", False),
    ("formal", "Ten blocks proven for every input their rules allow: FIFOs, sequencer, SPI port, watchdog, reset, store, latches, CRC, receiver, a machine's control", ".",
     ["make", "formal"], need("sby", "yosys"), "21 min", False),
    ("chip", "The whole chip through its pins and SPI port: the whole-chip tests on the Verilog", ".",
     ["sh", "-c", "make chip && python3 -m cocotb_tools.check_results test/results.xml"],
     need("iverilog", mods=["cocotb"]), "64 min", False),
    ("fpga", "The FPGA version of the chip, driven through the board's header pins by the board's own scripts", ".",
     ["sh", "-c", "make -C flow/fpga/de10_standard/sim && "
      "python3 -m cocotb_tools.check_results flow/fpga/de10_standard/sim/results.xml"],
     need("iverilog", mods=["cocotb"]), "37 min", False),
    ("gates", "The same tests on a netlist of the process's cells, and every latch enable checked", ".",
     ["sh", "-c", "make gl && make latches"], need("iverilog", "yosys", mods=["cocotb"], env=["PDK_LIB", "PDK_CELLS"]), "6 h 53 min", False),
    ("linux", "The Linux kernel of this machine pings the model of the chip over Ethernet", ".",
     ["sudo", "-n", "env", "PATH=" + os.environ.get("PATH", ""), PY, "verif/linux/tap_ping.py", "--count", "5"],
     need_linux, "20 s", False),
]
NAMES = [c[0] for c in CHECKS]


def shown(cwd, cmd):
    """The command as somebody would type it."""
    words = ["python3" if a == PY else a for a in cmd]
    if words[:3] == ["sudo", "-n", "env"]:
        words = ["sudo"] + words[4:]
    if words[:2] == ["sh", "-c"]:
        words = [words[2]]
    return ("" if cwd == "." else "cd %s && " % cwd) + " ".join(words)


def listing():
    print("Times vary by machine and by what runs. See docs/check-it-yourself.md for the measurements.")
    print("For emulator use Node 22 and npm with registry access. Linux ping needs permission to create a TAP device.")
    print("%-9s %-10s %s" % ("check", "about", "what it shows  [missing requirements]"))
    for name, claim, cwd, cmd, missing, long, quick in CHECKS:
        gone = missing()
        print("%-9s %-10s %s%s" % (name, long, claim, "  [not here: %s]" % ", ".join(gone) if gone else ""))
        extras = optional_missing(name)
        if extras:
            print("  Some tests may skip without: " + ", ".join(extras))
        print("%-9s %-10s   %s%s" % ("", "", shown(cwd, cmd), "  [in quick]" if quick else ""))


def main(argv):
    if "--list" in argv:
        listing()
        return 0
    if any(a.startswith("-") for a in argv):
        print(__doc__)
        return 2
    want = argv or NAMES
    if want == ["quick"]:
        want = [c[0] for c in CHECKS if c[6]]
    unknown = [w for w in want if w not in NAMES]
    if unknown:
        print("no check called %s; there are: quick, %s" % (", ".join(unknown), ", ".join(NAMES)))
        return 2
    results = []
    for name, claim, cwd, cmd, missing, long, quick in CHECKS:
        if name not in want:
            continue
        gone = missing()
        if gone:
            results.append((name, "LEFT OUT", 0, claim, "needs " + ", ".join(gone)))
            continue
        print("\n== %s: %s (about %s)" % (name, claim, long), flush=True)
        start = time.time()
        code = subprocess.run(cmd, cwd=os.path.join(ROOT, cwd)).returncode
        results.append((name, "pass" if code == 0 else "FAIL", time.time() - start, claim, ""))
    print("\n%-9s %-8s %7s  %s" % ("check", "result", "time", "what it shows"))
    for name, result, took, claim, why in results:
        print("%-9s %-8s %6.0fs  %s%s" % (name, result, took, claim, "  (%s)" % why if why else ""))
    ran = [r for r in results if r[1] != "LEFT OUT"]
    failed = [r for r in results if r[1] == "FAIL"]
    left = len(results) - len(ran)
    print("\n%d passed, %d failed, %d left out%s" % (len(ran) - len(failed), len(failed), left,
                                                    " (left out is not passed: see --list for what each needs)" if left else ""))
    return 1 if failed or not ran else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
