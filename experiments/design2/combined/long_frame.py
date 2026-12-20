"""Check recovery after a bad frame, then read all 1,518 bytes over SPI."""
from mimic.drivers.ethernet import StoreEthernet
from test_ethernet_store_rx import RD, RX, TD, TX, packet


def listen(host):
    host.manchester_rx_clock(48, follow=True)
    port = StoreEthernet(host, TX, RX, TD, RD, pulse_log2=None)
    port.listen()
    return port


def traffic():
    # Damage the first byte of payload and leave the original checksum.
    bad = bytearray(packet(64))
    bad[14] ^= 1
    yield bytes(bad), -100, False
    yield packet(1518), 100, True


def test_receive_and_rearm():
    from test_mrx_track import RD as source_pad, Wire
    from util import Bench

    wire = Wire()
    # The model's sender uses pad 9. Connect it to the same pad as the pin test.
    def receive():
        return ((wire.sample() >> source_pad) & 1) << RD

    bench = Bench(spi=True, pads=receive, mid=receive)
    port = listen(bench.host)
    for raw, ppm, good in traffic():
        if good:
            port.listen()
        bench.run(wire.send(raw, phase=0, ppm=ppm, jitter=12.5, seed=len(raw)))
        assert port.poll_raw() == (raw, good)
        assert port.poll_raw() is None
