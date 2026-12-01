"""Check the Mimic assembler word-for-word against the official pioasm.

Every .pio file under the pico-examples tree is assembled by both tools; the
instruction words, wrap points, origin, side-set configuration and public
symbols must be identical.

Needs:  PIOASM=<path to pioasm binary>   PIO_EXAMPLES=<dir with .pio files>
(tools/setup_env.sh builds pioasm and fetches the examples). Skipped if absent.
"""
import json
import os
import pathlib
import subprocess

import pytest

from mimic.asm import assemble

PIOASM = os.environ.get("PIOASM")
EXAMPLES = os.environ.get("PIO_EXAMPLES")
HERE = pathlib.Path(__file__).resolve().parent
LOCAL = sorted((HERE.parent / "examples").glob("*.pio"))


def _files():
    files = list(LOCAL)
    if EXAMPLES:
        files += sorted(pathlib.Path(EXAMPLES).rglob("*.pio"))
    return files


@pytest.mark.skipif(not PIOASM, reason="PIOASM not set")
@pytest.mark.parametrize("path", _files(), ids=lambda p: p.stem)
def test_matches_pioasm(path):
    ref = json.loads(subprocess.run([PIOASM, "-o", "json", str(path)], check=True,
                                    capture_output=True, text=True).stdout)
    ours = assemble(path.read_text())
    assert list(ours) == [p["name"] for p in ref["programs"]]
    for rp in ref["programs"]:
        op = ours[rp["name"]]
        ref_words = [int(i["hex"], 16) for i in rp["instructions"]]
        assert op.instructions == ref_words, rp["name"]
        assert op.wrap_target == rp["wrapTarget"]
        assert op.wrap == rp["wrap"]
        assert op.origin == rp["origin"]
        ss = rp["sideset"] or {"size": 0, "optional": False, "pindirs": False}
        assert (op.sideset_size, op.sideset_opt, op.sideset_pindirs) == \
               (ss["size"], ss["optional"], ss["pindirs"])
        ref_public = dict(ref["publicSymbols"])
        ref_public.update(rp["publicSymbols"])
        ref_public.update(rp["publicLabels"])
        assert op.public == ref_public
