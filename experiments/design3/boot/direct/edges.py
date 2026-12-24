# SPDX-License-Identifier: Apache-2.0
"""Check every sample against either a full transfer or a clean NAK."""
from argparse import ArgumentParser
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path

from audit import command_check, intervals, review
from damage import encode
from commands import START, END, inputs, require
from window import trials


def samples(folder, name):
    return [decompress((folder/f"{name}.{side}.gz").read_bytes()) for side in ("host", "device")]


def lines(tapes):
    """All 16 sampled input bits, 16 output bits and 8 enables on both chips."""
    return b"".join(raw[k::16] for raw in tapes for k in (0, 1, 10, 11, 12))


def naks(tapes):
    """Three possible launch times. Keep every symbol, including the EOP, intact."""
    host, device = tapes
    (_, _), (_, released) = intervals(host[12::16], 12)
    (a, b), = intervals(device[12::16], 12)
    line = host[::16]
    require(line == device[::16] and line[a:a+2] == bytes([8, 8]), "Not initially J")
    # Inputs are sampled one clock after the outputs update. Repeat the
    # first enabled J, before the SYNC pattern, on both complete recordings.
    choices = {}
    for extra in range(3):
        def extend(raw):
            return (raw[:16*a] + raw[16*a:16*(a+1)]*extra + raw[16*a:])[:len(raw)]
        delayed = [extend(tape) for tape in tapes]
        wire = delayed[0][::16]
        start = a+2+extra
        turn = start-(released+1)+4
        require(8 <= turn <= 30 and wire[a:start] == bytes([8])*(start-a) and
                wire[start:b+1+extra] == bytes(level*4 for level in encode(0x5a)),
                "Wrong NAK symbols or turnaround")
        choices[lines(delayed)] = turn
    require(len(choices) == 3, "Ambiguous NAK timing")
    return choices


def resolve(tapes, full, nak, request):
    """Strict control using only one reference NAK waveform."""
    return "DATA0" if response(tapes, full, {nak: 10}, request) is None else "NAK"


def response(tapes, full, nak, request):
    key, edge, payload = request
    command_check(*tapes, "ok", edge-30, bytes.fromhex(payload))
    pin = lines(tapes)
    require(full not in nak, "Indistinguishable controls")
    if pin == full:
        return None
    if pin in nak:
        return nak[pin]
    raise ValueError(f"Changed pins in {key} trial at {edge}")


def compare(folder, validated, signatures):
    data, first = inputs()
    meta = json.loads((folder/"run.json").read_bytes())
    require(meta["binary"] == validated["binary"] and meta["cases"] ==
            {k: list(args) for k, args in trials().items()}, "Changed build or missing trial")
    require((folder/"commands.bin").read_bytes() == data and meta["commands"] ==
            sha256(data).hexdigest(), "Different command file")
    for who, digest in first.items():
        require(sha256((folder/f"start.{who}").read_bytes()).hexdigest() == digest,
                "Different configuration trace")
    result = {}
    # Confirm the origin of the horizontal axis against an actual enable edge.
    interval, poll = intervals(samples(folder, next(iter(trials())))[0][12::16], 12)[:2]
    require(interval[1] <= poll[0] and poll[1] < END-START, "Unfinished IN")
    turns = sorted(signatures["empty"].values())
    records = sha256()
    for name, (mode, delay, payload) in trials().items():
        key, _, edge = name.partition("-")
        require(mode == "ok" and int(edge) == delay+30, "Wrong trial time")
        tapes = samples(folder, name)
        for tape in tapes:
            records.update(tape)
        turn = response(tapes, signatures[key], signatures["empty"], (key, int(edge), payload))
        group = result.setdefault(key, dict(report=payload, data=[], nak=[], turnaround=[]))
        group["data" if turn is None else "nak"].append(int(edge)+START)
        if turn is not None:
            group["turnaround"].append(turn)
    for group in result.values():
        data, nak = group.pop("data"), group.pop("nak")
        require(data and nak and data + nak == list(range(data[0], nak[-1]+1)),
                "No single boundary between DATA0 and NAK")
        require(sorted(set(group["turnaround"])) == turns, "Did not see each NAK launch")
        group.update(first_publication=data[0], last_publication=nak[-1], accepted=len(data),
                     refused=len(nak), last_data=data[-1], first_nak=nak[0],
                     last_data_relative_to_release=data[-1] - (START+poll[1]))
    require(len({tuple(v["turnaround"]) for v in result.values()}) == 1,
            "Payload altered the NAK timing")
    return dict(start=START, stop=END, in_drive_after_edge=[n+START for n in poll],
                in_drive_at_peer=[n+START+1 for n in poll],
                interleaved_records=records.hexdigest(),
                samples_per_core=END-START, cases=len(trials()), windows=result)


def controls(folder):
    checked = review(folder)
    meta = json.loads((folder/"run.json").read_bytes())
    signatures = {}
    for k in ("valid", "ones", "empty"):
        row = checked["trials"][k]
        require((row["response"], row["overlap"]) == (("NAK", 0) if k == "empty" else
                ("DATA0", 62)), "Bad comparison trace")
        tapes = samples(folder, k)
        signatures[k] = naks(tapes) if k == "empty" else lines(tapes)
    return meta, signatures


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("sweep", type=Path)
    cli.add_argument("suite", type=Path)
    args = cli.parse_args()
    print(json.dumps(compare(args.sweep, *controls(args.suite)), indent=2))
