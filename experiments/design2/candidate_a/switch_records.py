"""Verify both replays and regenerate the SPI requests for all three gate runs."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

if __package__:
    from . import compare
else:
    import compare


HERE = Path(__file__).resolve().parent


def verify(row, netlist, digest):
    if row != dict(
            clocks=104848, transfers=268, state=60 if netlist == "rtl" else 5534, nl=netlist,
            commands_sha256=digest, injected_x=["pin", "state"],
            packets=[[65, False], [65, True], [64, True]],
            readback=[0, 2, 2, 2, 2, 0, 1, 1, 1, 1, 0, 2, 2, 2, 2, 0]):
        raise ValueError("Wrong commands, layout, coverage or pin response")


def replays(path):
    rows = Path(str(path) + ".tsv").read_text()
    log = Path(str(path) + ".log").read_text()
    names = ["check_mid_frame.py::test_changes_during_the_payload",
             "check_saved_switch.py::test_recover_with_the_saved_bit"]
    result = compare.replay(rows, log, names)
    if [int(line.split("\t")[2]) for line in rows.splitlines()] != [88496, 92528]:
        raise ValueError("Unexpected number of clocks")
    return result


def collect(chip, replay, rtl, gates):
    from saved_switch import stimulus

    sys.path[:0] = [str(chip / d) for d in ("sw", "sw/tests")]
    with TemporaryDirectory() as d:
        digest = stimulus(Path(d))["commands_sha256"]

    def check(log, nl):
        lines = log.read_text().splitlines()
        if any(line.startswith(("ERROR", "FATAL")) for line in lines):
            raise ValueError(f"Unexpected error in {log}")
        row, = [json.loads(line) for line in lines if line.startswith("{")]
        verify(row, nl, digest)
        return row

    result = dict(replay=replays(replay), rtl=check(rtl, "rtl"), gates={})
    for q, path in zip(("40", "47", "48"), gates, strict=True):
        layout = HERE.parent / f"reserve/combined/joined-{q}.json"
        result["gates"][q] = check(path, json.loads(layout.read_bytes())["nl_sha256"])
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("replay", type=Path, help="prefix of the log and tsv from both tests")
    p.add_argument("rtl", type=Path)
    p.add_argument("gates", type=Path, nargs=3, help="pin logs at 40, 47 and 48 percent in order")
    print(json.dumps(collect(**vars(p.parse_args())), sort_keys=True, indent=2))
