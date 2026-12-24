# SPDX-License-Identifier: Apache-2.0
"""Check saved repeated turns without access to the running simulation."""
import argparse
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from

from mimic import regs

from check_wires import flattened, _from_tape
from peers import CLOCK, COLUMNS, Options, Peers, reply_frame


def _kernel(item):
    data = item["kernel"]
    assert data["socket"] == item["request"] and data["answer"] == item["reply"]
    assert data["ip_id"] == item["ip_id"]
    assert data["counters"] == dict(InDatagrams=1, OutDatagrams=1, InCsumErrors=1)
    request = bytes.fromhex(data["socket"])
    expected = bytes(x ^ 0xa5 for x in reversed(request))
    assert data["answer"] == expected.hex()
    assert reply_frame(expected, ident=data["ip_id"])[:-4].hex() == data["response"]
    return lambda _: reply_frame(expected, item["fault"] or "", ident=data["ip_id"])


def check(bundle, tape):
    assert bundle["format"] == 1 and bundle["clock_hz"] == CLOCK and bundle["columns"] == COLUMNS
    assert len(tape) == 16*bundle["replay_clocks"]
    assert sha256(tape).hexdigest() == bundle["replay_sha256"]
    first = bundle["setup"]
    assert sha256(tape[:16*first]).hexdigest() == bundle["setup_sha256"]
    assert len(tape)//16 == first+bundle["clocks"]+3
    assert set(tape[first*16+4:-48:16]) == {1}
    for n, (register, key) in enumerate(((regs.IRQ, "irq"), (regs.FLEVEL, "flevel"),
                                         (regs.PAGE_LOAD, "pending"))):
        assert unpack_from("<BBI", tape, -48+16*n+4) == (12, register, bundle[key])
    period = bundle["period"]
    starts, elapsed = [], 0
    cases = bundle["cases"]
    assert len(cases) >= 2
    for n, item in enumerate(cases):
        assert item["origin"] == elapsed
        data = _from_tape(dict(item, setup=first+elapsed), tape)
        assert sha256(data).hexdigest() == item["pins_sha256"]
        if "rows" in item:
            assert data == flattened(item["rows"], item["clocks"])
        cfg = Options(fault=item["fault"] or "", phase=n*7 % 24,
                      ppm=-100 if n % 2 else 100, gap_net=510+17*(n % 24))
        response = None
        if "kernel" in item:
            response = _kernel(item)
        elif "ip_id" in item and cfg.fault != "reflect":
            def response(_, rec=item, fault=cfg.fault):
                return reply_frame(bytes.fromhex(rec["reply"]), fault, ident=rec["ip_id"])
        peer = Peers(bytes.fromhex(item["request"]), bytes.fromhex(item["reply"]), cfg,
                     service=response, series=True, toggle=n % 2, launch=period is not None or n == 0)
        for i in range(0, len(data), 5):
            mid, pads, out, oe, external = data[i:i+5]
            assert peer.step(out, oe) == (mid, pads)
            assert external == peer.trace[-1]
        if bundle.get("variable_ip") and peer.wire:
            assert item["ip_id"] == int.from_bytes(peer.wire[18:20], "big")
        last = n+1 == len(cases)
        result = peer.finish(bundle["irq"] if last else None)
        assert all(item[k] == v for k, v in result.items() if k != "irq" or last)
        assert result["completed"] or last
        starts.append(elapsed+result["usb"][0]["k"])
        elapsed += item["clocks"]
    intervals = [b-a for a, b in zip(starts, starts[1:])]
    if period is None:
        assert bundle["holdoff"] == 48000 and bundle["intervals"] == intervals
        assert min(intervals) >= 48000
    else:
        assert intervals == [period]*(len(cases)-1)
    if cases[-1]["fault"]:
        for t in range(period or 48000):
            pos = 16*(first+elapsed+t)
            value = 8 | int(t < 4)
            assert unpack_from("<HH", tape, pos) == (value, value)
            assert tape[pos-4] == 0
        elapsed += period or 48000
    else:
        assert bundle["flevel"] == 3 << 16 and bundle["pending"] == 0
    assert elapsed == bundle["clocks"]
    return dict(cases=len(cases), clocks=len(tape)//16, intervals=intervals, irq=bundle["irq"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("tape", type=Path, nargs="?")
    args = parser.parse_args()
    series = json.loads(args.capture.read_text())
    path = args.tape or args.capture.parent / (series["replay_sha256"]+".gz")
    compressed = path.read_bytes()
    if "gzip_sha256" in series:
        assert sha256(compressed).hexdigest() == series["gzip_sha256"]
    print(check(series, decompress(compressed)))
