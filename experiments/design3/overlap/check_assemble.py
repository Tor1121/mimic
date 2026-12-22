# SPDX-License-Identifier: Apache-2.0
"""Compare unpatched programs and runtime instruction variants with pioasm."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from checked_udp import pages as checked_pages
from filtered import filtered_pages
from live48 import match_image, token_pairs
from mimic import isa
from retry import images
from reverse_stream import programs
from mimic.asm import assemble
from solo import image

HERE = Path(__file__).parent


def official(tool, source):
    result = subprocess.check_output([tool, "-o", "json", str(source)])
    return json.loads(result)["programs"]


def words(program):
    return [int(insn["hex"], 16) for insn in program["instructions"]]


def verify(tool):
    for name in ("usb48", "solo", "reverse", "reverse_stream", "retry", "filtered", "checked_udp"):
        path = HERE / (name + ".pio")
        prog = assemble(path.read_text())
        results = official(tool, path)
        assert set(prog) == {r["name"] for r in results}
        for r in results:
            p = prog[r["name"]]
            assert words(r) == p.instructions
            assert p.public == r["publicLabels"]
            assert (p.wrap, p.wrap_target) == (r["wrap"], r["wrapTarget"])
            print(p.name, len(p.instructions), "words")
    variants = set()
    for n in range(576, 581):  # all five remainder classes
        candidate, _ = image(n)
        variants.add((tuple(candidate), 3, True))
    for i in range(2048):
        target = token_pairs(*divmod(i, 16))
        variants.add((tuple(match_image(target)), 0, False))
    for p in checked_pages().values():
        variants.add((tuple(p.instructions), p.sideset_size, p.sideset_opt))
    for fmt in ("raw", "udp", "udp_repeat"):
        groups = [programs(fmt), images(fmt)]
        if fmt != "raw":
            groups.append(filtered_pages(fmt))
        for pages in groups:
            for p in pages.values():
                variants.add((tuple(p.instructions), p.sideset_size, p.sideset_opt))
    sources = []
    expected = {}
    for i, (code, size, opt) in enumerate(sorted(variants)):
        name = "variant_%d" % i
        expected[name] = list(code)
        sources.append(".program " + name)
        if size:
            sources.append(f".side_set {size - int(opt)}" + (" opt" if opt else ""))
        for word in code:
            # As in usb48.pio, the extension has no official mnemonic.
            text = isa.disassemble(word, size, opt)
            sources.append(".word 0x80a1" if text == "pull peek" else text)
    with TemporaryDirectory() as tmp:
        trial = Path(tmp) / "variants.pio"
        trial.write_text("\n".join(sources) + "\n")
        actual = {r["name"]: words(r) for r in official(tool, trial)}
        assert actual == expected
    print(len(variants), "distinct runtime images round trip through the external assembler.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pioasm", nargs="?", default="pioasm")
    verify(parser.parse_args().pioasm)
