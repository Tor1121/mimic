# SPDX-License-Identifier: Apache-2.0
"""Build a standalone view of the exact samples on both sides of the cutoff."""
import binascii
import gzip
import json
from pathlib import Path

from cause import FIRST, LAST, READ, Signal, review
from commands import HERE, START, require
from edges import intervals, lines, naks, samples, sha256
from window import trials

PATH = HERE / "edges"
DIGEST = "e47ced63759af31da0c6ee6b45cbcb357c7040b5df895bbc520cdbede9c8d5ec"


def wave(tapes, start):
    """Sample the USB pair and both Ethernet outputs before each rising edge."""
    host, device = tapes
    take = slice(16*start, 16*(start+100), 16)
    require(host[take] == device[take], "USB disconnected")
    usb = host[take]
    enable = host[take.start-4:take.stop-4:16]
    pads = host[take.start-6:take.stop-6:16]
    return "".join(f"{((u & 12) | ((v & m & 48) >> 4)):x}"
                   for u, v, m in zip(usb, pads, enable, strict=True))


def collect():
    from lzma import open as read_lzma
    from records import SIZE

    windows = json.loads((PATH / "edges.json").read_bytes())
    receipt = json.loads((HERE / "receipt.json").read_bytes())["trials"]
    observations = gzip.decompress((PATH / "sm3.txt.gz").read_bytes())
    report = review(observations, windows)
    require(report == json.loads((PATH / "cause.json").read_bytes()), "Cause changed")
    cases = {k: [] for k in ("valid", "ones")}
    full = {k: lines(samples(HERE / "evidence", k)) for k in cases}
    empty = naks(samples(HERE / "evidence", "empty"))
    summary = {}
    recordings = sha256()
    with read_lzma(PATH / "tails.xz", "rb") as stream:
        for name, (_, delay, payload) in trials().items():
            key, tick = name.split("-")
            edge = int(tick)
            group = cases[key]
            expect = receipt[key]
            on, off = expect["ethernet"]
            frame = bytes.fromhex(expect["frame"])
            require(edge == delay+30 == FIRST+len(group) and
                    frame[52:56]+frame[60:64] == bytes.fromhex(payload) and
                    int.from_bytes(frame[-4:], "little") == binascii.crc32(frame[:-4]),
                    "Trial or network frame mismatch")
            data = [stream.read(SIZE) for _ in range(2)]
            for item in data:
                recordings.update(item)
            signature = lines(data)
            valid = signature == full[key]
            require(valid == (edge < READ), "Wrong USB decision")
            lag = 0 if valid else empty[signature]
            host, device = data
            # Convert the captured output enables to pre-edge sample numbers.
            spans = lambda raw, mask: [[a+1, b+1] for a, b in intervals(raw[12::16], mask)]
            a, b = spans(device, 12)[0]
            reply = host[::16].index(4, a, b)
            require(START+reply == (expect["usb_start"] if valid else receipt["empty"]["usb_start"]+lag-10),
                    "Wrong reply start")
            tokens = spans(host, 12)
            require(tokens[1][1]+START == windows["in_drive_at_peer"][1], "Different IN token")
            require(spans(host, 48) == ([[on-START, off-START]] if valid else []), "Ethernet drive")
            if valid:
                require(len(tokens) == 3 and tokens[-1][0]+START == on-15 and
                        tokens[-1][1]+START == on+62 == expect["ack_end"], "ACK timing")
            else:
                require(len(tokens) == 2 and lag == report["observed"][edge-READ], "Unexpected ACK")
            scope = dict(first=wave(data, FIRST), second=wave(data, on-START-25),
                         reply=START+reply, turn=lag)
            # Each of the four response types has identical pin samples throughout.
            index = str(lag)
            waves = summary.setdefault(key, dict(report=payload, frame=frame.hex(),
                                                  ethernet=[on, off], traces={}))["traces"]
            require(scope == waves.setdefault(index, scope), "Unexpected pin differences")
            group.append(lag)
        require(not stream.read(1) and recordings.hexdigest() == DIGEST == windows["interleaved_records"],
                "Wrong continuation recordings")
    require(cases["ones"] == cases["valid"] and len(cases["valid"]) == LAST-FIRST+1, "Unpaired choices")
    rows = [Signal(*map(int, line.split())) for line in observations.splitlines()[1:]]
    observed = []
    for edge in range(FIRST, LAST+1):
        signals = [r for r in rows if r.edge == edge]
        read, = (r for r in signals if r.now == READ)
        branch, = (r for r in signals if r.now == READ+2)
        def first(pred):
            return next(r.now-READ for r in signals if pred(r))
        observed.append([read.irq5, branch.pc, first(lambda r: r.engine == 4),
                         first(lambda r: r.lookup), first(lambda r: r.engine == 5),
                         sum(r.stall for r in signals)])
    return dict(base=START+FIRST, sample=START+READ, release=windows["in_drive_after_edge"][1],
                samples=summary, turns=cases["valid"], sm=observed)


def render():
    template = (HERE / "scope.html.in").read_text()
    blob = json.dumps(collect(), separators=(",", ":"))
    require(template.count("@RECORD@") == 1 and "<" not in blob, "Template marker")
    return template.replace("@RECORD@", blob)


if __name__ == "__main__":
    Path(__file__).with_suffix(".html").write_text(render())
