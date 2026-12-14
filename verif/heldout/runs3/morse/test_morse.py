"""Run from the checkout with the pinned decoder (see REPORT.md)."""
import random
import string
import sys
from itertools import groupby
from pathlib import Path

HERE = Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
sys.path[:0] = [str(SW), str(SW / "tests")]

from mimic.asm import assemble
from mimic.sim import Sim
from sigrok import decode
from driver import CODE, MorseRx, MorseTx

SOURCE = (HERE / "morse.pio").read_text()
PROGRAMS = assemble(SOURCE)
KEY = 12
DOT = 64
CLOCK = 40_000_000


def messages():
    rng = random.Random(1677)
    for n in (4, 6, 8):
        name = "".join(rng.choices(string.ascii_lowercase, k=n))
        number = "".join(rng.choices(string.digits, k=5))
        yield f"{name} = {number}/{rng.randrange(10)} + k <END>"


def judge(wave, clock=CLOCK, divider=1):
    unit = DOT * divider / clock
    return decode(wave, clock, f"morse:data=0:timeunit={unit:.12f}", "morse=word", channels=1)


def capture(message, program=PROGRAMS["morse_tx"], divider=1, spi=False):
    sim = Sim(spi=spi)
    tx = MorseTx(sim.host, program, KEY, divider=divider)
    tx.send(message)
    # Capture through the last word and an idle interval with the host silent.
    sim.run((sum(width for _, width in expected_runs(message)) + 12) * DOT * divider)
    assert tx.idle()
    return sim.wave(KEY)


def expected_runs(message):
    """Part I §2 in dot units, independently of FIFO packing."""
    runs = []
    for word in ["<START>"] + message.upper().split():
        for char in ([word] if word in CODE else word):
            for element in CODE[char]:
                runs.extend([(1, 1 if element == "." else 3), (0, 1)])
            runs[-1] = (0, 3)
        runs[-1] = (0, 7)
    return runs


def check_timing(wave, message, divider=1):
    runs = [(level, len(list(group))) for level, group in groupby(wave)]
    dot = DOT * divider
    assert runs[0][0] == 0 and runs[-1][0] == 0 and runs[-1][1] >= 7 * dot
    assert runs[1:-1] == [(level, units * dot) for level, units in expected_runs(message)[:-1]]


def test_telegrams():
    for message in messages():
        wave = capture(message, spi=True)
        check_timing(wave, message)
        words = judge(wave)
        print(message, "->", words)
        assert words == ["START", *message.split()[:-1], "EOW"]


def test_wrong_programs():
    message = next(messages())
    expected = ["START", *message.split()[:-1], "EOW"]
    for old, new in [("jmp !y space", "jmp space"), ("jmp !y letter", "jmp letter")]:
        assert SOURCE.count(old) == 1
        wrong = assemble(SOURCE.replace(old, new))["morse_tx"]
        words = judge(capture(message, wrong, spi=True))
        print(new, "->", words)
        assert words and words != expected


def test_repertoire():
    message = ("""abcdefghijklmnopqrstuvwxyz 1234567890 É . , : ? ' - / ( ) " = + @ """
               "<UNDERSTOOD> <ERROR> <WAIT> <END>")
    wave = capture(message, divider=2)
    check_timing(wave, message, divider=2)
    words = judge(wave, divider=2)
    print("repertoire ->", words)
    assert words == ["START", string.ascii_lowercase, "1234567890", "é", ".", ",", ":", "?", "’",
                     "-", "/", "(", ")", "“ ”", "=", "+", "@", "UNDERSTOOD", "ERROR", "WAIT", "EOW"]

    # Also receive all signs on the other chip, including the eight-dot error.
    _, _, heard = receive(wave, divider=2)
    assert heard == "<START> " + message.upper() + " "


def receive(wave, divider=1, until=None):
    """Feed the recording to a second chip's input 4 after setup."""
    samples = iter(())
    station = Sim(pads=lambda: next(samples, 0) << 4)
    rx = MorseRx(station.host, PROGRAMS["morse_rx"], 4, divider=divider)
    tx = MorseTx(station.host, PROGRAMS["morse_tx"], KEY, divider=divider)
    samples = iter(wave)
    heard = ""
    for _ in range(0, len(wave), DOT * divider):
        station.run(DOT * divider)
        heard += rx.poll()
        if until and heard.endswith(until):
            break
    return station, tx, heard


def test_answer():
    # Part II §§1-2. Model a call at hand speed with a 1 kHz chip clock.
    clock = 1000
    call = "AB1 DE CD2 K"
    incoming = capture(call)
    check_timing(incoming, call)
    assert judge(incoming, clock) == ["START", "ab1", "de", "cd2", "k"]

    station, tx, heard = receive(incoming, until=" K ")
    assert heard == "<START> " + call + " "
    _, destination, de, caller, invitation = heard.split()
    assert (destination, de, invitation) == ("AB1", "DE", "K")
    reply = f"{caller} DE {destination} K"
    station.run(2 * DOT)  # RX signalled the space after five dots
    tx.send(reply)
    station.run(200 * DOT)
    wave = station.wave(KEY)
    check_timing(wave, reply)
    words = judge(wave, clock)
    print(heard, "->", words)
    assert words == ["START", "cd2", "de", "ab1", "k"]


if __name__ == "__main__":
    test_telegrams()
    test_wrong_programs()
    test_repertoire()
    test_answer()
