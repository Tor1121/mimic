# SPDX-License-Identifier: Apache-2.0
"""Review one paired RTL transcript against both captures and the original compiler inputs."""
from argparse import ArgumentParser
import json
from pathlib import Path

from audit_bridge import digest, read
from audit_switch import compare

HERE = Path(__file__).resolve().parent


def sources(chip, build):
    rtl = ["mimic_" + name + ".v" for name in
           ("core", "sm", "fifo", "cfg", "seq", "crc", "mrx", "store", "spi")]
    inputs = {chip.resolve() / "src" / name for name in rtl + ["mimic_regs.vh"]}
    inputs.update((HERE/"switch_top.v", HERE/"switch.cpp"))
    checked = {}
    for row in (build/"sources.sha256").read_text().splitlines():
        checksum, filename = row.split("  ", 1)
        path = Path(filename)
        assert path in inputs and digest(path.read_bytes()) == checksum, filename
        inputs.remove(path)
        checked[path.name] = checksum
    assert not inputs, inputs
    return dict(sorted(checked.items()))


def totals(host, device, common, writes, reads):
    return (f"{host} host, {device} device, {common} coupled clocks, "
            f"{writes} writes, {reads} reads, {32*reads} MISO bits identical")


def transcript(sim, raw, comparison, summary):
    first, second, rest = raw.split("\n", 2)
    prefix, first = first.split(" {", 1)
    assert Path(prefix).resolve() == sim.resolve()
    controls = json.loads("{" + first)
    # Two 40-bit writes and one 56-bit stream at six clocks per bit,
    # one 40-bit read at eight. Two extra bit times per chip select.
    idle = totals(0, 8 + 2*252 + 348 + 336 + 24, 0, 5, 1)
    assert controls == {
        "clean": idle,
        "filtered CSn spike": idle,
        "changed MOSI bit": "clock 249: MOSI word got 00000001 expected 00000000",
        "missing clock pulse": "clock 249: strobes got 00000000 expected 00000002",
        "wrong MISO expectation": "clock 328: MISO bit got 00000000 expected 00000001",
    }
    assert first == json.dumps(controls, sort_keys=True)[1:]
    assert second == prefix + " " + summary
    assert rest == comparison
    return controls


def record(chip, build, direct, serial, log):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    compiled = sources(chip, build)
    host, device = (read(direct/(name+".bin.gz")) for name in ("host", "device"))
    revised = read(serial/"device.bin.gz")
    pins = (serial/"switch.bin").read_bytes()
    # Recompute the summary from the traffic before consulting the
    # simulator log. Use the original full, lost-ACK case only.
    observation = compare(host, device, revised, pins)
    checked = json.dumps(observation, indent=2) + "\n"
    assert (serial/"switch.json").read_text() == checked
    baseline = (direct/"receipt.json").read_bytes()
    assert baseline == (HERE/"c2.json").read_bytes()
    receipt = json.loads(baseline)
    assert receipt["device_sha256"] == observation["original_device_sha256"]
    assert receipt["host_sha256"] == observation["host_sha256"]
    clocks = observation["coupled_clocks"]
    for role, trace in (("host", host), ("device", revised)):
        assert len(trace) == 16*(receipt["boot"][role]["setup"] + clocks)
    port = observation["serial"]
    result = totals(len(host)//16, len(revised)//16, clocks, port["writes"], port["reads"])
    controls = transcript(build/"Vswitch_top", log.read_text(), checked, result)
    return dict(compiled_sha256=compiled, direct_receipt_sha256=digest(baseline),
                controls=controls, pair=result, comparison=observation)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for arg in ("chip", "build", "direct", "serial", "log"):
        p.add_argument(arg, type=Path)
    print(json.dumps(record(**vars(p.parse_args())), indent=2))
