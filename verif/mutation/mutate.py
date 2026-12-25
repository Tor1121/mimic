#!/usr/bin/env python3
"""Plant small faults in the chip's Verilog, one at a time, and see whether
the checks notice.

A *mutant* is the design with one token changed: `&` for `|`, `==` for
`!=`, a constant with its lowest bit flipped, a `~` removed, the condition
of an `if` forced true or false, the right-hand side of an `assign`
inverted. Each mutant is built and run against the checks, in this order,
stopping at the first that fails:

  compile    Icarus, plus Yosys with Slang for loop edits if MUTATE_YOSYS
             names that executable (also run on the unmodified design)
  pins       short SPI regressions on the planted chip (--chip or a shell edit)
  lockstep   the Verilog against the Python model on every clock, random
             programs and host traffic (verif/lockstep): the run every change
             to the design has to pass, 20 seeds of 5,000 clocks
  latch      the same run with the host-written state in the process's latch
             cell, as on the chip (needs PDK_CELLS, the cell library's Verilog
             models; skipped without it). The plain run stores that state in
             flip-flops, which hides faults in what opens the latches
  formal     for the blocks that have a proof (the SPI port, the FIFO pair,
             the write sequencer, the store's engine, the stall watchdog and
             scratch gates of the state machine, the reset synchroniser at
             the top level): the proof (verif/formal; needs
             SymbiYosys on the path or named by MUTATE_SBY, skipped without it)
  macro      for the store: its tests through the pins with the process's
             own model of the memory macro in the array's place (needs
             PDK_SRAM, the directory of the model's two Verilog files;
             skipped without it). The plain runs build the array, so this is
             the only check that sees how the macro is wired up
  chip       the whole-chip tests through the pins and the SPI port (test/)

A mutant no check notices is a *survivor*. A survivor is either a hole in
the checks or a change that makes no difference to what the chip does (an
*equivalent* mutant); the report lists them so that each can be looked at.

    python3 verif/mutation/mutate.py list
    python3 verif/mutation/mutate.py run --n 400 --seed 1 [--shard 0/8] [--jobs 2] [--chip] --out out.json
    python3 verif/mutation/mutate.py one mimic_sm.v:484:65 --chip (run one, by its place)
    python3 verif/mutation/mutate.py report out*.json

Each run replaces its JSON file at the start and after every verdict.
Use report on the snapshots at any time. --timeout overrides the limits
per check in seconds. A timeout leaves the fault undecided.

Not mutated: comments, proof branches (FORMAL and FORMAL_GATES),
`ifdef MIMIC_IHP_CELLS` (the latch cell's instance, which the
plain lockstep run does not build), and in mimic_cfg.v the stand-in for
that cell, which nothing is built from; the `_unused` sinks of the lint
tool; declarations' ranges and part selects
(`[7:0]`, `[a +: b]`); the event lists of `always` blocks; and
non-blocking `<=`, which would also be a comparison."""
import argparse
import concurrent.futures
import json
import os
import pathlib
import random
import re
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
# The lockstep bench builds the core; the SPI port and the top level are reached by the chip tests only.
CORE = ["mimic_core.v", "mimic_sm.v", "mimic_fifo.v", "mimic_cfg.v", "mimic_seq.v", "mimic_crc.v", "mimic_mrx.v", "mimic_store.v"]
SHELL = ["mimic_spi.v", "tt_um_tor1121_mimic.v"]
# The whole-chip tests that take least time (a fifth of the whole set's).
QUICK = ["identity_and_reset_values", "reset_held_releases_the_pads", "uart_transmit", "reads_have_no_side_effect_until_clocked",
         "uart_loopback_two_machines", "jtag_through_the_pins", "dmx512_frame", "narrow_fifo_words", "fifo_link_relay"]
NONE = ("mimic_core.v", 0, 0, "", "none (the design as it is: must survive)")
# Blocks with a proof (verif/formal): the proof is run on their mutants too.
# Keep the two gate tasks separate: each reads a different block.
PROOFS = {
    "mimic_spi.v": [("spi.sby", "prove")],
    "mimic_fifo.v": [("fifo.sby", "prove", "cover"), ("fifo.sby", "gates")],
    "mimic_seq.v": [("seq.sby",)],
    "mimic_sm.v": [("wdt.sby", "prove"), ("fifo.sby", "scratch")],
    "mimic_store.v": [("store.sby",)],
    "tt_um_tor1121_mimic.v": [("reset.sby", "prove")],
}
YOSYS = os.environ.get("MUTATE_YOSYS")
SBY = os.environ.get("MUTATE_SBY") or shutil.which("sby")

SWAP = {"&&": "||", "||": "&&", "&": "|", "|": "&", "^": "&", "==": "!=", "!=": "==",
        "+": "-", "-": "+", "<<": ">>", ">>": "<<", "<": ">=", ">": "<=", ">=": "<"}
TOKEN = re.compile(r"""
      (?P<comment>//[^\n]*|/\*.*?\*/)
    | (?P<string>"[^"\n]*")
    | (?P<directive>`\w+[^\n]*)
    | (?P<number>\d+'[sS]?[bBdDhH][0-9a-fA-F_xXzZ]+)
    | (?P<word>[A-Za-z_$][\w$]*)
    | (?P<op>&&|\|\||==|!=|<<|>>|<=|>=|\+:|-:|~\^|\^~|[-+&|^<>~!?:=()\[\]{};,.@\#*/%])
    | (?P<other>\S)
""", re.X | re.S)


def tokens(text):
    return [(m.lastgroup, m.group(), m.start()) for m in TOKEN.finditer(text)]


def flip(number):
    """A sized literal with its lowest bit changed."""
    width, rest = number.split("'")
    signed = rest[0] in "sS"
    base, digits = rest[1 if signed else 0].lower(), rest[2 if signed else 1:].replace("_", "")
    if re.search("[xXzZ]", digits):
        return None
    value = int(digits, {"b": 2, "d": 10, "h": 16}[base]) ^ 1
    if value >= 1 << int(width):
        return None
    return "%s'%s%s" % (width, "s" if signed else "", {"b": "b%s" % format(value, "b"), "d": "d%d" % value, "h": "h%x" % value}[base])


def candidates(name):
    """Every mutant of one file: (offset, length, new text, description)."""
    text = (SRC / name).read_text()
    toks = tokens(text)
    out = []
    # Treat proof macros as undefined. Keep both arms of unrelated
    # conditionals (e.g. the SRAM model), and only the plain cell fallback
    # outside mimic_cfg. A nested branch cannot re-enable a skipped parent.
    excluded = {"FORMAL", "FORMAL_GATES", "MIMIC_IHP_CELLS"}
    branches = []
    skip = False
    square = 0                       # inside [ ]
    event = 0                        # inside @( )
    for k, (kind, tok, at) in enumerate(toks):
        if kind == "directive":
            word, *args = tok.split()
            macro = args[0] if args else None
            if word in ("`ifdef", "`ifndef"):
                cell = macro == "MIMIC_IHP_CELLS" and name == "mimic_cfg.v"
                branches.append((skip, cell or (word == "`ifndef" and macro in excluded)))
                skip = skip or cell or (word == "`ifdef" and macro in excluded)
            elif word in ("`else", "`elsif"):
                parent, taken = branches[-1]
                skip = parent or taken or (word == "`elsif" and macro in excluded)
            elif word == "`endif":
                skip, _ = branches.pop()
            continue
        if skip or kind in ("comment", "string", "other"):
            continue
        if "_unused" in text[text.rfind("\n", 0, at) + 1:text.find("\n", at)]:
            continue                             # a sink for unused inputs, there for the lint tool
        if tok == "[":
            square += 1
        elif tok == "]":
            square -= 1
        if tok == "@" and k + 1 < len(toks) and toks[k + 1][1] == "(":
            event = 1
            continue
        if event:
            if tok == "(":
                event += 1 if toks[k - 1][1] != "@" else 0
            elif tok == ")":
                event -= 1
            continue
        if square:
            continue
        line = text.count("\n", 0, at) + 1
        col = at - (text.rfind("\n", 0, at) + 1) + 1

        def add(length, new, what):
            out.append((at, length, new, "%s:%d:%d %s" % (name, line, col, what)))
        if kind == "op":
            if tok in SWAP:
                add(len(tok), SWAP[tok], "%s -> %s" % (tok, SWAP[tok]))
            elif tok in ("~", "!"):
                add(len(tok), "", "%s removed" % tok)
        elif kind == "number":
            new = flip(tok)
            if new:
                add(len(tok), new, "%s -> %s" % (tok, new))
        elif kind == "word" and tok == "if" and k + 1 < len(toks) and toks[k + 1][1] == "(":
            start = toks[k + 1][2]
            level, j = 0, k + 1
            while True:
                level += {"(": 1, ")": -1}.get(toks[j][1], 0)
                if level == 0:
                    break
                j += 1
            cond = text[start + 1:toks[j][2]]
            if cond.strip() not in ("!rst_n", "~rst_n"):
                for v in ("1'b0", "1'b1"):
                    out.append((start + 1, len(cond), v, "%s:%d:%d if (%s) -> if (%s)" % (name, line, col, " ".join(cond.split())[:40], v)))
        elif kind == "word" and tok == "assign":
            eq = next(j for j in range(k, len(toks)) if toks[j][1] == "=")
            semi = next(j for j in range(eq, len(toks)) if toks[j][1] == ";")
            a, b = toks[eq][2] + 1, toks[semi][2]
            out.append((a, b - a, " ~(%s)" % text[a:b].strip(), "%s:%d:%d assign %s = ~(...)" % (name, line, col, toks[k + 1][1])))
    return out


def all_candidates(files):
    return [(name,) + c for name in files for c in candidates(name)]


def sample(n, seed, files):
    """n mutants, spread over the files in proportion to how many each has."""
    cands = all_candidates(files)
    rng = random.Random(seed)
    rng.shuffle(cands)
    return sorted(cands[:n], key=lambda c: (c[0], c[1]))


def planted(mutant, where):
    """A copy of src/ with the mutant in it."""
    name, at, length, new, _ = mutant
    dst = pathlib.Path(where) / "src"
    shutil.copytree(SRC, dst)
    text = (dst / name).read_text()
    (dst / name).write_text(text[:at] + new + text[at + length:])
    return dst


def _limit():
    # A mutant can make a loop endless (`w = w + 1` to `w = w - 1` in a
    # generate loop): the compiler then takes all the memory there is, and
    # the machine with it. Six gigabytes is several times what any check
    # here needs.
    resource.setrlimit(resource.RLIMIT_AS, (6 << 30, 6 << 30))


class TimedOut(Exception):
    """A deadline expired without a verdict from the check."""


def run(cmd, cwd, env, timeout):
    # Kill the simulator/solver too, not only its make/sby parent.
    with subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, start_new_session=True, preexec_fn=_limit) as proc:
        try:
            out, _ = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            raise TimedOut
        return proc.returncode, out


class Harness(Exception):
    """The check itself did not run: neither caught nor survived."""


def failed(results, at_least=1):
    """Did any cocotb test fail? A run with no results, or with fewer tests
    than expected, says nothing about the mutant and must not count as a
    catch."""
    if not os.path.exists(results):
        raise Harness("no results file")
    cases = list(ET.parse(results).getroot().iter("testcase"))
    if len(cases) < at_least:
        raise Harness("%d tests ran, %d expected" % (len(cases), at_least))
    return any(case.find("failure") is not None or case.find("error") is not None for case in cases)


def chip_tests(file="test.py"):
    """The names of the whole-chip tests, in the order of the file."""
    text = (ROOT / "test" / file).read_text()
    return re.findall(r"@cocotb\.test\([^)]*\)\s*\nasync def (\w+)", text)


SRAM = os.environ.get("PDK_SRAM")
SRAM_FILES = ["RM_IHPSG13_1P_core_behavioral_bm_bist.v", "RM_IHPSG13_1P_1024x32_c2_bm_bist.v"]


def macro_stage(src, tmp, run_check, tests=None):
    """The store's pin tests with the macro's model: True if one fails,
    or False. `tests`: only these (default: all of the file)."""
    names = chip_tests("test_store_chip.py")
    tests = tests or names
    res = os.path.join(tmp, "macro.xml")
    env = dict(os.environ, COCOTB_TEST_FILTER="\\|".join(tests))
    args = "-DMIMIC_SRAM_MACRO " + " ".join(os.path.join(SRAM, f) for f in SRAM_FILES)
    # SIM_ARGS=-n: the model stops the simulation itself if it is wired up in a
    # way it forbids ($stop); without -n the simulator would then wait for
    # somebody to type a command.
    cmd = ["make", "-C", str(ROOT / "test"), "SRC_DIR=%s" % src, "SIM_BUILD=%s/macro" % tmp,
           "COCOTB_TEST_MODULES=test_store_chip", "MACRO_ARGS=%s" % args, "SIM_ARGS=-n",
           "COCOTB_RESULTS_FILE=%s" % res]
    _, out = run_check("macro", cmd, tmp, env, timeout=2700)
    if re.search(r"u_sram\S* ERROR: ", out):     # refused by the model's own check of its pins
        return True
    said = re.search(r"TESTS=(\d+) PASS=(\d+) FAIL=(\d+)", out)
    if said and int(said.group(1)) == len(tests) and int(said.group(3)) > 0:
        return True                             # (a simulator that falls over after a failed test leaves no results file)
    return failed(res, len(tests))


def pins(src, tmp, run_check):
    """Run just the benches. Their host.py drivers plant their own faults."""
    binary = os.path.join(tmp, "host")
    for bench, passed in (("unnoticed/host.sv", "PASS startup SCK"),
                          ("window/host.sv", "PASS host"),
                          ("unnoticed/more.sv", "PASS widths")):
        stage = "pins " + bench
        source = ROOT / "verif/mutation" / bench
        cmd = ["iverilog", "-g2012", "-I", str(src), "-s", "host", "-o", binary,
               str(source), *(str(src / f) for f in CORE + SHELL)]
        code, out = run_check(stage + " compile", cmd, tmp)
        if code:
            raise Harness(out[-500:])
        code, out = run_check(stage, ["vvp", binary], tmp)
        if code and f"FATAL: {source}:" in out:
            return True
        if code or passed not in out:
            raise Harness("missing pass: " + out[-500:])
    return False


def check(mutant, chip, seeds, cycles, limit=None):
    record = {"where": mutant[4], "seconds": {}}

    def run_check(stage, cmd, cwd, env=None, timeout=1500):
        start = time.monotonic()
        try:
            return run(cmd, cwd, env, timeout=limit or timeout)
        except TimedOut:
            record.update(stage=stage, limit=limit or timeout)
            raise
        finally:
            record["seconds"][stage] = round(time.monotonic() - start, 3)

    try:
        record["result"] = check_(mutant, chip, seeds, cycles, run_check)
        if record["result"] != "survived":
            record["stage"] = next(reversed(record["seconds"]))
    except TimedOut:
        record["result"] = "timeout"
    except (Harness, OSError, ET.ParseError) as e:
        stage = next(reversed(record["seconds"]), "setup")
        record["result"] = "error: %s: %s" % (stage, e)
    return record


def loop_edit(mutant):
    """Is the edit in a for-loop header? All such headers here are simple."""
    name, at, *_ = mutant
    text = (SRC / name).read_text()
    return any(m.start() <= at < m.end() for m in re.finditer(r"\bfor\s*\([^)]*\)", text))


def check_(mutant, chip, seeds, cycles, run_check):
    """Stop at the first failed check. A deadline is never a failure."""
    name = mutant[0]
    with tempfile.TemporaryDirectory(prefix="mut_") as tmp:
        src = planted(mutant, tmp)
        # Icarus accepts a decreasing integer in a loop testing i < N.
        # Slang rejects these at elaboration, before simulation can hang.
        if YOSYS and (mutant is NONE or loop_edit(mutant)):
            script = "read_slang --top tt_um_tor1121_mimic -I. " + " ".join(CORE + SHELL)
            code, out = run_check("Yosys elaboration", [YOSYS, "-q", "-m", "slang", "-p", script], src, timeout=300)
            if code:
                if "unroll limit" in out:
                    return "invalid"
                raise Harness(out[-500:])
        cmd = ["iverilog", "-g2005", "-I", str(src), "-o", os.devnull, "-s", "tt_um_tor1121_mimic"]
        code, _ = run_check("compile", cmd + [str(src / f) for f in CORE + SHELL], tmp, timeout=300)
        if code:
            return "invalid"
        if (chip or name in SHELL) and pins(src, tmp, run_check):
            return "pins"
        env = dict(os.environ, SEEDS=str(seeds), CYCLES=str(cycles))
        if name in CORE:
            stages = [("lockstep", [])]
            if os.environ.get("PDK_CELLS"):
                stages.append(("latch", ["STORAGE=latch"]))
            for stage, extra in stages:
                res = os.path.join(tmp, stage + ".xml")
                cmd = ["make", "-C", str(ROOT / "verif/lockstep"), "SRC=%s" % src,
                       "SIM_BUILD=%s/%s" % (tmp, stage), "COCOTB_RESULTS_FILE=%s" % res]
                run_check(stage, cmd + extra, tmp, env)
                if failed(res, 3):
                    return stage
        proofs = ([p for block in PROOFS.values() for p in block] if mutant is NONE
                  else PROOFS.get(name, []))
        if proofs and SBY:
            work = pathlib.Path(tmp) / "verif" / "formal"
            work.mkdir(parents=True)
            for f in (ROOT / "verif" / "formal").iterdir():
                if f.suffix in (".sby", ".vh", ".v"):
                    shutil.copy(f, work)
            # SymbiYosys with its own tools in front, for this command only:
            # the simulations above and below keep the simulator they had.
            env = dict(os.environ, PATH=os.path.dirname(SBY) + os.pathsep + os.environ["PATH"])
            for proof in proofs:
                stage = "formal " + " ".join(proof)
                code, out = run_check(stage, [SBY, "-f", *proof], work, env, timeout=1800)
                if code != 0:
                    if "DONE (FAIL" in out or "DONE (UNKNOWN" in out:
                        return "formal"         # a property fails, or can no longer be proven
                    if mutant is NONE:
                        raise Harness("the proof did not run")
                    return "invalid"            # the proof's tools cannot build it (an endless loop that the
                                                # simulator's compiler let through)
        if name == "mimic_store.v" and SRAM:
            if macro_stage(src, tmp, run_check):
                return "macro"
        if chip or name in SHELL:
            every = chip_tests() + chip_tests("test_store_chip.py")
            assert set(QUICK) <= set(every), "the list of quick tests names one that is gone"
            for group, tests in enumerate((QUICK, [t for t in every if t not in QUICK])):
                res = os.path.join(tmp, "chip%d.xml" % group)
                # A regular expression. cocotb's makefile puts it on a shell
                # command line as it is: so no "$" (make would eat it) and
                # the "|" escaped for the shell.
                env = dict(os.environ, COCOTB_TEST_FILTER="\\|".join(tests))
                stage = "chip remaining" if group else "chip quick"
                cmd = ["make", "-C", str(ROOT / "test"), "SRC_DIR=%s" % src,
                       "SIM_BUILD=%s/chip%d" % (tmp, group), "COCOTB_RESULTS_FILE=%s" % res]
                run_check(stage, cmd, tmp, env, timeout=2700 if group else 900)
                if failed(res, len(tests)):
                    return "chip"
        return "survived"


def cmd_list(args):
    total = 0
    for name in CORE + SHELL:
        n = len(candidates(name))
        total += n
        print("%-26s %5d" % (name, n))
    print("%-26s %5d" % ("all", total))


def describe(record):
    result = record["result"]
    if result == "timeout":
        return "timeout (%s, limit %ss)" % (record.get("stage", "unknown"), record.get("limit", "?"))
    if result == "invalid" and "stage" in record:
        return "invalid (%s)" % record["stage"]
    return record.get("stage", result)


def checkpoint(path, data):
    """A reader sees either the last complete snapshot or the new one."""
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        json.dump(data, f, indent=1)
        f.write("\n")
    os.replace(f.name, path)


def cmd_run(args):
    if args.places:
        # A location can have two edits. Allow an exact log entry to
        # select just one of them, too.
        want = {p.strip() for p in args.places.split(";") if p.strip()}
        todo = [m for m in all_candidates(CORE + SHELL) if m[4] in want or m[4].split()[0] in want]
    else:
        todo = sample(args.n, args.seed, CORE + (SHELL if args.shell else []))
    total = len(todo)
    if args.shard:
        i, k = map(int, args.shard.split("/"))
        todo = todo[i::k]
    data = {"seed": args.seed, "n": args.n, "shard": args.shard, "chip": args.chip,
            "total": total, "planned": len(todo), "results": []}
    path = pathlib.Path(args.out)
    checkpoint(path, data)
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        futures = [pool.submit(check, m, args.chip, args.seeds, args.cycles, args.timeout) for m in todo]
        for done, f in enumerate(concurrent.futures.as_completed(futures), 1):
            record = f.result()
            data["results"].append(record)
            checkpoint(path, data)
            print("%4d/%d %-9s %s" % (done, len(todo), describe(record), record["where"]), flush=True)
    sys.exit(summary(data["results"], len(todo)))


def cmd_one(args):
    mutants = [NONE] if args.place == "none" else [
        m for m in all_candidates(CORE + SHELL) if m[4].startswith(args.place + " ")]
    for m in mutants:
        record = check(m, args.chip, args.seeds, args.cycles, args.timeout)
        print(m[4], "->", describe(record), record["seconds"])
        if m is NONE and record["result"] != "survived":
            sys.exit(1)


def summary(results, planned):
    count = {}
    for r in results:
        count[r["result"]] = count.get(r["result"], 0) + 1
    checks = ("pins", "lockstep", "latch", "formal", "macro", "chip")
    caught = sum(count.get(k, 0) for k in checks)
    errors = [r for r in results if r["result"].startswith("error")]
    print("\n%d of %d judged, %d not reached, %d do not build, %d errors, %d timeouts"
          % (len(results), planned, planned - len(results), count.get("invalid", 0),
             len(errors), count.get("timeout", 0)))
    print("%d caught (%s), %d survived"
          % (caught, ", ".join("%d by %s" % (count[k], k) for k in checks if k in count) or "none",
             count.get("survived", 0)))
    for r in results:
        if r["result"] in ("survived", "timeout", "invalid"):
            print("  %s: %s" % (describe(r), r["where"]))
    for r in errors:
        print("  CHECK DID NOT RUN (%s): %s" % (r["result"], r["where"]))
    return 1 if errors else 0


def cmd_report(args):
    results = []
    planned = 0
    totals = set()
    for f in args.files:
        with open(f) as stream:
            data = json.load(stream)
        results.extend(data["results"])
        # Old files were written only at completion. 'n' may be a
        # campaign request, not the number assigned to this shard.
        planned += data.get("planned", len(data["results"]))
        if "total" in data:
            totals.add(data["total"])
    if args.all_shards:
        if len(totals) != 1:
            sys.exit("Expected shards from a single campaign with a known total")
        planned = totals.pop()
    sys.exit(summary(sorted(results, key=lambda r: r["where"]), planned))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list").set_defaults(fn=cmd_list)
    r = sub.add_parser("run")
    r.add_argument("--n", type=int, default=100)
    r.add_argument("--seed", type=int, default=1)
    r.add_argument("--shard")
    r.add_argument("--jobs", type=int, default=2)
    r.add_argument("--chip", action="store_true", help="run the whole-chip tests on what lockstep lets through")
    r.add_argument("--shell", action="store_true", help="also mutate the SPI port and the top level (chip tests only)")
    r.add_argument("--seeds", type=int, default=20)
    r.add_argument("--cycles", type=int, default=5000)
    r.add_argument("--places", help="semicolon-separated locations or exact edits from the log")
    r.add_argument("--out", default="mutation.json")
    r.set_defaults(fn=cmd_run)
    o = sub.add_parser("one")
    o.add_argument("place")
    o.add_argument("--chip", action="store_true")
    o.add_argument("--seeds", type=int, default=20)
    o.add_argument("--cycles", type=int, default=5000)
    o.set_defaults(fn=cmd_one)
    for parser in (r, o):
        parser.add_argument("--timeout", type=int, help="override each check's time limit in seconds")
    p = sub.add_parser("report")
    p.add_argument("files", nargs="+")
    p.add_argument("--all-shards", action="store_true", help="include missing shards of this campaign as not reached")
    p.set_defaults(fn=cmd_report)
    args = ap.parse_args()
    if args.cmd in ("one", "run") and args.timeout is not None and args.timeout <= 0:
        ap.error("--timeout must be positive")
    args.fn(args)


if __name__ == "__main__":
    main()
