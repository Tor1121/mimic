"""Bind every experiment to the input manifest before rendering one page."""
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback

import audit
import reset_check
from record import TOP, capture, check, digest, git

TASKS = {
    "layout": ["GDS signal connectivity"],
    "slow": ["Slow SDF pins", "Slow reset within one clock"],
    "typ": ["Typical SDF pins", "Typical reset within one clock"],
    "fast": ["Fast SDF pins", "Fast reset within one clock"],
    "power": ["Idle power", "UART power", "USB power"],
    "replay": ["Software replay"],
}


def verify(key, sub):
    check(key["src"] == git("rev-parse", "HEAD:src") and key["verifier"] == git("rev-parse", "HEAD")
          and key["sw"] == git("rev-parse", "HEAD:sw")
          and key["evidence"] == os.getenv("GITHUB_RUN_ID", "local")
          and key["iteration"] == os.getenv("GITHUB_RUN_ATTEMPT", "1"), "wrong evidence run or tree")
    check(key["files"] == {p.name: digest(p.read_bytes()) for p in sub.rglob("*") if p.is_file()},
          "modified inputs")
    subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "src", "test", "sw", "info.yaml"], check=True)


def compare_layout(sub, work):
    import layout
    actual = layout.extract(sub / (TOP + ".gds"))
    (work / "extracted.json").write_text(json.dumps(actual))
    reference = layout.read_verilog(sub / (TOP + ".v"))
    result = layout.compare(actual, reference)
    fault = work / "short.gds"
    layout.bridge(sub / (TOP + ".gds"), fault)
    audit.rejected("net count mismatch", layout.compare, layout.extract(fault), reference)
    return [True, result + ". Clock/reset short rejected"]


def version(*cmd):
    return subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT).splitlines()[0]


def evaluate(task, work, sub):
    if task == "layout":
        import igraph
        import klayout.db as db
        return [compare_layout(sub, work)], f"KLayout {db.__version__}, igraph {igraph.__version__}"
    if task == "replay":
        return [audit.replay(work)], version("verilator", "--version") + ", " + version("python3", "-m", "pytest", "--version")
    if task == "power":
        results = [audit.power(work / case, case) for case in ("idle", "uart", "usb")]
        log = work / "idle/power.log"
    else:
        results = [audit.timed(work, task)]
        try:
            results.append(reset_check.score(work))
        except (ValueError, OSError) as error:
            results.append([False, str(error)])
        log = work / "sta.log"
    sta = capture(r"OpenSTA (\S+)", log.read_text())
    tools = f"OpenSTA {sta}, {version('iverilog', '-V')}, cocotb {version('cocotb-config', '--version')}"
    return results, tools


def worker(task, folder, work):
    key = json.loads((folder / "record.json").read_text())["key"]
    verify(key, folder / "sub")
    labels = TASKS[task]
    try:
        results, tools = evaluate(task, work, folder / "sub")
    except Exception as e:
        traceback.print_exc()
        results = [[False, str(e)[:250]] for _ in labels]
        tools = "see job log"
    rows = dict(zip(labels, results, strict=True))
    payload = dict(key=key, tools=tools, rows=rows)
    (work / (task + ".json")).write_text(json.dumps(payload, indent=2))
    return all(ok for ok, _ in results)


def render(record, directory):
    key, rows = record["key"], record["rows"].copy()
    versions = set()
    for task, labels in TASKS.items():
        path = directory / (task + ".json")
        if not path.exists():
            rows.update({label: [False, "No result received"] for label in labels})
            continue
        item = json.loads(path.read_text())
        check(item["key"] == key and set(item["rows"]) == set(labels), "mixed evidence: " + task)
        versions.add(item["tools"])
        rows.update(item["rows"])
    lines = [
        "# Final chip evidence", "",
        f"Build {key['run']} (#{key['number']}, attempt {key['attempt']}) at `{key['commit']}`", "",
        f"Source tree `{key['src']}`", "",
        f"Software tree `{key['sw']}`", "",
        f"Evidence {key['evidence']} (attempt {key['iteration']}) at `{key['verifier']}`", "",
        "Build jobs " + ", ".join(f"{k} {v}" for k, v in key["jobs"].items()), "",
        f"Flow {key['flow']}, PDK `{key['pdk']}`", "",
        "\n\n".join(sorted(versions)),
        "", "| Check | Verdict | Evidence |", "|---|---|---|",
    ]
    runs = {}
    for label, (ok, detail) in rows.items():
        check(type(ok) is bool, "invalid verdict")
        detail = str(detail).replace("|", " / ").replace("\n", " ")
        detail, _, names = detail.partition(". Ran ")
        if names:
            for name in names.split(", "):
                runs.setdefault(name, []).append(label.split()[0])
        lines.append(f"| {label} | {'PASS' if ok else 'FAIL'} | {detail} |")
    if runs:
        lines += ["", "## Timed cases run", ""]
        groups = {}
        for name, corners in runs.items():
            groups.setdefault(", ".join(corners), []).append(f"`{name}`")
        for corners, names in groups.items():
            lines += [f"**{corners}** ({len(names)}) " + ", ".join(names), ""]
    lines += ["", "The original 1 ns reset assertion was written for simulation without wire delays. "
              "It still counts in the SDF pin verdict. The separate limit allows one 48 MHz period "
              "(20.833 ns) for bus handoff after reset. All eight enables must drop and stay off, "
              "and dedicated outputs must settle low for the rest of the 100 ns observation.",
              "", "SDF verdicts cover completed tests only. The test clocks and stimuli are unchanged. "
              "The simulator uses unconditional delays, one SRAM bus delay and no dynamic timing checks.",
              "", "GDS coverage ends at named cell pins. Power uses functional gate VCD, typical libraries "
              "and nominal SPEF at 48 MHz. It excludes pad loads, board losses and delay glitches. "
              "The macro contributes leakage only. The idle trace must fail the UART activity check.",
              "", "## Submitted files"]
    lines += [f"- {name} {i} `{sha}`" for name, (i, sha) in key["archives"].items()]
    lines += [f"- {name[len(TOP)+1:]} `{sha}`" for name, sha in key["files"].items() if name.startswith(TOP)]
    return "\n".join(lines) + "\n", all(ok for ok, _ in rows.values())


if __name__ == "__main__":
    task, folder, work = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    record = json.loads((folder / "record.json").read_text())
    verify(record["key"], folder / "sub")
    if task == "summary":
        page, ok = render(record, work)
        (work / "evidence.md").write_text(page)
        print(page)
    elif task == "verify":
        ok = True
    else:
        ok = worker(task, folder, work)
    sys.exit(0 if ok else 1)
