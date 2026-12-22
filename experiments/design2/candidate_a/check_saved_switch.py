"""Select each 48 MHz mode over SPI without fetching past the end of a bad frame."""
from mimic.sim import Sim
from test_ethernet_store_rx import RD

from lengths import Wire, frame, verified
from saved_switch import run_frames, READBACK


def test_recover_with_the_saved_bit():
    line = Wire(RD)
    line.mhz = 48
    chip = Sim(spi=True, pads=line.sample, mid=line.sample)
    seen = []

    def send(raw):
        seen.append(raw)
        chip.run(line.send(raw))

    result = run_frames(chip.host, send)
    assert result == [(65, False), (65, True), (64, True)]
    assert seen[1:] == [frame(65), frame(64)]
    assert not verified(seen[0]) and verified(seen[1]) and verified(seen[2])
    assert sum((x ^ y).bit_count() for x, y in zip(*seen[:2])) == 1
    assert READBACK == (0, 2, 2, 2, 2, 0, 1, 1, 1, 1, 0, 2, 2, 2, 2, 0)
