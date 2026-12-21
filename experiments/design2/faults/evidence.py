"""Combine the individual results, retaining separate witnesses and proof checks."""
import ast
import hashlib
import json
from pathlib import Path
import re

import campaign
import drift
import inventory as inv
import longer
import historical
import outputs
import release

BUS = {"reset": (2, 4, 9, 10, 11, 42, 56, 160, 161),
       "clock": (*range(40, 51), 56, 160, 161),
       "preamble": (91, 92),
       "skew": (146, 147, 150, 151)}
MITER = (57, 99, 108, 122, 159)
MORE = {"irq": (53,), "traffic": (40, 2), "drift": BUS["skew"]}
EXTRA = dict(irq=["test_isa_encodings.irq_index_aliases.flop"], drift=[drift.TASK],
             traffic=[f"test_lockstep.{name}.{mode}" for mode in ("flop", "latch")
                      for name in ("reset_state", "random_lockstep")])


def read(path):
    return json.loads(path.read_bytes())


def require(ok, what):
    if not ok:
        raise ValueError(what)


def same(row, i, edits, digests):
    require(row["index"] == i and row["edit"] == edits[i][4], f"Wrong edit {i}")
    require(row["mutant_sha256"] == digests[i], f"Wrong planted bytes for {i}")


def extend(row, item):
    require(row["verdict"] in ("review", "caught") and
            item["verdict"] in ("review", "caught"), row["index"])
    for field in ("passed", "undecided"):
        if item.get(field):
            row.setdefault(field, []).extend(item[field])
    if item["verdict"] == "caught":
        if row["verdict"] == "caught":
            others = row.setdefault("additional", {})
            require(item["check"] not in others, row["index"])
            others[item["check"]] = item["detail"]
        else:
            row.update({k: item[k] for k in ("verdict", "check", "detail")})


def witness(item, log):
    """Do not let a stale verdict or an induction trace replace a failing test."""
    i = item["index"]
    require(log.startswith(item["edit"] + "\n"), i)
    if item["verdict"] == "invalid":
        require("=== build exit 1 ===\nERROR: " + item["detail"] in log, i)
        return
    task = item["check"]
    title = f"=== {task} exit 2 ==="
    require(log.count(title) == 1, f"Missing failed job {i}")
    part = log.split(title)[1]
    if "." not in task:
        require("counterexample trace [basecase]" in part, f"Missing reset trace {i}")
        item["detail"] = campaign.formal_result(2, part, True)
    else:
        require("AssertionError: " + item["detail"] in part and
                "TESTS=1 PASS=0 FAIL=1 SKIP=0" in part, f"Missing test failure {i}")
        if task == drift.TASK:
            expr = "assert await chip.bridge(eth.poll_raw)() == (raw, True)"
            require(expr in part, f"Different Ethernet assertion {i}")
            # The assertion formatter can abbreviate long packets. Never
            # infer a length from a shortened representation.
            left = part.split("AssertionError: assert ", 1)[-1].splitlines()[0].split(" == ")[0]
            detail = "poll_raw() did not return the expected 1,518 bytes and good FCS"
            if left.startswith("(b") and left.endswith(", False)") and "..." not in left:
                packet, good = ast.literal_eval(left)
                require(type(packet) is bytes and good is False, i)
                detail = f"poll_raw() returned {len(packet)} bytes and a bad FCS"
            item["detail"] = detail


def transcript(item, path):
    """Require the log for every control, successful test and incomplete proof."""
    log = path.read_text()
    i = item["index"]
    require(log.startswith(item["edit"] + "\n"), i)
    titles = list(re.finditer(r"^=== ([\w.]+) exit (-?\d+) ===$", log, re.M))
    actual = [(m[1], int(m[2])) for m in titles]
    expected = [("compile", 0), ("build", int(item["verdict"] == "invalid"))]
    expected += [(task, 0) for task in item["passed"]]
    expected += [(task, 4) for task in item.get("undecided", [])]
    if item["verdict"] == "caught":
        expected.append((item["check"], 2))
    require(sorted(actual) == sorted(expected) and len(dict(actual)) == len(actual),
            f"Missing or repeated job in {path}")
    for j, (task, status) in enumerate(actual):
        if task in ("compile", "build") or status == 2:
            continue
        end = titles[j+1].start() if j+1 < len(titles) else len(log)
        section = log[titles[j].end():end]
        if status == 4:
            require("." not in task and "DONE (UNKNOWN, rc=4)" in section, path)
        elif "." in task:
            require(section.count("TESTS=1 PASS=1 FAIL=0 SKIP=0") == 1, path)
            if task.startswith("test_lockstep.random_lockstep."):
                require("lockstep clean: 20 seeds, 109379 cycles compared" in section, path)
        else:
            require(section.count("DONE (PASS, rc=0)") == 1, path)
    if item["verdict"] in ("caught", "invalid"):
        require(actual[-1][0] == item["check"], f"Failure must be the last job in {path}")
        witness(item, log)


def merge(raw, rows, edits, digests, extra=False):
    clean = read(raw / "000.json")
    same(clean, 0, edits, digests)
    controls = clean["passed"]
    require(clean["verdict"] == "clean" and controls and not clean.get("undecided"), raw)
    transcript(clean, raw / "000.log")
    for path in sorted(raw.glob("[0-9][0-9][0-9].json")):
        i = int(path.stem)
        if i == 0:
            continue
        item = read(path)
        same(item, i, edits, digests)
        checks = item["passed"] + item.get("undecided", [])
        transcript(item, path.with_suffix(".log"))
        if item["verdict"] == "caught":
            checks.append(item["check"])
        require(set(checks) <= set(controls), f"Uncontrolled check {path}")
        if extra:
            extend(rows[i], item)
        else:
            require(i not in rows, f"Duplicate edit {i}")
            rows[i] = item
    return set(controls)


def bus(out, rows, edits, digests):
    for bench, cases in BUS.items():
        for i in (0, *cases):
            item = read(out / "bus" / f"{bench}-{i:03d}.json")
            same(item, i, edits, digests)
            require(item["bench"] == bench, i)
            pair = item["results"]
            require(set(pair) == {"flop", "latch"} and pair["flop"] == pair["latch"], i)
            if not i:
                require(pair["flop"] is None, f"Failed control for {bench}")
                continue
            rows[i].setdefault("bus", {})[bench] = pair["flop"]


def paired(out, rows, edits, digests, mutate):
    for i in (0, 158, *MITER):
        proof = read(out / "miter" / f"receiver-{i:03d}.json")
        log = (out / "miter" / f"receiver-{i:03d}.log").read_text()
        if i:
            same(proof, i, edits, digests)
        else:
            require(proof["mutant_sha256"] == hashlib.sha256(
                    (mutate.SRC / "mimic_mrx.v").read_bytes()).hexdigest(), "Clean receiver")
        if i == 158:
            require(proof["proof"] == "counterexample" and "receiver.v:" in proof["detail"], i)
            require("DONE (FAIL, rc=2)" in log and "counterexample trace [basecase]" in log
                    and "Assert failed in compare: " + proof["detail"] in log, i)
        else:
            require(proof["proof"] == "induction" and "DONE (PASS, rc=0)" in log
                    and "successful proof by k-induction" in log, i)
            if i:
                rows[i]["paired"] = "induction"
    steps = read(out / "miter/cover.json")
    require(len(steps) == 3 and all(2 < s < 130 for s in steps), "Unreached receiver mode")
    log = (out / "miter/cover.log").read_text()
    hits = re.findall(r"Reached cover statement in step (\d+) at compare: receiver.v:(\d+)", log)
    require("DONE (PASS, rc=0)" in log and len({line for _, line in hits}) == 3
            and [int(s) for s, line in sorted(hits, key=lambda p: int(p[1]))] == steps,
            "Missing cover traces")
    return steps


def deeper(out, rows, edits, digests, mutate):
    seen = set()
    for raw in sorted(out.glob("bounded*")):
        if not raw.is_dir():
            continue
        zero = read(raw / "000.json")
        task = zero.get("task", "mrx_track")
        require(task in longer.TASKS, raw)
        digest = hashlib.sha256((mutate.SRC / "mimic_mrx.v").read_bytes()).hexdigest()
        require(zero["index"] == 0 and zero["mutant_sha256"] == digest and
                zero["verdict"] == "clean" and zero["depth"] == longer.DEPTH, raw)
        for path in sorted(raw.glob("[0-9][0-9][0-9].json")):
            i = int(path.stem)
            if not i:
                continue
            item = read(path)
            same(item, i, edits, digests)
            require(i not in seen and item["depth"] == longer.DEPTH, path)
            require(rows[i].get("undecided") == [task] and item.get("task", "mrx_track") == task, path)
            seen.add(i)
            if item["verdict"] == "witness":
                log = path.with_suffix(".log").read_text()
                require(campaign.formal_result(2, log, "counterexample trace:" in log) == item["detail"]
                        and re.search(r"failed assertion [^\n]+ at " + re.escape(item["detail"]) +
                                      rf"[-.\d]+ step {item['step']}\b", log), i)
                rows[i]["deep"] = dict(detail=item["detail"], step=item["step"])
            else:
                require(item["verdict"] == "no witness", path)
                rows[i]["deep"] = None
    require(seen == {i for i, row in rows.items() if row.get("undecided")},
            "Deeper search does not match inconclusive proofs")


def collect(out):
    out = Path(out)
    with inv.candidate() as (root, mutate):
        edits = [mutate.NONE, *inv.changed(mutate)]
        digests = [inv.digest(mutate, m) for m in edits]
        rows, controls = {}, set()
        for raw in [out / "all", *sorted(out.glob("tail*"))]:
            if raw.is_dir():
                controls.update(merge(raw, rows, edits, digests))
        require(sorted(rows) == list(range(1, len(edits))), "Incomplete hardware census")
        for name, ids in MORE.items():
            require(all((out / name / f"{i:03d}.json").exists() for i in ids), name)
            controls.update(merge(out / name, rows, edits, digests, extra=True))
        for i in (0, 41):
            built = read(out / "reset-check" / f"reset-{i:03d}.json")
            same(built, i, edits, digests)
            require(built["diagnostic"] == ([rows[i]["detail"]] if i else []),
                    "Different diagnostic with the SRAM and latch libraries")
        bus(out, rows, edits, digests)
        deeper(out, rows, edits, digests, mutate)
        steps = paired(out, rows, edits, digests, mutate)
        previous = read(out / "historical/historical.json")
        historical.audit(out / "historical", previous)
        for mode in (0, 1):
            for control in (None, "pad", "hold"):
                path = out / "release" / f"release-{mode}-{control or 'compare'}.log"
                release.verdict(path.read_text(), control)
        sweeps = [read(out / name) for name in ("outputs.json", "edge-other.json")]
        return dict(base=inv.CONTROL, source=inv.SPEC["source"], tested=inv.TESTED,
                    controls=sorted(controls), cover_half_steps=steps,
                    edits=[rows[i] for i in sorted(rows)],
                    previous=previous, outputs=sweeps)


def verdict(row, controls):
    i = row["index"]
    status = row["verdict"]
    passed = row["passed"]
    undecided = row.get("undecided", [])
    checks = passed + undecided
    if "deep" in row:
        require(len(undecided) == 1 and undecided[0] in longer.TASKS, i)
        if row["deep"] is not None:
            require(0 <= row["deep"]["step"] < longer.DEPTH and
                    re.fullmatch(rf"{undecided[0]}_props\.v:\d+(?:\.\d+)?", row["deep"]["detail"]), i)
    for name, witness in row.get("bus", {}).items():
        require(name in BUS and i in BUS[name], f"Unknown bus check {i}")
        if witness is not None:
            base = "skew_pins.py" if name == "skew" else name + ".sv"
            require(re.match(rf"{re.escape(base)}:\d+ ", witness), f"Missing bus witness {i}")
    for task, other in row.get("additional", {}).items():
        require(status == "caught" and "." in task and other.strip(), i)
        checks.append(task)
    if status == "invalid":
        require(row["check"] == "build" and row["detail"].startswith("Async reset "), i)
        return "invalid"
    if status == "caught":
        task = row["check"]
        checks.append(task)
        require(row["detail"].strip(), f"Missing witness {i}")
        if "." not in task:
            require(re.fullmatch(rf"{task}_props\.v:\d+(?:\.\d+)?", row["detail"]), i)
    require(set(checks) <= set(controls) and len(set(checks)) == len(checks), i)
    if status == "caught":
        return "standing"
    require(status == "review" and "check" not in row, i)
    if any(row.get("bus", {}).values()):
        return "new"
    if row.get("paired") == "induction" and i in MITER:
        return "equivalent"
    raise ValueError(f"Unresolved edit {i}")


def coverage(row, primary):
    """All scheduled checks through the first failure in each independent run."""
    i = row["index"]
    if row["verdict"] == "invalid":
        require(not row["passed"] and not row.get("undecided"), i)
        return
    observed = row["passed"] + row.get("undecided", [])
    failures = set(row.get("additional", {}))
    if row.get("check"):
        failures.add(row["check"])
    attempted = set()
    for names in [primary, *(EXTRA[k] for k, ids in MORE.items() if i in ids)]:
        for name in names:
            attempted.add(name)
            if name in failures:
                break
    require(attempted == set(observed) | failures, f"Wrong checks for {i}")


def validate(record):
    require(record["base"] == inv.CONTROL and record["tested"] == inv.TESTED and
            record["source"] == inv.SPEC["source"], "Different source")
    with inv.candidate() as (root, mutate):
        edits = [mutate.NONE, *inv.changed(mutate)]
        digests = [inv.digest(mutate, m) for m in edits]
        require(len(record["edits"]) == len(edits) - 1, "Missing row")
        for i, row in enumerate(record["edits"], 1):
            same(row, i, edits, digests)
            coverage(row, campaign.tests(edits[i]))
            require(("deep" in row) == bool(row.get("undecided")), i)
            require(("paired" in row) == (i in MITER), i)
            require(set(row.get("bus", {})) == {b for b, ids in BUS.items() if i in ids}, i)
            verdict(row, record["controls"])
        expected = {t for m in edits[1:] for t in campaign.tests(m)}
        expected.update(t for names in EXTRA.values() for t in names)
        require(record["controls"] == sorted(expected), "Missing clean run")
        require(record["cover_half_steps"] == [59, 61, 77], "Missing mode reachability")
        ids = {i for i, m in enumerate(edits) if m[0] == "mimic_mrx.v"}
        outputs.validate(root, record["outputs"], ids, set(MITER))
        older = [dict(edit=m[4], proof=tag, mutant_sha256=inv.digest(mutate, m))
                 for m, tag in inv.old(root, mutate)]
        require(record["previous"] == older, "Wrong list of historical proofs")
