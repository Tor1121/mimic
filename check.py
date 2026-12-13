#!/usr/bin/env python3
"""Check the repository's claims yourself: one command, one line a claim.

    python3 check.py            everything this machine has the tools for
    python3 check.py quick      what needs Python 3 and pytest only (a minute)
    python3 check.py lockstep formal      the checks named
    python3 check.py --list     what there is, what each needs and how long it takes

Each check is a command you could type yourself; this script only runs
them in order, says which it had to leave out because a tool is missing,
and ends with a table. It exits with an error if a check fails, and also
if nothing could be run. A check that is left out is not a pass: the table
says so. docs/check-it-yourself.md has the claim behind each line and the
automatic run that shows it on every change.

The tools are installed by tools/setup_env.sh (see README, "Running the
checks"); `source ~/mimic-tools/env.sh` before running this.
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


PY = sys.executable
# name, the claim in a few words, where to run, the command, what it needs, about how long, in `quick`
CHECKS = [
    ("demos", "Six protocols run against a model of the other end of the wire", "sw",
     [PY, "examples/demos.py"], need(), "15 s", True),
    ("docs", "The counts, links, file names and program sizes the documents quote are the repository's", "sw",
     [PY, "-m", "pytest", "-q", "tests/test_docs.py", "tests/test_readme.py", "tests/test_demos.py"],
     need(mods=["pytest"]), "25 s", True),
    ("pico", "Raspberry Pi's own programs run unmodified, and assemble to the same words as with its assembler", "sw",
     [PY, "-m", "pytest", "-q", "tests/test_official_examples.py", "tests/test_official_examples_more.py",
      "tests/test_asm_vs_pioasm.py", "tests/test_third_party.py"],
     need(mods=["pytest"], env=["PIO_EXAMPLES", "PIOASM"]), "1 min", True),
    ("software", "The whole software suite: every protocol against its protocol, sigrok's decoders where installed", "sw",
     [PY, "-m", "pytest", "-q", "tests"], need(mods=["pytest"]), "23 min", False),
    ("emulator", "The model does what an emulator of the real RP2040 does, on random programs", ".",
     ["make", "oracle"], need("node", "npm"), "1 min", False),
    ("lint", "The Verilog is clean under Verilator's lint", ".",
     ["make", "lint"], need("verilator"), "5 s", False),
    ("lockstep", "The Verilog equals the model: every register, every clock, on random programs", ".",
     ["make", "lockstep"], need("iverilog", mods=["cocotb"]), "5 min", False),
    ("formal", "Ten blocks proven for every input their rules allow: FIFOs, sequencer, SPI port, watchdog, reset, store, latches, CRC, receiver, a machine's control", ".",
     ["make", "formal"], need("sby", "yosys"), "2 min", False),
    ("chip", "The whole chip through its pins and SPI port: the whole-chip tests on the Verilog", ".",
     ["sh", "-c", "make chip && python3 -m cocotb_tools.check_results test/results.xml"],
     need("iverilog", mods=["cocotb"]), "10 min", False),
    ("fpga", "The FPGA version of the chip, driven through the board's header pins by the board's own scripts", ".",
     ["sh", "-c", "make -C flow/fpga/de10_standard/sim && "
      "python3 -m cocotb_tools.check_results flow/fpga/de10_standard/sim/results.xml"],
     need("iverilog", mods=["cocotb"]), "15 min", False),
    ("gates", "The same tests on a netlist of the process's cells, and every latch enable checked", ".",
     ["sh", "-c", "make gl && make latches"], need("iverilog", "yosys", mods=["cocotb"], env=["PDK_LIB", "PDK_CELLS"]), "30 min", False),
    ("linux", "The Linux kernel of this machine pings the model of the chip over Ethernet", ".",
     ["sudo", "-n", "env", "PATH=" + os.environ.get("PATH", ""), PY, "verif/linux/tap_ping.py", "--count", "5"],
     lambda: (["Linux"] if not sys.platform.startswith("linux") else []) + have("sudo", "ip")
     + ([] if not shutil.which("sudo")          # (then "sudo" is in the list already)
        or subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode == 0 else ["sudo without a password"]),
     "20 s", False),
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
    print("%-9s %-7s %s" % ("check", "about", "what it shows  [what it needs]"))
    for name, claim, cwd, cmd, missing, long, quick in CHECKS:
        gone = missing()
        print("%-9s %-7s %s%s" % (name, long, claim, "  [not here: %s]" % ", ".join(gone) if gone else ""))
        print("%-9s %-7s   %s%s" % ("", "", shown(cwd, cmd), "  [in quick]" if quick else ""))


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
