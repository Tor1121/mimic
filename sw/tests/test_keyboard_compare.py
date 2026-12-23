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
