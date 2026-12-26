# SPDX-License-Identifier: Apache-2.0
"""The laptop's program against a pretended cable and a pretended window."""
import queue
import string

import pytest

import type_over_ethernet as pc
from test_bench_session import keys_to_text


class Cable:
    """Passes on every packet the chip would, except the lost ones."""
    def __init__(self, lost=()):
        self.sent, self.typed, self.lines, self.lost = 0, [], queue.Queue(), set(lost)

    def send(self, keys, mark=pc.MARK, port=pc.PORT):
        self.sent += 1
        if mark != pc.MARK or port != pc.PORT or self.sent in self.lost:
            return
        self.typed.append(keys)
        if keys == pc.UP and pc.report(0, pc.ENTER) in self.typed:
            self.lines.put(keys_to_text(self.typed).rstrip("\n"))
            self.typed = []


def fast(ether, states):
    pc.play(ether, states, wait=lambda t: None, clock=lambda: 0)


def test_every_character_comes_out_as_itself():
    text = string.ascii_letters + string.digits + "!@#$%^&*() ,.?"
    text += text[::-1] + "aaAAaA11!!1!  "
    assert keys_to_text(pc.strokes(text)) == text
    with pytest.raises(ValueError):
        pc.strokes("é")
    assert len(pc.KEYS) == 26 * 2 + 10 * 2 + 11 * 2 + 3         # every printing key, space, Enter and Tab
    assert len(set(pc.KEYS.values())) == len(pc.KEYS)


def test_a_state_twice_types_nothing_twice():
    states = pc.strokes("Hello, hello")
    twice = [s for s in states for _ in range(2)]
    assert keys_to_text(twice) == keys_to_text(states) == "Hello, hello"


def test_no_key_and_shift_change_together():
    """A computer may handle one before the other."""
    states = [pc.UP] + pc.strokes("aAbB1!") + [pc.UP]
    for a, b in zip(states, states[1:]):
        assert a[0] == b[0] or b[2] == 0


def test_the_pace():
    """Each state waits longer than the computer's interval, copy included."""
    now, sent = [0.0], []

    class Watch:
        def send(self, keys):
            sent.append((now[0], keys))
    pc.play(Watch(), pc.strokes("ab"), wait=lambda t: now.__setitem__(0, t), clock=lambda: 0.0)
    assert [k for _, k in sent[::2]] == [k for _, k in sent[1::2]] == pc.strokes("ab") + [pc.UP]
    first = [t for t, _ in sent[::2]]
    assert all(b - a > pc.INTERVAL + pc.SECOND for a, b in zip(first, first[1:]))


def test_no_key_stays_down_when_it_is_interrupted():
    sent = []

    class Watch:
        def send(self, keys):
            sent.append(keys)

    def stop(t):
        if len(sent) == 3:
            raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        pc.play(Watch(), pc.strokes("abc"), wait=stop)
    assert sent[-1] == pc.UP


@pytest.mark.parametrize("lost, right", [((), True), ((6, 9), True), ((7, 8), False)])
def test_count(lost, right, monkeypatch):
    """Packets 1 to 4 are the ones the chip must refuse. Then two for each state."""
    monkeypatch.setattr(pc.time, "sleep", lambda s: None)
    cable, said = Cable(lost), []
    assert pc.count(cable, 3, said.append, read=lambda: cable.lines.get(timeout=20), send=fast) is right
    assert said[-2 if right else -1].startswith("3 lines of 50 digits: %d right" % (3 if right else 2))


def test_talk():
    cable, said, counted = Cable(), [], []
    pc.talk(cable, ["Hi there\n", "\n", "naïve\n", "/count 7\n", "/count\n", "/quit\n", "never\n"], said.append,
            sleep=lambda s: None, send=fast, count=lambda e, n: counted.append(n))
    assert keys_to_text(cable.typed) == "Hi there" and counted == [7, 10]
    assert "no key" in said[2]
