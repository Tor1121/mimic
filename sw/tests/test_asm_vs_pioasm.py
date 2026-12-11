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

from mimic.asm import KEYWORDS, AsmError, assemble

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


def _refusal(source):
    """What the assembler says when it refuses `source`; None if it takes it."""
    try:
        assemble(source)
    except AsmError as e:
        return str(e)
    return None


def test_the_assembler_s_own_words_are_refused_as_names():
    """docs/isa.md, "Some words cannot be names": none of the assembler's own
    words is taken as a label, as a `.define` name or as a program name, in
    small letters or capitals, and the message says why. An ordinary name in
    the same places is taken. pioasm refuses the same words in the same
    places (the next test)."""
    for word in sorted(KEYWORDS):
        for name in (word, word.upper(), word.capitalize()):
            for what, source in (("label", f".program t\n{name}:\n    jmp {name}\n"),
                                 ("symbol name", f".program t\n.define {name} 3\n    set x, {name}\n"),
                                 ("program name", f".program {name}\n    nop\n")):
                said = _refusal(source)
                assert said is not None, (what, name)
                if word == "public" and what == "symbol name":       # `.define public 3`: "public" is read as the
                    continue                                         # marker, and the message is about the 3
                want = f"'{name}' cannot be used as a {what}: it is one of the assembler's own words"
                assert want.lower() in said.lower(), said        # (the message may name the word in small letters)
    assert _refusal(".program t\nagain:\n    jmp again\n") is None
    assert _refusal(".program t\n.define again 3\n    set x, again\n") is None
    assert _refusal(".program again\n    nop\n") is None
    assert _refusal(".program 5\n    nop\n").endswith("expected a program name")   # a number is no name either


@pytest.mark.skipif(not PIOASM, reason="PIOASM not set")
def test_pioasm_refuses_the_same_words_everywhere(tmp_path):
    """The rule is the official assembler's: it refuses each of these words
    as a label, as a `.define` name and as a program name, in small letters
    and in capitals, and takes an ordinary name in each place."""
    def refused(text):
        src = tmp_path / "t.pio"
        src.write_text(text)
        return subprocess.run([PIOASM, "-o", "json", str(src)], capture_output=True, text=True).returncode != 0
    for word in sorted(KEYWORDS):
        for name in (word, word.upper()):
            assert refused(f".program t\n{name}:\n    jmp {name}\n"), name
            assert refused(f".program t\n.define {name} 3\n    set x, {name}\n"), name
            assert refused(f".program {name}\n    nop\n"), name
    assert not refused(".program t\nagain:\n    jmp again\n")
    assert not refused(".program t\n.define again 3\n    set x, again\n")
    assert not refused(".program again\n    nop\n")
