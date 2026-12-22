"""Measure unattended polls. GPIO0 remains low and SPI remains idle."""
from hashlib import sha256
from json import dumps

from mimic.sim import Sim
from bench import Probe, Traffic
from repeat import arm

REQUESTS = (
    (bytes(8), None, 8),
    (bytes.fromhex("fe41c37f8d2c3904"), "crc", 13),
    (bytes([255] * 8), None, 30),
    (bytes(8), "silence", 14),
    (bytes.fromhex("7fc3ff018000a601"), None, 14),
    (bytes.fromhex("79bf13200204000a"), None, 15),
)


class Endpoint:
    """Each new token gets one challenge. Decode only package pins."""
    def __init__(self, requests=REQUESTS, first_frame=None):
        self.first_frame = first_frame
        self.window = 4608 if first_frame is None else 8192
        self.requests = requests
        self.rows = []
        self.line = None
        self.now = self.toggle = 0
        self.digest = sha256()

    def sample(self, oe, output):
        if self.line is None and oe:
            assert oe == 12
            if self.rows:
                interval = self.now - self.rows[-1]["enable"]
                assert 48_000 <= interval < 53_000
                self.rows[-1]["until_next"] = interval
            data, fault, gap = self.requests[len(self.rows)]
            self.expected = data if fault is None else None
            self.pid = ("DATA0", "DATA1")[self.toggle]
            self.fault = fault
            self.frame = None if self.first_frame is None else (self.first_frame + len(self.rows)) % 2048
            self.line = Probe(data, pid=self.pid, repeat=True, gap=gap, fault=fault, frame_number=self.frame)
            self.start = self.now
        pins = 8
        if self.line is not None:
            pins = self.line.sample(oe, output) & ~1
            if self.now == self.start + self.window - 1:
                assert self.line.check(self.expected)
                row = dict(enable=self.start, pid=self.pid, fault=self.fault,
                           in_enable=self.start + self.line.token_start)
                if self.frame is not None:
                    row.update(frame=self.frame, sof_end=self.start + self.line.sof_end,
                               sof_gap=self.line.sof_gap)
                    if self.rows:
                        assert row["in_enable"] - self.rows[-1]["in_enable"] == 48_000
                if self.expected is not None:
                    self.toggle ^= 1
                    row.update(ack_gap=self.line.ack_gap, report=self.expected.hex(),
                               ethernet_release=self.start + self.line.ether_end)
                self.rows.append(row)
                self.line = None
        assert not pins & 1
        self.digest.update(bytes((pins, oe, output & 255)))
        self.now += 1
        return pins


def measure(cadence="timeout"):
    endpoint = None

    def wire():
        if endpoint is None:
            return 8
        return endpoint.sample(sim.model.pads_oe, sim.model.pads_out)

    sim = Sim(pads=wire)
    sim.model_bus.trace = None
    framed = cadence == "sof"
    arm(sim.host, cadence=cadence, first_frame=2046 if framed else 0)
    sim.host.bus = service = Traffic(sim.host.bus)
    endpoint = Endpoint(first_frame=2046 if framed else None)
    while len(endpoint.rows) < len(REQUESTS):
        assert endpoint.now < 53_000 * len(REQUESTS) + endpoint.window
        sim.run(256)
    assert service.reads == service.writes == 0
    assert not sim.model.irq and not sim.model.hold
    if cadence in ("periodic", "sof"):
        assert all(row["until_next"] == 48_000 for row in endpoint.rows[:-1])
    return dict(cadence=cadence, polls=endpoint.rows, samples=endpoint.now,
                sha256_pads_oe_out=endpoint.digest.hexdigest())


def test_automatic():
    result = measure()
    assert len(result["polls"]) == len(REQUESTS)


def test_periodic():
    result = measure("periodic")
    assert len(result["polls"]) == len(REQUESTS)


def test_sof():
    result = measure("sof")
    assert [row["frame"] for row in result["polls"]] == [2046, 2047, 0, 1, 2, 3]


if __name__ == "__main__":
    import sys
    print(dumps(measure(*sys.argv[1:]), indent=2))
