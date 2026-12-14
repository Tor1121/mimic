"""The questions of verif/silicon/pio_reserved.py, on the model.

That script asks a real RP2040 what three reserved instruction words do
and prints, beside each answer, what Mimic's model does and what a word
that does nothing would give. Here the same words run on the model, and
the two numbers the script prints for each question must be the ones found
here: the script cannot be run in a test, so this is what keeps its
"mimic" column true.
"""
import pathlib
import re

import pytest

from util import Bench, start

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / "verif" / "silicon" / "pio_reserved.py"
PRINTOUT = SCRIPT.with_name("pio_reserved-2026-12-13.txt")       # what a real RP2040 answered
NO_WORD = 0xDEADDEAD

RIGHT = dict(in_shift=(True, False, 32))
# name: (the program with the reserved word, the same with `nop` in its place, words for TX, settings)
QUESTIONS = {
    "G": (" mov isr, ~null\n {w}\n push\n", 0x4081, (), RIGHT),
    "G'": (" {w}\n", 0x4081, (), dict(in_shift=(True, True, 1))),
    "H": (" set x, 21\n {w}\n mov isr, x\n push\n", 0xA024, (), {}),
    "H'": (" set x, 21\n {w}\n mov isr, x\n push\n", 0xA02C, (), {}),
    "I": (" pull\n out y, 8\n {w}\n mov isr, osr\n push\n", 0xA0FB, (0x12345678,), dict(out_shift=(True, False, 32))),
    "I'": (" set x, 21\n pull\n {w}\n mov isr, osr\n push\n", 0xA0F9, (0x12345678,), dict(out_shift=(True, False, 32))),
}


def answer(body, tx, cfg):
    b = Bench()
    start(b, ".program t\n" + body + "done:\n jmp done\n", tx=tx, **cfg)
    b.run(60)
    return b.host.get(0) if b.host.rx_level(0) else NO_WORD


def printed():
    """name: (mimic, no-op) as the script's report() lines give them."""
    text = SCRIPT.read_text().replace("NO_WORD)", hex(NO_WORD) + ")").replace("NO_WORD,", hex(NO_WORD) + ",")
    rows = re.findall(r'^report\("([^"]+)", run\([^)]*\), (0x[0-9A-Fa-f]+), (0x[0-9A-Fa-f]+),', text, re.M)
    return {name: (int(m, 16), int(n, 16)) for name, m, n in rows}


def test_the_script_asks_every_question_here_and_no_other():
    assert sorted(printed()) == sorted(QUESTIONS)


@pytest.mark.parametrize("name", list(QUESTIONS))
def test_the_model_s_answer_is_the_one_the_script_prints(name):
    body, word, tx, cfg = QUESTIONS[name]
    assert answer(body.format(w=".word 0x%04x" % word), tx, cfg) == printed()[name][0]


@pytest.mark.parametrize("name", list(QUESTIONS))
def test_a_word_that_does_nothing_gives_the_other_number(name):
    body, word, tx, cfg = QUESTIONS[name]
    assert answer(body.format(w="nop"), tx, cfg) == printed()[name][1]


@pytest.mark.parametrize("name", list(QUESTIONS))
def test_the_two_numbers_differ_so_the_pico_s_answer_decides(name):
    mimic, nothing = printed()[name]
    assert mimic != nothing


def test_the_words_in_the_script_are_the_words_here():
    text = SCRIPT.read_text()
    assert sorted(int(w, 16) for w in re.findall(r"word\((0x[0-9A-Fa-f]+)\)", text)) == \
        sorted(word for _, word, _, _ in QUESTIONS.values())


# ---- what the Pico said (December 13, 2026) -------------------------------

def measured():
    """name: (got, mimic, no-op, verdict) from the Pico's printout."""
    rows = re.findall(r"^(\S+)\s+got (0x[0-9a-f]+)\s+mimic (0x[0-9a-f]+)\s+no-op (0x[0-9a-f]+)\s+(as mimic|as a no-op|NEITHER)",
                      PRINTOUT.read_text(), re.M)
    return {name: (int(g, 16), int(m, 16), int(n, 16), verdict) for name, g, m, n, verdict in rows}


def test_the_printout_is_of_this_script():
    got = measured()
    assert sorted(got) == sorted(QUESTIONS)
    for name, (_, mimic, nothing, _) in got.items():
        assert (mimic, nothing) == printed()[name], name


@pytest.mark.parametrize("name", ["G", "G'", "H", "H'"])
def test_in_and_mov_with_source_4_are_as_on_an_rp2040(name):
    body, word, tx, cfg = QUESTIONS[name]
    got, _, nothing, verdict = measured()[name]
    assert verdict == "as mimic" and got != nothing
    assert answer(body.format(w=".word 0x%04x" % word), tx, cfg) == got


def reverse_and_invert(value):
    return int("{:032b}".format(value)[::-1], 2) ^ 0xFFFFFFFF


@pytest.mark.parametrize("name,source", [("I", 0), ("I'", 21)])
def test_mov_with_operation_3_is_not_as_on_an_rp2040(name, source):
    """The one known difference. An RP2040 does both of MOV's operations at
    once; Mimic moves the source unchanged. docs/isa.md says so. If the chip
    is ever changed to follow the silicon, this is the test that fails, and
    its last line is the one to turn round."""
    body, word, tx, cfg = QUESTIONS[name]
    got, _, nothing, verdict = measured()[name]
    assert verdict == "NEITHER" and got != nothing
    assert got == reverse_and_invert(source)                     # the silicon's rule
    ours = answer(body.format(w=".word 0x%04x" % word), tx, cfg)
    assert ours == source                                        # ours: the source, unchanged
    assert ours != got


def test_the_instruction_page_gives_the_pico_s_answer():
    page = (SCRIPT.parents[2] / "docs" / "isa.md").read_text()
    assert "`0x%08x`" % measured()["I'"][0] in page
