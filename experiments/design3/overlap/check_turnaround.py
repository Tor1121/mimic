# SPDX-License-Identifier: Apache-2.0
"""Check the optional matcher by assembling the source in its new order."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

from check_assemble import official, words
from live48 import match_image, token_pairs
from mimic.asm import assemble
from turnaround import GATE
from usb_margins import ack_samples, summary, token_samples


HERE = Path(__file__).parent


def variants():
    base = (HERE / "usb48.pio").read_text().split(".program in_reply")[0]
    base = base.replace("    wait 1 pin 0\n    set x, 14",
                        "    set x, 14\n    wait 0 gpio 16\n    wait 1 pin 0")
    base = base.replace("    set x, 14\nbody:", "    set x, 14 [1]\nbody:")
    base = base.replace("    irq wait 0", "    irq 0")
    done = set()
    for n in range(2048):
        target = token_pairs(*divmod(n, 16))
        tail = tuple(target[32:])
        if tail in done:
            continue
        done.add(tail)
        suffix = sum(pair << (2*k) for k, pair in enumerate(tail))
        text = base.replace("set x, 1  ", f"set x, {1+len(tail)}  ")
        text = text.replace("in null, 28 ", f"in null, {28-2*len(tail)} ")
        text = text.replace("set y, 0 ", f"set y, {suffix} ")
        yield target, text


def test_assembly():
    for target, text in variants():
        program = assemble(text)["in_match"]
        assert (program.wrap_target, program.wrap) == (1, 29)
        assert program.instructions == match_image(target, prefetch=True)
        samples = token_samples(target)
        assert samples == [4*i+(1 if i < 16 or i == len(samples)-1 else 2)
                           for i in range(len(target)+3)]


def test_timing():
    limits = summary()
    assert limits["counts"] == {0: 1858, 1: 185, 2: 5}
    assert min(min(v.values()) for v in limits["token"].values()) > .3319
    assert min(limits["ack"].values()) > .7679
    assert ack_samples() == [4*i+2 for i in range(16)] + [65, 69, 74]
    assert limits["release"] == dict(after_nak=7, after_silence=73,
                                     after_ack_k=[73, 74], last_ack_k=[65, 66, 67, 68])


def external(pioasm):
    [program] = official(pioasm, HERE / "turnaround.pio")
    assert words(program) == GATE.instructions and program["publicLabels"] == GATE.public
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "prefetch.pio"
        for n, (target, text) in enumerate(variants(), 1):
            path.write_text(text)
            [program] = official(pioasm, path)
            assert (program["wrapTarget"], program["wrap"]) == (1, 29)
            assert words(program) == match_image(target, prefetch=True)
    print(n, "distinct token programs and one ACK gate matched pioasm")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("pioasm", nargs="?", default="pioasm")
    external(parser.parse_args().pioasm)
