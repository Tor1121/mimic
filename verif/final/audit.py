"""Reject vacuous runs, missing annotation, skipped replay or substituted activity."""
from collections import Counter, defaultdict
import filecmp
import math
import re
import xml.etree.ElementTree as ET

from record import CASES, capture, check


def rejected(reason, fn, *args):
    try:
        fn(*args)
    except ValueError as e:
        if reason in str(e):
            print("Fault detected:", e)
            return
        raise
    raise RuntimeError("fault escaped: " + reason)


def wire_writes(expected, created, written):
    check(expected and any(any(pair) for pair in expected.values()), "no nonzero wire delays")
    check(Counter(expected.keys()) == created, "missing or duplicate interconnect")
    for n, pair in expected.items():
        check(tuple(written[n]) == pair, f"wire delay mismatch at SDF line {n}")


def verify_corner(sdf, corner, *, adapted=False):
    v, t = {"slow": (1.08, 125), "typ": (1.2, 25), "fast": (1.32, -40)}[corner]
    for field, value in (("VOLTAGE", v), ("TEMPERATURE", t)):
        mid = f"{value:.3f}" if adapted and corner == "typ" else ""
        check(f"({field} {value:.3f}:{mid}:{value:.3f})" in sdf, "wrong SDF corner")


def parasitics(log):
    missing = int(capture(r"Found (\d+) unannotated drivers", log))
    drivers = re.findall(r"^ (\S+)$", log, re.M)
    check(missing == len(drivers) and "Found 0 partially unannotated drivers." in log
          and all(re.fullmatch(r"ena|clkload\d+/[XY]", d) for d in drivers),
          "unexpected driver without parasitics")


def annotate(folder, corner):
    # Same VPI readback and tolerance as flow/sdf/check.py. Keep the
    # annotation audit independent of any particular test waveform.
    parasitics((folder / "sta.log").read_text())
    index = {"fast": 0, "typ": 1, "slow": 2}[corner]

    def ps(token):
        triplet = token.strip("()").split(":")
        check(len(triplet) == 3, "incomplete SDF triplet")
        return round(float(triplet[index]) * 1000)

    actual = defaultdict(set)
    with (folder / "paths.txt").open() as f:
        for line in f:
            inst, src, dst, rise, fall = line.split()
            actual[inst, src, dst].add((int(rise), int(fall)))
    wires, paths, conditional = {}, set(), set()
    ignored = checks = 0
    with (folder / "trial.sdf").open() as f:
        for n, line in enumerate(f, 1):
            fields = line.split()
            if not fields:
                continue
            if fields[0] == "(INSTANCE":
                inst = fields[1].rstrip(")")
            elif fields[0] == "(INTERCONNECT":
                wires[n] = tuple(map(ps, fields[3:]))
            elif fields[0] == "(TIMINGCHECK":
                checks += 1
            elif fields[0] == "(IOPATH":
                key = (inst, fields[1], fields[2])
                if line.startswith("     ("):
                    conditional.add(key)
                    ignored += 1
                    continue
                # Asserting active-low reset can only pull Q down. The
                # missing rise is spelled () at every corner. Require zero
                # readback on that side too, as in the original path audit.
                if fields[1:4] == ["RESET_B", "Q", "()"]:
                    fields[3] = "(0:0:0)"
                pair = tuple(map(ps, fields[3:]))
                check(key not in paths and actual[key] and len(pair) == 2 and
                      all(abs(a - b) <= 5 for v in actual[key] for a, b in zip(v, pair)),
                      f"cell readback mismatch {key}")
                paths.add(key)
    raw = (folder / "raw.sdf").read_text()
    verify_corner(raw, corner)
    with (folder / "trial.sdf").open() as f:
        verify_corner(f.read(1024), corner, adapted=True)
    check(paths and conditional <= paths and len(wires) == raw.count("(INTERCONNECT")
          and len(paths) + ignored + 31 == raw.count("(IOPATH"), "incomplete SDF")
    log = (folder / "run.log").read_text(errors="replace")
    # An AssertionError in a later test belongs to the pin verdict. Keep
    # its name and the annotation counts on the page even on failure.
    initialization, marker, _ = log.partition("AUDIT_DONE")
    check(marker and "SDF ERROR" not in log and "Error:" not in initialization
          and log.count("COND not supported.") == ignored
          and log.count("TIMINGCHECK not supported.") == checks, "annotation error or warning count")
    created, written = Counter(), defaultdict(list)
    for num, info in re.findall(r"SDF INFO: trial.sdf:(\d+): (.*)", log):
        if info.startswith("Created a vpiInterModPath"):
            created[int(num)] += 1
        elif info.startswith("Putting delay:"):
            written[int(num)].append(round(float(info.split()[2]) * 1000))
    wire_writes(wires, created, written)
    # Plant a 1 ns error in the first nonzero wire write.
    line = next(n for n, pair in wires.items() if any(pair))
    written[line][0] += 1000
    rejected("wire delay mismatch", wire_writes, wires, created, written)
    nonzero = sum(any(pair) for pair in wires.values())
    reset = (folder / "reset.log").read_text()
    arrivals = re.findall(r"([0-9.]+) +data arrival time", reset)
    endpoints = re.findall(r"^Endpoint: uio_oe\[(\d+)\]", reset, re.M)
    check(len(arrivals) == 16 and Counter(endpoints) == Counter("01234567"*2),
          "missing reset paths")
    lo, hi = min(map(float, arrivals)), max(map(float, arrivals))
    return (f"{len(wires)} wires ({nonzero} nonzero), {len(paths)} paths, "
            f"{ignored} conditions and {checks} timing blocks ignored. Wrong wire delay rejected. "
            f"Separate static reset-to-OE estimate {lo:.4f}–{hi:.4f} ns")


def pin_run(folder, expected):
    started = (folder / "started.txt").read_text().split()
    passed = (folder / "passed.txt").read_text().split()
    check(started and started == expected[:len(started)] and len(set(started)) == len(started),
          "empty or invalid pin test selection")
    cases = ET.parse(folder / "results.xml").findall(".//testcase")
    check(len(cases) == len(CASES), "missing test results")
    ran = [(n, c) for n, c in zip(CASES, cases) if c.find("skipped") is None]
    check([c.get("name") for c in cases] == [n.split(".")[1] for n in CASES]
          and [n for n, _ in ran] == started
          and all(float(c.get("sim_time_ns")) > 0 for _, c in ran),
          "test log does not match run list")
    failed = set(started) - set(passed)
    failed.update(n for n, c in ran if len(c))
    check([n for n in started if n in passed] == passed, "invalid pass list")
    return started, failed


def timed(folder, corner, previous=None):
    detail = annotate(folder, corner)
    if previous is None:
        started, failed = pin_run(folder, CASES)
    else:
        # Local continuation of a budget-limited simulation. A repeat of
        # reset gives us the longer observation, never a second pass credit.
        for name in ("dut.v", "raw.sdf", "trial.sdf", "sta.log", "reset.log"):
            check(filecmp.cmp(previous / name, folder / name, shallow=False),
                  "different simulation input " + name)
        check(annotate(previous, corner) == detail, "different delay annotation")
        prefix, failed = pin_run(previous, CASES)
        reset = "test.reset_held_releases_the_pads"
        check(reset in prefix, "missing original reset test")
        more, failures = pin_run(folder, [reset] + CASES[len(prefix):])
        started = prefix + more[1:]
        check(started == CASES, "incomplete continuation")
        failed.update(failures)
    return [not failed,
            f"{len(started)-len(failed)}/{len(CASES)} passed, {len(CASES)-len(started)} unrun. {detail}. "
            + ("Failed " + ", ".join(sorted(failed)) + ". " if failed else "") + "Ran " + ", ".join(started)]


def trace(path, case):
    # Read only top-level pins from the full cell trace. Check the real
    # observation interval, not the command-line test selection.
    pins = {"clk", "ena", "rst_n", "ui_in", "uio_in", "uio_oe", "uo_out", "uio_out"}
    ids, bits, changes = {}, {}, Counter()
    last = None
    clocks = 0
    with path.open() as f:
        for line in f:
            if "$var " in line:
                # The chip's own scope comes first, and other wires stand between its pins.
                fields = line.split()
                if fields[4] in pins:
                    ids.setdefault(fields[4], fields[3])
            if len(ids) == len(pins):
                break
        clk = ids["clk"]
        watched = {ids["uo_out"]: 4, ids["uio_oe"]: 6, ids["uio_in"]: 6, ids["uio_out"]: 6}
        for line in f:
            if line.startswith("#"):
                now = int(line[1:])
            elif line == "1" + clk + "\n":
                check(last is None or now - last == 20834, "wrong VCD clock")
                last = now
                clocks += 1
            elif line.startswith("b"):
                vector, name = line[1:].split()
                if name in watched:
                    value = vector.zfill(8)[-1-watched[name]]
                    if name in bits and {value, bits[name]} == {"0", "1"}:
                        changes[name] += 1
                    bits[name] = value
    check(clocks >= 500 and set(bits) == set(watched), "short or incomplete VCD")
    tx, oe, rx, dp = (changes[ids[name]] for name in ("uo_out", "uio_oe", "uio_in", "uio_out"))
    active = {"idle": tx == oe == rx == dp == 0, "uart": tx >= 20 and oe == 0,
              "usb": oe >= 4 and rx >= 20 and dp >= 20}
    check(active[case], f"wrong activity for {case}: TX {tx}, OE {oe}, RX {rx}, D+ {dp}")
    return clocks


def power(folder, case):
    path = folder / "pins.vcd"
    clocks = trace(path, case)
    if case == "idle":
        rejected("wrong activity", trace, path, "uart")
    result, = ET.parse(folder / "results.xml").findall(".//testcase")
    check(not len(result) and result.get("name") == "activity", "failed stimulus")
    log = (folder / "power.log").read_text()
    parasitics(log)
    count = int(capture(r"^vcd\s+(\d+)$", log))
    check(count > 1000 and int(capture(r"^unannotated\s+(\d+)$", log)) == 0,
          "incomplete activity annotation")
    values = [float(v)*1000 for v in capture(r"^Total\s+(.+?)\s+100.0%", log).split()]
    check(len(values) == 4 and all(math.isfinite(v) and v > 0 for v in values)
          and math.isclose(sum(values[:3]), values[3], rel_tol=1e-5), "invalid power")
    return [True, f"{values[3]:.6f} mW ({values[0]:.6f} internal, {values[1]:.6f} switching, "
            f"{values[2]:.6f} leakage), {clocks} rises, {count} annotated pins"]


def replay(folder):
    cases = []
    ntests = chips = clocks = xfails = excluded = 0
    for name in ("software", "devices"):
        suite = ET.parse(folder / (name + ".xml")).findall(".//testcase")
        check(suite, "empty suite")
        for test in suite:
            check(test.find("failure") is None and test.find("error") is None, "failed software")
            for skip in test.findall("skipped"):
                check(skip.get("type") == "pytest.xfail", "skipped software")
                xfails += 1
            cases.append((test.get("classname"), test.get("name")))
        log = (folder / (name + ".log")).read_text()
        totals, = re.findall(r"replayed on the Verilog: (\d+) tests, (\d+) chips, (\d+) clocks", log)
        tests, models, count = map(int, totals)
        ntests += tests
        chips += models
        excluded += sum(map(int, re.findall(r"(\d+) models that a test made different", log)))
        check(count > 0, "empty replay")
        clocks += count
    check(len(cases) == len(set(cases)) and clocks >= 40_000_000, "duplicate or insufficient replay")
    return [True, f"{len(cases)-xfails} passed, {xfails} expected failures, 0 skipped. "
            f"{ntests:,} replay tests, {chips:,} chips, {clocks:,} clocks, {excluded} altered models excluded"]
