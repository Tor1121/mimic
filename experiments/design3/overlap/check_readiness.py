# SPDX-License-Identifier: Apache-2.0
"""Exercise the assumptions of the conditional publication calculation."""
from mimic import peers_usb as usb
from readiness import backlog, budget


def test_program_budget():
    result = budget()
    # The manual path arguments in READINESS.md apply to this exact
    # image. Recheck them if any instruction or page position changes.
    assert result["program_sha256"] == "12e8819204dad2670ba66a47c5a92287cc373a463b4ceeeebb447a4c4690e569"
    assert result["after_fcs"] == 7439
    assert result["ready_by"] == 10439
    assert result["margin"] == 1561


def test_poll_phase():
    result = budget()
    first, costs = result["first"], result["between_pulls"]
    assert result["minimum"]["spacing"] == 117
    for spacing in range(116, 155):
        record = backlog((first, costs), spacing)
        # Check each local maximum independently with a polling machine.
        # If already waiting, the first word takes three to eight ticks.
        # The first page might instead begin at that word's arrival.
        delays = [max(first, 8)]
        for cost in costs:
            status = delays[-1]+cost-3
            # Earliest arrival maximises the delay before the first poll.
            # After that, six consecutive arrivals cover every later phase.
            wait = max(spacing, status)
            arrivals = [spacing, *range(wait, wait+6)]
            removed = []
            for arrived in arrivals:
                poll = status
                while poll < arrived:
                    poll += 6
                removed.append(poll+3-arrived)
            delays.append(max(removed))
        assert delays == record["removal_lags"]
        assert (max(delays) < 4*spacing) == (spacing >= 117)


def test_stuffing_bound():
    for pid in ("DATA0", "DATA1"):
        # Allow every 80-bit continuation, even an incorrect CRC.
        states = {(0, 0)}
        for bit in usb.SYNC + usb.pid_bits(pid) + [None]*80:
            updated = set()
            for n, count in states:
                for b in ([0, 1] if bit is None else [bit]):
                    run = n+1 if b else 0
                    updated.add((run % 6, count + (run == 6)))
            states = updated
        assert max(count for run, count in states) == 13
        assert {(96+count+16)//16 for run, count in states} == {7}
