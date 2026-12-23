"""Count distinct, numbered control requests from the bench host."""
from pathlib import Path


def test_probe_counter(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "board"))
    from keyboard_compare import Probes

    p = Probes(4)
    tag = bytes.fromhex("81 06 00 22 00 00")
    for request in (tag + b"\xff\0", tag + b"\x04\x01", b"\0" * 8,
                    tag + b"\x01\x01", tag + b"\x01\x01", tag + b"\0\x01"):
        p.record(request)
    assert p.missing() == [2, 3]
    assert p.duplicates == 1


def test_both_keyboard_trials(monkeypatch):
    """Run the actual two-pass loop with a simulated host and a shortened timer."""
    import sys
    from types import SimpleNamespace
    from mimic import peers_usb as usb, regs
    from mimic.drivers.usb_keyboard import REPORT
    from mimic.sim import Sim
    from usb_split import ADDR, Cable, enumerate_all

    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "board"))
    import keyboard_compare as bench

    cable = Cable(0)
    sim = Sim(pads=lambda: cable.sample(sim.model.pads_oe, sim.model.pads_out))
    monkeypatch.setitem(sys.modules, "pico_fpga", SimpleNamespace(connect=lambda clk_hz: sim.host))
    monkeypatch.setattr("builtins.input", lambda prompt: None)
    messages = []
    real_trial = bench.trial

    def requests(h):
        yield from enumerate_all(h)
        for n in (2, 2, 0):
            got = yield from usb.control(h, ADDR, [0x81, 6, 0, 34, 0, 0, n, 1])
            assert got == REPORT

    def clock():
        sim.host.bus.idle(64)
        return 60001 if cable.peer.done else 0

    def trial(host, registered):
        cable.peer = None
        cable.count = 0

        def log(message):
            messages.append(message)
            if " ready," in message:
                cable.peer = usb.Host(requests, 4, 4)

        real_trial(host, registered, count=3, log=log)
        assert host.bus.read(regs.STREAM_RX) == 0
        assert host.bus.read(regs.PAD_IN_INV) == 0

    monkeypatch.setattr(bench, "ticks_ms", clock)
    monkeypatch.setattr(bench, "trial", trial)
    bench.run()
    assert [m for m in messages if "planned=" in m] == [
        name + " planned=3 seen=2 missed=1 duplicates=1" for name in ("stock", "registered")]
    assert messages.count("missing IDs [1]") == 2
