#!/usr/bin/env python3
"""Judge the 31 deliveries of round five. Only the organiser runs this file.

    python3 verif/heldout/judge5.py WORK EXPORT NAME... > results

WORK holds the pinned decoder and recordings (build5.sh), EXPORT the clean copy
of the frozen base with nothing but the deliveries added. map5.json was fixed
before the first run. It only renames. A field that the decoder does not print
is never dropped for the score: `strict` is the score, `without` says what the
comparison gives when that one field is left aside.
"""
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
MAP = json.loads((HERE / "map5.json").read_text())


def renamed(name, reading):
    """The writer's reading under the decoder's names. A bijection, or an error."""
    names, split, out = MAP["rename"].get(name, {}), MAP["split"].get(name), {}
    for key, value in reading.items():
        pairs = [(names.get(key, key), value)]
        if split and key in split["fields"]:
            pairs = [(split["name"], key), (split["text"], value)]
        for k, v in pairs:
            if k in out:
                raise ValueError("two fields with one name")
            out[k] = v
    return out


def declared(report):
    """Every JSON list of readings in the report, in order, on one line or on several."""
    lists, decoder = [], json.JSONDecoder()
    for m in re.finditer(r'\[\s*\{\s*"model"', report):
        try:
            lists.append(decoder.raw_decode(report, m.start())[0])
        except json.JSONDecodeError:
            pass
    return lists


def intended(lists, field, values, value):
    """The first list for this seed. Some reports put the three single readings into one list."""
    for x in lists:
        if [e.get(field) for e in x] == values:
            return [x[values.index(value)]]
        if x and all(e.get(field) == value for e in x):
            return x
    return None


def less(name, readings):
    gone = MAP["not_printed_by_the_judge"].get(name, [])
    return [{k: v for k, v in e.items() if k not in gone} for e in readings]


def main():
    work, export = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    sys.path[:0] = [str(export / "sw"), str(HERE)]
    import pads5
    import round5
    import score5
    from round4 import rows
    from mimic.sim import Sim
    binary = work / "build/src/rtl_433"
    review = {r[1]: r for r in rows(HERE / "review5.tsv")}
    records = rows(HERE / "records5.tsv")
    for name in sys.argv[3:]:
        number, field, bounds = int(review[name][0]), review[name][5], review[name][6]
        folder = export / "verif/heldout/runs5" / name
        spec = importlib.util.spec_from_file_location(f"driver_{name}", folder / "driver.py")
        driver = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(driver)
        drain = next(getattr(driver, k) for k in ("DRAIN", "DRAIN_CLOCKS", "RX_DRAIN", "_DRAIN") if hasattr(driver, k))
        if name == "vion_c6500" and drain == 4096:     # its first report: the constant plus the readout
            drain = 6118
        lists = declared((folder / "REPORT.md").read_text())
        result = {"name": name, "send": [], "receive": []}
        values = round5.seeds(name, *map(int, bounds.split("-")))
        for value in values:
            want = intended(lists, field, values, value)
            row = {"case": value, "expected": want}
            for wrong in (False, True):
                key = "control" if wrong else "program"
                try:
                    if want is None:
                        raise ValueError("no declared reading for this seed")
                    sim = driver.send(value, wrong=wrong)
                    score5.check_capture(sim)
                    with TemporaryDirectory() as d:
                        path = Path(d) / "case.ook"
                        pads5.send(path, sim.out, sim.oe, driver.TX_HZ)
                        done = subprocess.run([str(binary), "-c", "0", "-R", str(number), "-M", "protocol", "-F", "json",
                                               "-s", "1000000", "-r", str(path)], capture_output=True)
                    mine = [renamed(name, e) for e in want]
                    row[key] = {"strict": score5.sent(done, number, field, value, mine),
                                "without": score5.sent(done, number, field, value, less(name, mine)),
                                "judge": [{k: float(v) if type(v).__name__ == "Decimal" else v for k, v in e.items()}
                                          for e in score5.reports(done.stdout)],
                                "clocks": len(sim.out)}
                except Exception as error:
                    row[key] = {"error": f"{type(error).__name__}: {error}"[:300]}
            result["send"].append(row)
        for _, path, digest, answer, answer_digest in (r for r in records if r[0] == name):
            recording, published = work / "rtl_433_tests" / path, work / "rtl_433_tests" / answer
            from hashlib import sha256
            for p, h in ((recording, digest), (published, answer_digest)):
                if sha256(p.read_bytes()).hexdigest() != h:
                    raise ValueError("a pinned input changed")
            row, levels = {"case": digest[:12]}, None
            try:
                levels = bytes(pads5.receive(binary, recording, driver.RX_HZ))
            except ValueError as error:          # no valid case, so no credit
                row["program"] = row["control"] = {"error": f"recording at {driver.RX_HZ} Hz: {error}"}
            for wrong in (False, True) if levels else ():
                key = "control" if wrong else "program"
                try:
                    stream = iter(())
                    sim = Sim(pads=lambda: next(stream, 0))
                    driver.arm(sim, wrong=wrong)
                    setup = len(sim.inp)
                    stream = iter(levels)
                    got = [renamed(name, e) for e in driver.receive(sim, len(levels))]
                    score5.check_capture(sim, levels=levels, setup=setup, drain=drain)
                    row[key] = {"strict": score5.received(got, published.read_bytes()),
                                "without": score5.received(less(name, got), published.read_bytes()),
                                "readings": got, "clocks": len(sim.out)}
                except Exception as error:
                    row[key] = {"error": f"{type(error).__name__}: {error}"[:300]}
            row["published"] = [{k: float(v) if type(v).__name__ == "Decimal" else v for k, v in e.items()}
                                for e in score5.reports(published.read_bytes())]
            result["receive"].append(row)
        for way in ("send", "receive"):
            for view in ("strict", "without"):
                pairs = {str(r["case"]): (r["program"].get(view), r["control"].get(view)) for r in result[way]}
                result[f"{way}_{view}"] = score5.passes(list(pairs), pairs)
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
