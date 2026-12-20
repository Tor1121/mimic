"""Enumerate every controller pause up to repetition, one high or low at a time."""
from typing import NamedTuple

if __package__:
    from .steps import OPS
else:
    from steps import OPS


class State(NamedTuple):
    pc: int = 0
    x: int = 0
    y: int = 0
    wait: int = 0
    enabled: bool = False
    bit: int = -1
    taken: int = 0
    shifted: int = 0
    pushes: int = 0
    pulls: int = 0


def step(state, rises, high, cs=False):
    pc, x, y, wait, enabled, bit, taken, shifted, pushes, pulls = state
    assert 0 <= pc < len(OPS)
    assert 0 <= taken - 32 * pushes <= 32
    assert 0 <= shifted - 32 * pulls <= 32
    assert shifted - 32 * pulls < 32 or pulls == 4
    assert 0 <= pushes <= 4 and 0 <= pulls <= 4 and wait <= 16
    cond, a, b, action = OPS[pc]
    tests = {"": 0, "cs": cs, "sck": high, "x": x, "y": y,
                 "available": shifted < 32 * (pulls + 1), "different": x != y}
    dest = b if tests[cond] else a
    if dest < 0:
        assert not action
        if wait < 16:
            return state._replace(wait=wait + 1)
        dest = 16
    if action == "start":
        enabled = True
        x = 31
    elif action == "drive":
        assert 32 * pulls <= shifted < 32 * (pulls + 1)
        bit = shifted
    elif action == "sample":
        # The controller can change MOSI while SCK is low.
        assert high and not cs and taken + 1 == rises
        assert 32 * pushes <= taken < 32 * (pushes + 1)
        taken += 1
    elif action == "shift":
        assert shifted + 1 == taken
        assert 32 * pulls <= shifted < 32 * (pulls + 1)
        shifted += 1
        if shifted == 32 * (pulls + 1) and pulls < 4:
            pulls += 1
    elif action == "push":
        assert pushes < 4 and taken == 32 * (pushes + 1)
        pushes += 1
    elif action == "ones":
        y = -1
    elif action == "dec_x":
        x -= 1
    elif action == "dec_y":
        y -= 1
    elif action == "last":
        assert taken == 160
        enabled = False
        x = 1
    elif action == "release":
        enabled = False
    elif action in ("x2", "x31"):
        x = int(action[1:])
    elif action in ("y0", "y1", "y2"):
        y = int(action[1:])
    else:
        assert not action
    return State(dest, x, y, 0, enabled, bit, taken, shifted, pushes, pulls)


def stretch(states, rises, high, clocks, check_after=None):
    """All end states after at least this many clocks, including arbitrarily long waits."""
    def check(s):
        if rises < 160:
            if not s.enabled or s.bit != rises:
                raise Late(rises, s)
        else:
            assert not s.enabled

    for age in range(clocks):
        if check_after is not None and age >= check_after:
            for s in states:
                check(s)
        states = {step(s, rises, high) for s in states}
    todo = list(states)
    while todo:
        s = todo.pop()
        if check_after is not None:
            check(s)
        t = step(s, rises, high)
        if t not in states:
            states.add(t)
            todo.append(t)
    return states


class Late(Exception):
    """The outgoing bit has too little setup time."""


def release(state, rises):
    """Select high, clock low. Include the instruction that releases the output."""
    for elapsed in range(1, 41):
        previous = state.pc
        state = step(state, rises, False, True)
        if previous in (23, 24):
            assert previous == (23 if rises == 161 else 24)
            assert not state.enabled
            assert state.taken == state.shifted == min(160, rises)
            assert state.pulls == state.pushes == min(4, rises // 32)
            return elapsed
    raise AssertionError(state)


def run(half=8, lead=3, first=12):
    # Just before the first selected clock. The initial X, Y and old
    # pad value are overwritten before use. The first word is in OSR.
    states = {State()}
    longest = 0
    transitions = 0
    releases = 0
    times = set()
    for n in range(161):
        low = half if n else first
        ends = stretch(states, n, False, low, low - lead)
        # Select can rise on the falling edge or any time afterwards.
        # No more than 160 bits are allowed. Exercise bit 161 as well.
        stops = set(states) if n else set()
        for _ in range(low):
            stops.update(step(s, n, False) for s in list(stops))
        stops.update(ends)
        for s in stops:
            t = release(s, n)
            times.add(t)
            longest = max(longest, t)
        releases += len(stops)
        states = stretch(ends, n + 1, True, half)
        transitions += len(ends) + len(states)
        if n == 160:
            assert all(s.pc == 23 and not s.enabled for s in states)
            for s in states:
                release(s, n + 1)
                releases += 1
    return dict(half=half, lead=lead, select=first, states=transitions, releases=releases,
                earliest=min(times), latest=longest)


if __name__ == "__main__":
    for half in (10, 9, 8, 7, 6):
        try:
            print(run(half))
        except Late as bad:
            print("Insufficient margin", half, bad)
