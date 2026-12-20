"""Exercise every start phase of the two 12-clock timing marks."""
from mimic.sim import Sim
from paced import Paced48
from send import bursts, decode


def test_start_at_any_clock():
    offsets = []
    for delta in range(24):
        sim = Sim()
        tx = Paced48(sim.host, 4, pulse_ticks=None)
        start = len(sim.out)
        sim.run(delta)
        body = bytes(range(60))
        tx.send(body)
        end = len(sim.out)
        sim.run(3100)
        (at, values), = bursts(sim, start)
        assert decode(values) == body and tx.sent()
        offsets.append((end - start, at + 2 - start))
    # Every launch phase occurred. In all 24 cases the first preamble bit
    # followed the same mark. Its position is independent of host alignment.
    assert {a % 24 for a, _ in offsets} == set(range(24))
    assert len({b % 24 for _, b in offsets}) == 1
    assert len({b for _, b in offsets}) == 2


def test_heartbeat_and_command_at_the_same_time():
    pulses = 0
    for delta in range(48):
        sim = Sim()
        tx = Paced48(sim.host, 4, pulse_ticks=240)
        start = len(sim.out)
        sim.run(delta)
        body = bytes(60)
        tx.send(body)
        sim.run(3100)
        seen = list(bursts(sim, start))
        # At most one pulse is due before this command.
        assert 1 <= len(seen) <= 2
        if len(seen) == 2:
            pulses += 1
            assert seen[0][1] == [1] * 5
        assert decode(seen[-1][1]) == body
        assert tx.sent()
    assert 0 < pulses < 48
