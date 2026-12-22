"""Link an archived cable trial to the two-feature circuit, without access to the board."""
from hashlib import sha256
import argparse
import json
import re

if __package__:
    from .stage import HERE, spec, git, check
else:
    from stage import HERE, spec, git, check

TRIAL = "flow/fpga/de10_standard/witness/2026-12-21-trial-ethernet-fast-clock.txt"
SCRIPTS = {"board48.py", "ping48.py", "pace48.py"}


def record():
    return git("show", spec()["base"] + ":" + TRIAL).decode()


def read():
    return json.loads((HERE / "cable.json").read_bytes())


def fingerprints(text):
    fields = [s for s in text.splitlines() if s.startswith("sha256 ")]
    entries = dict()
    for line in fields:
        m = re.fullmatch(r"sha256 ([a-f0-9]{16}) ((?:mimic/(?:drivers/)?)?\w+\.py)", line)
        if not m or m[2] in entries:
            raise ValueError("Unexpected or repeated filename")
        entries[m[2]] = m[1]
    if len(entries) != 13:
        raise ValueError("Wrong file count")
    return entries


def counts(text):
    rows = re.findall(r"^\s*Пакетов: отправлено = (\d+), получено = (\d+), потеряно = (\d+)\s*$", text, re.M)
    return [tuple(map(int, row)) for row in rows]


def check_blob(name, raw, digest):
    if b"\r" in raw or not raw.endswith(b"\n") or sha256(raw.replace(b"\n", b"\r\n")).hexdigest()[:16] != digest:
        raise ValueError(f"File on the board did not match {name}")
    return dict(printed=digest, length=len(raw), sha256=sha256(raw).hexdigest())


def path(name):
    if name in SCRIPTS:
        return "experiments/design2/board/" + name
    return "sw/" + (name if name.startswith("mimic/") else "board/" + name)


def verify(receipt):
    text = record()
    s = spec()
    if (receipt["src"] != s["src"] or receipt["revision"] != s["board"]
            or receipt["log_sha256"] != sha256(text.encode()).hexdigest()
            or receipt["log_revision"] != s["base"]
            or f'commit {s["board"][:8]}, src/ tree {s["src"][:8]}' not in text):
        raise ValueError("Different source or log")
    if (receipt["rounds"] != [list(t) for t in counts(text)] or
            not all(s in text.splitlines() for s in ("MRX_CLOCK 2", "store listening, MRX_CLOCK 2"))):
        raise ValueError("Different mode or result")
    expected = fingerprints(text)
    files = receipt["files"]
    if {k: v["printed"] for k, v in files.items()} != expected or not SCRIPTS <= files.keys():
        raise ValueError("Different set of fingerprints")
    for name, info in files.items():
        if info["length"] <= 0 or not re.fullmatch("[a-f0-9]{64}", info["sha256"]):
            raise ValueError("Missing hash or length")


def collect():
    """Run after stage.py, with both commits available."""
    s = spec()
    for t in (s["board"], s["tree"]):
        check(git("rev-parse", t + ":src"), s["src"])
    text = record()
    files = {}
    for name, short in fingerprints(text).items():
        blob = git("show", s["board"] + ":" + path(name))
        files[name] = check_blob(name, blob, short)
        if name not in SCRIPTS and blob != git("show", s["tree"] + ":" + path(name)):
            raise ValueError(f"Different driver in the candidate: {name}")
    receipt = dict(revision=s["board"], src=s["src"], log_revision=s["base"],
                   log_sha256=sha256(text.encode()).hexdigest(), files=files,
                   rounds=[list(row) for row in counts(text)])
    verify(receipt)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", action="store_true", help="read the board and staged source files")
    if parser.parse_args().collect:
        print(json.dumps(collect(), indent=2, sort_keys=True))
    else:
        verify(read())
        print("Trace, source ID, fingerprints and ping counts match the saved receipt.")
