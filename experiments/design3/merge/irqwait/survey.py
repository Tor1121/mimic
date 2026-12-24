# SPDX-License-Identifier: Apache-2.0
"""Enumerate IRQ WAIT words that can actually assert side-set.

Supply the two complete source tarballs at the pinned revisions.
Never executes code from either archive. --review reports additional
lexical hits to inspect, including prose and constructed instructions.
"""
import argparse
import ast
from collections import Counter
import gzip
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
LAB = HERE.parents[1]
sys.path.insert(0, str(ROOT / "sw"))
from mimic.asm import assemble, AsmError
from mimic.program import Program

PINS = {
    "examples": ("0d62f75bafc2c8120d3276c3343d1a9195e909e9",
                 "5bfe328b43ea185a86603c79a4a4b4bd93ef81f5e05b56366894636f90d01944"),
    "sdk": ("079c6f39023649b154152db30f1d781e884879bc",
            "626ef3c5b364080eb3989e33d5b21f7af694e6c226c3e2154547ad447e9fe6d2")
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def archive(path, name):
    revision, digest = PINS[name]
    data = path.read_bytes()
    require(sha256(data).hexdigest() == digest, "Different archive " + name)
    with tarfile.open(fileobj=BytesIO(gzip.decompress(data)), mode="r:") as tar:
        for entry in tar:
            root, _, rel = entry.name.partition("/")
            require(root.endswith("-" + revision), "Wrong revision " + root)
            if entry.isfile():
                yield rel, tar.extractfile(entry).read()


def local():
    # Include held-out runs/ even if a default recursive grep skips it.
    skips = {".git", "node_modules", "__pycache__", ".pytest_cache", "sim_build", "obj_dir"}
    for directory, dirs, files in os.walk(ROOT):
        folder = Path(directory)
        dirs[:] = sorted(d for d in dirs if d not in skips and folder / d != HERE)
        for name in sorted(files):
            path = folder / name
            if path.is_file() and not path.is_symlink():
                yield str(path.relative_to(ROOT)), path.read_bytes()


def wait(word):
    # IRQ opcode, argument [7:5] = 001. Keep relative and all flag indices.
    return (word & 0xe0e0) == 0xc020


def side(word, size, optional):
    bits = size - int(optional)
    if bits <= 0 or (optional and not word & 0x1000):
        return None
    return (word >> (13 - size)) & ((1 << bits) - 1)


class Inventory:
    def __init__(self):
        self.data = Counter()
        self.words = []
        self.files = set()

    def add(self, path, name, words, size, optional, dirs):
        self.files.add(path)
        self.data["programs"] += 1
        self.data["instructions"] += len(words)
        self.data["side_programs"] += int(size > optional)
        found = active = False
        for pc, word in enumerate(words):
            require(0 <= word <= 65535, f"Not a word in {path}")
            if not wait(word):
                continue
            found = True
            value = side(word, size, optional)
            active |= value is not None
            self.words.append(dict(path=path, program=name, pc=pc, word=f"{word:04x}",
                                   bits=size-int(optional), optional=bool(optional),
                                   dirs=bool(dirs), side=value))
            self.data["active_waits"] += int(value is not None)
        self.data["wait_programs"] += int(found)
        self.data["active_programs"] += int(active)

    def built(self, path, prog):
        self.add(path, prog.name, prog.instructions, prog.sideset_size,
                 prog.sideset_opt, prog.sideset_pindirs)

    def result(self):
        return dict(files=len(self.files), **self.data, wait_count=len(self.words),
                    waits=sorted(self.words, key=lambda h:(h["path"], h["program"], h["pc"])))


def decode(tmp, inv, path, content):
    tmp.write_bytes(content)
    run = subprocess.run([os.environ["PIOASM"], "-v", "0", "-o", "json", tmp],
                         capture_output=True)
    if run.returncode != 0 and b"PIO version 1 is required" in run.stderr:
        run = subprocess.run([os.environ["PIOASM"], "-v", "1", "-o", "json", tmp],
                             capture_output=True)
        inv.data["v1_retry_files"] += 1
    require(run.returncode == 0, f"{path} {run.stderr[:180]!r}")
    programs = json.loads(run.stdout)["programs"]
    try:
        check = assemble(content.decode())
    except AsmError:
        check = None
    if check is not None:
        require(list(check) == [p["name"] for p in programs], "Different names " + path)
        inv.data["double_checked_files"] += 1
    for p in programs:
        words = [int(w["hex"], 16) for w in p["instructions"]]
        for i, word in enumerate(words):
            # SDK PIO v1 syntax-test output marks WAIT GPIO 40 and 47
            # with bit 16. Both are WAITs even before normalization.
            if word >> 16:
                require(path == "tools/pioasm/test/amethyst.pio" and word in (0x12088, 0x1200f),
                        f"Unexpected SDK extension {word:x} in {path}")
                inv.data["marked_wait_gpio"] += 1
                words[i] = word & 65535
        config = p.get("sideset") or {}
        size, opt, dirs = [config.get(k, 0) for k in ("size", "optional", "pindirs")]
        name = p["name"]
        if check is not None:
            ref = check[name]
            require((words, size, opt, dirs) == (ref.instructions, ref.sideset_size,
                    ref.sideset_opt, ref.sideset_pindirs), "Different assembly " + path)
        inv.add(path, name, words, size, opt, dirs)


def controls(tmp):
    inv = Inventory()
    decode(tmp, inv, "controls", b"""
.program controls
.side_set 1 opt
.define flag 4
start: irq wait flag rel side 0
    irq wait 2
    .word 0xd824
    wait 1 irq 4 side 1
    irq nowait 4 side 1
    irq set 4 side 1
    irq 4 side 1
    irq clear 4 side 1
    jmp start
""")
    got = [(h["pc"], h["word"], h["side"]) for h in inv.words]
    require(got == [(0, "d034", 0), (1, "c022", None), (2, "d824", 1)], "Decode controls")
    demo = Inventory()
    decode(tmp, demo, "demo", (HERE / "shared.pio").read_bytes())
    require(len(demo.words) == 1 and demo.words[0]["pc"] == 4 and demo.words[0]["side"] == 1,
            "Missing positive control")


# Auxiliary review only. Mnemonics, aliases in helpers and literal words in
# code or docs. Review these separately from assembled PIO and board images.
HEX = re.compile(rb"(?i)\b(?:0x0*|16'h)([cd][0-9a-f][23][0-9a-f])(?:u?l?)\b")
MNEMONIC = re.compile(rb"(?i)\birq[\s_,(]+(?:wait|block)\b|\bpio_(?:encode_)?irq_wait\b"
                      rb"|\bencode_irq\s*\(\s*[^,\n]+,\s*(?!0\b|False\b)\S"
                      rb"|\b(?:OP_IRQ|pio_instr_bits_irq)\b")
DECIMAL = re.compile(rb"(?<![\w.])([45][0-9]{4})(?![\w.])")


def review(path, content):
    if b"\0" in content:
        return
    words = HEX.finditer(content) if b"0x" in content.lower() or b"16'h" in content else ()
    hits = list(words)
    if b"0b" in content.lower() or b"16'b" in content:
        hits.extend(re.finditer(rb"(?i)\b(?:0b|16'b)110[01]{5}001[01]{5}\b", content))
    if b"irq" in content.lower():
        hits.extend(MNEMONIC.finditer(content))
    # Decimal encodings are particularly ambiguous in generic datasets.
    if path.endswith((".c", ".h", ".hpp", ".cpp", ".py", ".js", ".cjs", ".md", ".adoc")):
        hits.extend(m for m in DECIMAL.finditer(content) if wait(int(m[1])))
    for m in sorted(hits, key=lambda m:m.start()):
        line = content.count(b"\n", 0, m.start()) + 1
        print(f"{path}:{line} {m[0][:55].decode('utf8', 'replace')}", file=sys.stderr)


def embedded(path, content, images, inline):
    if not path.endswith(".py") or not (b".program" in content or path.startswith("sw/board/")):
        return
    root = ast.parse(content, filename=path)
    for node in ast.walk(root):
        if (path.startswith("sw/board/") and isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name) and node.func.id == "Program"):
            # Read literal generated board images, never import any board module.
            try:
                args = [ast.literal_eval(a) for a in node.args]
                kw = {k.arg: ast.literal_eval(k.value) for k in node.keywords}
            except ValueError:
                images.data["nonliteral"] += 1
                continue
            images.built(path, Program(*args, **kw))
        if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                and re.search(r"(?im)^\s*\.program\s+", node.value)):
            try:
                programs = assemble(node.value)
            except AsmError:
                inline.data["unassembled_fragments"] += 1
                continue
            for program in programs.values():
                inline.built(path, program)


def survey(args):
    groups = {key: Inventory() for key in ("examples", "sdk", "repo", "board", "strings")}
    with TemporaryDirectory() as directory:
        tmp = Path(directory) / "file.pio"
        controls(tmp)
        for key, path in (("examples", args.examples), ("sdk", args.sdk), ("repo", None)):
            files = local() if path is None else archive(path, key)
            inv = groups[key]
            for name, content in files:
                if name.endswith(".pio"):
                    if key == "examples" and name.startswith("pio/"):
                        if os.environ.get("PIO_EXAMPLES"):
                            installed = Path(os.environ["PIO_EXAMPLES"]) / name[4:]
                            require(installed.read_bytes() == content, "Different " + name)
                        inv.data["in_pio_subtree"] += 1
                    decode(tmp, inv, name, content)
                if key == "repo":
                    embedded(name, content, groups["board"], groups["strings"])
                if args.review:
                    review(key + "/" + name, content)
    return {key: inv.result() for key, inv in groups.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("examples", type=Path)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("--review", action="store_true", help="also list source and documentation leads")
    print(json.dumps(survey(parser.parse_args()), indent=2))
