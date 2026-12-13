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
