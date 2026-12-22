# SPDX-License-Identifier: Apache-2.0
"""Separate GPIO launch quantisation from timing after the first edge."""
from reverse_bench import Bench
from traffic import Traffic


def capture(idle):
    traffic = Traffic("both")

    def load(host):
        port = traffic.load(host)
        host.bus.idle(idle)
        return port

    bench = Bench(load, offer_words=None)
    sender = bench.sim.model.sm[3]
    phase = sender.div_cnt, sender.div_frac
    bench.run(traffic)
    return phase, traffic.check(bench.finish())


def test_divider_phase():
    # Two ticks of the 2.5 divider occupy five system clocks. Vary
    # nothing but the number of clocks between restart and GO.
    samples = [capture(i) for i in range(6)]
    assert len({phase for phase, obs in samples}) == 5
    assert samples[0] == samples[-1]
    ref = samples[0][1]
    start, end = ref.tx_span
    assert (start, end) == (24, 4272)
    print("Delay, divider (counter, fraction), TX drive interval")
    for i, (phase, obs) in enumerate(samples):
        a, b = obs.tx_span
        print(i, phase, obs.tx_span)
        assert b-a == end-start
        assert obs.eth_wire[a:b] == ref.eth_wire[start:end]
        assert obs.usb_wire == ref.usb_wire and obs.timings == ref.timings
        assert obs.received == ref.received and obs.overlap == ref.overlap == 476
    # GO on sample 12 reaches the machine on sample 14. The wait
    # resolves on the next 2.5-divider tick (14, 15 or 16). Another
    # five clocks to the mark and three to the observed enable.
    assert [obs.tx_span[0] for _, obs in samples] == [24, 23, 22, 23, 22, 24]
    # Fast SPI final SCK rise before edge 0. The receiver pulses WE
    # on edge 2 and CTRL restarts the divider on edge 3. Air starts
    # after edge 40. In the direct case 24 clocks follow the restart.
    phase_difference = (40-3-24) % 5
    assert samples[phase_difference][1].tx_span == (23, 4271)
