"""Organiser only. Rebuild the round five inventories from two clean checkouts."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

from round4 import rows

HERE = Path(__file__).resolve().parent
JUDGE = "1b6212f572062397ee0ee0f64eec0309db594db3"
TESTS = "b10ed32dc7453d1e5b433d57ddda144a541901d5"
CONTROL = 54  # reviewed Oregon family, outside the draw
FORMATS = (".cu8", ".cs8", ".cs16", ".ook")


def clean(repo, pin):
    def git(*args):
        return subprocess.check_output(["git", "-C", repo, *args]).strip()
    if git("rev-parse", "HEAD").decode() != pin or git("status", "--porcelain"):
        raise ValueError(f"expected clean {repo} at {pin}")


def judge(work, *args):
    return subprocess.check_output([work / "build/src/rtl_433", "-c", "0", *args],
                                   stderr=subprocess.PIPE)


def catalogue(work):
    repo = work / "rtl_433"
    clean(repo, JUDGE)
    devices = json.loads(judge(work, "-R", "json"))
    enabled = {d["num"]: d["dis"] == 0 for d in devices}
    header = (repo / "include/rtl_433_devices.h").read_text()
    names = re.findall(r"^    DECL\((\w+)\)", header, re.M)
    sources = {}
    for path in (repo / "src/devices").glob("*.c"):
        for name, body in re.findall(r"^r_device const (\w+)\s*=\s*\{(.*?)\};",
                                     path.read_text(), re.M | re.S):
            sources[name] = path, body
    result = {}
    for number, name in enumerate(names, 1):
        path, body = sources[name]
        modulation, = re.findall(r"^\s*\.modulation\s*=\s*(\w+)\s*,", body, re.M)
        if name == "new_template" and number not in enabled:
            continue
        result[number] = name, enabled[number], modulation, path, body
    if result.keys() != enabled.keys() or len(devices) != len(result):
        raise ValueError("judge and registration order disagree")
    return result


def messages(data):
    events = [json.loads(line) for line in data.splitlines() if line.strip()]
    for event in events:
        event.pop("time", None)
    return events


def identify(data, expected):
    """Require one protocol and the entire ordered answer, including repetitions."""
    events = messages(data)
    if not expected or not events:
        return None
    numbers = {event.pop("protocol", None) for event in events}
    if len(numbers) == 1 and events == expected:
        return numbers.pop()
    return None


def recordings(work, eligible):
    repo = work / "rtl_433_tests"
    clean(repo, TESTS)

    def match(answer):
        inputs = [answer.with_suffix(ext) for ext in FORMATS if answer.with_suffix(ext).is_file()]
        if not inputs or (answer.parent / "ignore").exists():
            return
        recording, = inputs
        expected = messages(answer.read_bytes())
        args = ["-F", "json", "-M", "protocol", "-r", recording]
        number = identify(judge(work, *args), expected)
        if number in eligible and identify(judge(work, "-R", str(number), *args), expected) == number:
            return number, sha256(recording.read_bytes()).hexdigest(), recording.relative_to(repo), (
                sha256(answer.read_bytes()).hexdigest())

    hits = defaultdict(dict)
    with ThreadPoolExecutor(4) as workers:
        for hit in workers.map(match, sorted((repo / "tests").rglob("*.json"))):
            if hit:
                number, digest, path, answer = hit
                hits[number].setdefault(digest, (path, answer))
    return hits


def extract(path, body, modulation, ranges):
    """Allow only whole lines inside a single descriptive block and scalar timings."""
    source = path.read_text()
    lines = source.splitlines()
    blocks = [(source.count("\n", 0, m.start()) + 1, source.count("\n", 0, m.end()) + 1)
              for m in re.finditer(r"/\*.*?\*/", source, re.S)]
    selected = []
    last = 0
    for part in ranges.split(","):
        ends = list(map(int, part.split("-")))
        a, b = ends[0], ends[-1]
        if not last < a <= b or not any(start < a <= b < end for start, end in blocks):
            raise ValueError(f"outside comment: {path}:{part}")
        selected.append("\n".join(lines[a-1:b]))
        last = b
    comment = "\n\n".join(selected) + "\n"
    if re.search(r"@fn|https?://|rtl_433|/\*|\*/|#include|[{}]\s*;|\breturn\b", comment):
        raise ValueError(f"unsafe excerpt: {path}")
    return comment, timing_table(path, body, modulation)


def timing_table(path, body, modulation):
    table = [f"modulation {modulation}"]
    for field in ("short_width", "long_width", "sync_width", "gap_limit", "reset_limit", "tolerance"):
        values = re.findall(rf"^\s*\.{field}\s*=\s*([^,]+),", body, re.M)
        if values:
            value, = values
            if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
                raise ValueError(f"non-scalar width: {path} {field}")
            table.append(f"{field} {value} us")
    if len(table) < 3:
        raise ValueError("missing pulse widths")
    return "\n".join(table) + "\n"


def description(name):
    if not re.fullmatch(r"\w+", name):
        raise ValueError("invalid description name")
    data = (HERE / "descriptions5" / (name + ".txt")).read_bytes()
    text = data.decode()
    if (not text.endswith("\n") or "\r" in text or "[D] " not in text
            or not all(re.fullmatch(r"\[[CDP]\] .+", line) for line in text.splitlines())
            or re.search(r"@fn|https?://|rtl_433|/\*|\*/|#include|[{}]|\breturn\b|~~~~", text)):
        raise ValueError(f"unsafe description: {name}")
    return text


def references(device):
    name, _, modulation, path, body = device
    text = description(name)
    widths = timing_table(path, body, modulation)
    table = "".join("[D] " + line for line in widths.splitlines(keepends=True))
    hashes = [sha256(data).hexdigest() for data in (path.read_bytes(), text.encode(), table.encode())]
    return [name, path.name, *hashes], text, table


def review(devices, hits):
    rules = {}
    for num, name, step, family, controls, field, bounds, reason in rows(HERE / "review5.tsv"):
        n = int(num)
        if n in rules or n not in devices or name != devices[n][0] or not reason.strip("- ") or step not in (
                "safety", "prior", "layout", "reference", "family", "pass"):
            raise ValueError(f"invalid review: {name}")
        if step in ("reference", "family", "pass") and not family.strip("- "):
            raise ValueError(f"missing family: {name}")
        if step == "pass":
            if "-" in (controls, field, bounds):
                raise ValueError(f"missing profile: {name}")
        elif (controls, field, bounds) != ("-", "-", "-"):
            raise ValueError(f"profile for exclusion: {name}")
        rules[n] = step, family, controls, field, bounds, reason
    if rules.keys() != {n for n in hits if len(hits[n]) >= 3}:
        raise ValueError("review must cover exactly the three-recording set")
    # Apply the reference rule before choosing the lowest number, even
    # when multiple declarations for the family live in the same file.
    first = {}
    for n in sorted(rules):
        step, family, *_ = rules[n]
        if step == "pass":
            first.setdefault(family, n)
    decisions = {}
    for n, (name, enabled, modulation, *_) in devices.items():
        if not enabled:
            decision = "disabled"
        elif not modulation.startswith("OOK_"):
            decision = "other modulation"
        elif n not in rules:
            decision = "fewer than three"
        else:
            step, family, _, _, _, reason = rules[n]
            decision = f"{step}: {reason}"
            if step == "family":
                if family not in first or first[family] >= n:
                    raise ValueError(f"no lower passing member: {name}")
                decision = f"family: {family}, kept {first[family]}"
            if step == "pass":
                winner = first[family]
                decision = "keep" if n == winner else f"family: {family}, kept {winner}"
        decisions[n] = decision
    if not decisions[CONTROL].startswith("prior:"):
        raise ValueError("adapter control is no longer excluded")
    return decisions, rules


def snapshot(work):
    devices = catalogue(work)
    hits = recordings(work, {n for n, (_, on, mod, *_) in devices.items()
                             if on and mod.startswith("OOK_")})
    decisions, rules = review(devices, hits)
    inventory = [["# number", "decoder", "modulation", "distinct matches or -", "decision"]]
    refs = [["# decoder", "source", "source sha256", "description sha256", "timings sha256"]]
    records = [["# decoder", "recording", "sha256", "answer", "sha256"]]
    for n, decision in decisions.items():
        name, on, mod, *_ = devices[n]
        count = len(hits[n]) if on and mod.startswith("OOK_") else "-"
        inventory.append([n, name, mod, count, decision])
        if decision == "keep":
            refs.append(references(devices[n])[0])
        if decision == "keep" or n == CONTROL:
            for digest in sorted(hits[n])[:3]:
                path, answer = hits[n][digest]
                records.append([name, path, digest, path.with_suffix(".json"), answer])
    print(Counter(d.split(":")[0] for d in decisions.values()))
    return {file: "".join("\t".join(map(str, row)) + "\n" for row in data)
            for file, data in [("inventory5.tsv", inventory), ("refs5.tsv", refs),
                               ("records5.tsv", records)]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--output", type=Path, help="write to a new directory instead of verifying")
    args = parser.parse_args()
    files = snapshot(args.work.resolve())
    if args.output:
        args.output.mkdir()
    for file, contents in files.items():
        if args.output:
            (args.output / file).write_text(contents)
        elif (HERE / file).read_bytes() != contents.encode():
            parser.error(f"snapshot mismatch: {file}")
