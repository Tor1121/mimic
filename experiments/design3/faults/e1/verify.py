#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Read all raw logs or validate the portable E1 receipts in this directory."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from source import HERE, require, sha, snapshot
from observations import generate
from worker import family, recipe
from audit import checks, compare_result, load_raw, signal
from campaign import save
import invariant
from partitions import BOUNDARIES, RETEST, TRACE, split

LIMIT = "simulation error None"
LIMIT_PATTERN = r"=== simulate exit=None wall=(\d+\.\d+) s"


def anchors_ok(rows, anchors):
    reads = {}
    for clock, addr, want in anchors["literal_reads"]:
        row = rows[clock].packed
        require(clock not in reads and (row >> 120) == 5, "wrong literal read clock")
        require((row >> 113) & 127 == addr and (row >> 33) & 0xffffffff == want,
                f"wrong literal at clock {clock}")
        reads[clock] = (addr, want)
    seen = set()
    for key, (number, clock, want) in anchors["captured"].items():
        require(clock not in seen and rows[clock].case == key, "wrong capture clock")
        require(1 <= number <= 141 and 0 <= want <= 0xffffffff, "bad capture value")
        seen.add(clock)
    require(not seen.intersection(reads) and len(seen) == 168 and len(reads) == 269,
            "anchor coverage changed")
    return reads


def pin_expectations(rows):
    """Independent review after the sweep. Reconstruct the literal command sequence."""
    expected = {}
    for mode in (1, 0x41, 0x81, 0xc1):
        case = f"mov-pins-and-dirs-{mode:02x}"
        writes = [(i, r.packed >> 113 & 127, r.packed >> 81 & 0xffffffff)
                  for i, r in enumerate(rows) if r.case == case and r.packed >> 121 & 1]
        program = [(0x6a, mode), (0x25, 0x08200000), (0x21, 0x0015f000),
                   (0x24, 0xe003), (0x26, 2), (0x24, 0x80a0),
                   (0x24, 0xa007), (0x24, 0xa067), (0x24, 0x6004)]
        require([(addr, val) for _, addr, val in writes] == program, "changed pin probe")
        # SET writes 3. A PULL of 2 leaves the pads alone. Its selector bit
        # 2 is clear, so MEASURED MOV and both forms of OUT leave levels
        # unchanged. MOV PINDIRS uses the independent V0 switch.
        after_mov = 3 if mode & 64 else 2
        direction = 0 if mode & 128 else 2
        values = ((3, 0), (3, 0), (after_mov, 0),
                  (after_mov, direction), (after_mov, direction))
        commands = [(clk+1, op) for clk, addr, op in writes if addr == 0x24]
        for (clk, op), (level, oe) in zip(commands, values, strict=True):
            step = rows[clk]
            require(step.case == case and step.packed >> 120 == 4, "missing execution edge")
            require(step.packed >> 9 & 0xffffff == (level << 8) | oe, "wrong pin expectation")
            expected[clk] = (op, level, oe)
    require(len(expected) == 20, "missing pin observations")
    return expected


def anchor_table(rows, anchors):
    result = {}
    for clock, (addr, want) in anchors_ok(rows, anchors).items():
        result[clock] = f"read\t{rows[clock].case}\t0x{addr:02x}\t{want:08x}"
    for key, (number, clock, want) in anchors["captured"].items():
        result[clock] = f"captured\t{key}\t{number:03d}\t{want:08x}"
    for clock, (word, level, oe) in pin_expectations(rows).items():
        require(clock not in result, "duplicate observation")
        result[clock] = f"post_edge\t{rows[clock].case}\t0x{word:04x}\t{oe << 16 | level:08x}"
    return "clock\tkind\tcase\taddress_row_or_word\tvalue_hex\n" + "".join(
        f"{n}\t{result[n]}\n" for n in sorted(result))


def terminator(text, row):
    if row.get("reason") == LIMIT:
        require(not re.search(r"\bD3(?:PASS|MISS|UNKNOWN)\b|FATAL:|ERROR:", text),
                "timeout with contradictory simulation output")
        lines = [line for line in text.splitlines() if re.fullmatch(LIMIT_PATTERN, line)]
    elif row["verdict"] == "build":
        lines = re.findall(r"^ERROR: .+$", text, re.M)
    else:
        lines = re.findall(r"\bD3(?:PASS|MISS|UNKNOWN) [^\n]+", text)
    require(len(lines) == 1, f"missing or duplicate termination {row['index']}")
    return lines[0].strip()


def log_data(folder, gen, selected, rows, spec, anchors):
    ids = {e.index for e in selected}
    for suffix in ("json", "log"):
        names = {p.name for p in folder.glob("[0-9][0-9][0-9]." + suffix)}
        require(names == {f"{n:03d}." + suffix for n in ids}, "missing or unexpected rows")
    records, total = load_raw(folder, gen, selected, rows, spec)
    require(json.loads((folder / "anchors.json").read_bytes()) == json.loads(json.dumps(anchors)),
            "changed independent observations")
    terminals = {}
    for i, item in records.items():
        text = (folder / f"{i:03d}.log").read_text()
        terminals[str(i)] = terminator(text, item)
    print(folder.name, len(records)-1, "edits and clean control", round(total, 3), "s")
    return {"recipe": spec, "records": list(records.values()), "terminals": terminals,
            "tools": json.loads((folder / "tools.json").read_bytes())}


def audit_run(run, gen, selected, rows, spec, primary=False):
    require(run["recipe"] == spec and selected[0].index == 0, "different recipe or no control")
    require(set(run) == {"recipe", "records", "terminals", "tools"}, "unexpected fields")
    tools = {"yosys": "Yosys", "iverilog": "Icarus Verilog", "vvp": "Icarus Verilog"}
    require(set(run["tools"]) == set(tools), "missing tool versions")
    for tool, prefix in tools.items():
        require(run["tools"][tool].startswith(prefix), "wrong tool identification")
    results = {}
    expected_fields = {"index", "edit", "mutant_sha256", "passed", "verdict"}
    require(set(run["terminals"]) == {str(e.index) for e in selected}, "wrong terminations")
    for edit, row in zip(selected, run["records"], strict=True):
        n = edit.index
        compare_result(edit, row, gen, rows)
        verdict = row["verdict"]
        if verdict == "caught":
            extra = {"cycle", "channel", "want", "got", "case", "row"}
            term = "D3MISS {cycle} {channel} {want} {got}".format(**row)
        elif verdict == "build":
            extra = {"reason", "stage"}
            term = row["reason"]
            require(term.startswith("ERROR:"), f"nonfatal build termination {n}")
        elif row["reason"] == LIMIT:
            extra = {"reason"}
            require(primary and n in RETEST and row["passed"] == checks(gen, edit),
                    "unrecovered timeout")
            term = run["terminals"][str(n)]
            match = re.fullmatch(LIMIT_PATTERN, term)
            require(match and float(match[1]) >= 1800, "bad wall-time termination")
        else:
            extra = {"reason"}
            require(row["reason"] == "no difference", f"incomplete run {n}")
            term = f"D3PASS {len(rows)}"
        require(set(row) == expected_fields | extra, f"unexpected record fields {n}")
        require(run["terminals"][str(n)] == term, f"wrong end of log {n}")
        if n:
            require(n not in results, f"duplicate record {n}")
            results[n] = row
    return results


def proof_check(proof, edit, cells):
    fields = invariant.header(edit, cells)
    require(set(proof) == set(fields) | {"machines"} and fields.items() <= proof.items(),
            "different proof identity")
    require(len(proof["machines"]) == 4, "missing machine proof")
    for pos, sm in enumerate(proof["machines"]):
        require(set(sm) == {"shared", "private", "free", "terminals"}, "wrong proof record")
        require((sm["shared"], sm["private"], sm["free"]) == (263, 3, 6150 if pos == 0 else 5925),
                "wrong state cut")
        require(sm["terminals"] == invariant.EXPECT, "missing proof or negative control")


def inputs(root, edits):
    rows, vectors, anchors = generate(root)
    require(sha(vectors) == TRACE, "changed trace")
    yield "run", edits, rows, recipe(root, rows, vectors, anchors), anchors
    yield from split(root, edits, rows, anchors)
    import guard
    chosen, rows, spec, anchors, _ = guard.stimuli(root, edits)
    yield "guard", chosen, rows, spec, anchors


def collect(folder, gen, lines, runs):
    data = {"schema": 1, "lines": lines, "suites": {}, "proofs": {}}
    for name, chosen, rows, spec, anchors in runs:
        data["suites"][name] = log_data(folder / name, gen, chosen, rows, spec, anchors)
    for kind in ("plain", "cells"):
        data["proofs"][kind] = invariant.raw(folder / kind)
    return data


def assess(data, gen, edits, lines, runs):
    require(set(data) == {"schema", "lines", "suites", "proofs"} and data["schema"] == 1,
            "wrong receipt schema")
    require(data["lines"] == lines, "different source coordinates")
    require(set(data["suites"]) == {name for name, *_ in runs}, "wrong simulation suites")
    require(set(data["proofs"]) == {"plain", "cells"}, "incomplete proof configurations")
    results, rebuilt = {}, bytearray()
    for name, chosen, rows, spec, anchors in runs:
        observed = audit_run(data["suites"][name], gen, chosen, rows, spec, name == "run")
        if name.startswith("parts/"):
            require(tuple(observed) == RETEST and spec["range"][0] * 33 == len(rebuilt),
                    "wrong edit list or segment order")
            for n, item in observed.items():
                require(results[n][0] == "open" and item["verdict"] == "open"
                        and item["reason"] == "no difference", "incomplete segment or disagreement")
            rebuilt.extend("".join(r.hex() for r in rows).encode())
            continue
        if name == "guard":
            require(set(observed) == {invariant.INDEX}, "wrong boundary check")
            item = observed[invariant.INDEX]
            require(item.get("case") == "unsupported-switch" and item["channel"] == "read"
                    and signal(item) == "read 23" and item["want"] == "00000000"
                    and item["got"] == "00000001", "missing unsupported-mode counterexample")
            continue
        reads = anchors_ok(rows, anchors)
        pins = pin_expectations(rows)
        for n, row in observed.items():
            if name != "run":
                require(results[n][0] == "open", "reran a closed edit")
            literal = row.get("channel") == "read" and row.get("cycle") in reads
            if row["verdict"] == "caught" and not literal:
                key = row["channel"]
                require(key in ("levels", "directions") and row["cycle"] in pins,
                        f"missing independent witness for edit {n}")
                value = pins[row["cycle"]][1 if key == "levels" else 2]
                require(value == int(row["want"], 16), f"bad pad expectation for edit {n}")
            results[n] = (row["verdict"], name, row, literal)
    require(set(results) == set(range(1, len(edits))), "incomplete coverage")
    require(sha(rebuilt) == TRACE and len(rebuilt) == BOUNDARIES[-1] * 33,
            "segmented checks do not span every clock")
    n = invariant.INDEX
    require(results[n][0] == "open", "proof conflicts with observed response")
    for kind in ("plain", "cells"):
        proof_check(data["proofs"][kind], edits[n], kind == "cells")
    results[n] = ("conditional", *results[n][1:])
    return results


def escape(text):
    return "`" + text.replace("|", "\\|") + "`"


def summary(results, edits):
    totals = Counter(r[0] for r in results.values())
    direct = sum(r[3] for r in results.values())
    lines = [
        "# E1 observations by edit", "",
        "Source lines and columns refer to the staged E1 files. Each edit starts from",
        "the same unmodified chip. The [procedure](README.md), [independent checks](anchors.tsv)",
        "and [receipts](evidence.json) give the inputs and the limits of the comparison.", "",
        f"Of {len(results)} edits, the checks detected **{totals['caught']}**.",
        f"Of those, {direct} first disagreed at a hand-calculated read. The remaining",
        f"{totals['caught']-direct} first disagreed at a pin write. The recorded commands",
        "let us check those pin values independently after the sweep.",
        f"Build failures account for {totals['build']} edits. The conditional equivalence",
        f"proof covers edit {invariant.INDEX}. Unresolved edits total {totals['open']}.", "",
        "Clocks start at zero and include reset. Register addresses and observed",
        "values are hexadecimal. A case labelled D3 identifies the probe in progress.",
        "A wrong intermediate value can stop the run before its parked observation.", "",
        "| ID | Source edit | Result | Clock | Test or check | E1 → edit |",
        "| ---: | --- | --- | ---: | --- | --- |",
    ]
    for e in edits[1:]:
        verdict, suite, r, direct = results[e.index]
        label, result = suite, ""
        if verdict == "caught":
            label = r["case"]
            field = signal(r).replace("read ", "read 0x")
            result = f"{field} {r['want']} → {r['got']}"
            if direct:
                result += " (literal)"
        elif verdict == "build":
            label, result = r["stage"], r["reason"]
        elif verdict == "conditional":
            label, result = "IRQ index", "Phase clear on entry to measured mode"
        else:
            result = r["reason"]
        lines.append(f"| {e.index} | {escape(e.label)} | {verdict} | {r.get('cycle','')} "
                     f"| {escape(label)} | {escape(result)} |")
    return "\n".join(lines) + "\n"


def main(raw, folder, create):
    with snapshot() as (root, gen, edits, lines):
        runs = list(inputs(root, edits))
        receipt = folder / "evidence.json"
        data = collect(raw, gen, lines, runs) if raw else json.loads(receipt.read_bytes())
        results = assess(data, gen, edits, lines, runs)
        tables = {"anchors.tsv": anchor_table(runs[0][2], runs[0][4]),
                  "results.md": summary(results, edits)}
        if create:
            folder.mkdir(exist_ok=False, parents=True)
            save(receipt, data)
            for name, text in tables.items():
                (folder / name).write_text(text)
        else:
            require(data == json.loads(receipt.read_bytes()), "raw and portable receipts differ")
            for name, text in tables.items():
                require((folder / name).read_text() == text, f"stale {name}")
        print("Total", len(results), dict(Counter(item[0] for item in results.values())))
        print("Caught by", dict(Counter(item[2]["channel"] for item in results.values()
                                        if item[0] == "caught")))
        print("Literal read first", sum(item[3] for item in results.values()))
        for group in sorted({family(e) for e in edits[1:]}):
            subtotal = Counter(results[e.index][0] for e in edits[1:] if family(e) == group)
            print(group, dict(subtotal))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, help="campaign, boundary and proof directories")
    parser.add_argument("--output", type=Path, help="write new receipts in a fresh directory")
    parser.add_argument("--check", type=Path, default=HERE, help="existing receipts to audit")
    args = parser.parse_args()
    if args.output and not args.raw:
        parser.error("--output requires --raw")
    main(args.raw, args.output or args.check, args.output is not None)
