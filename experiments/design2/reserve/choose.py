"""Choose a delay for each short data path from the current extracted reports."""
from collections import Counter
import gzip
import json
import re

FAST = "nom_fast_1p32V_m40C"
SLOW = "nom_slow_1p08V_125C"
REGISTER = "sg13cmos5l_dfrbpq_1"
GATE = "sg13cmos5l_lgcp_1"
RAM = "RM_IHPSG13_1P_1024x16_c2_bm_bist"


def read(path):
    if path.is_file():
        return path.read_bytes()
    with gzip.open(str(path) + ".gz", "rb") as stream:
        return stream.read()


def times(report, expected):
    paths = {}
    for part in report.split("Startpoint: ")[1:]:
        body, marker, _ = part.partition("data arrival time")
        match = re.search(r"^\s*([-+.\d]+)\s+slack \((?:MET|VIOLATED)\)", part, re.M)
        if not marker or match is None:
            raise ValueError("Partial timing path")
        endpoint = body.strip().splitlines()[-2].split()
        pin, kind = endpoint[-2:]
        if pin in paths:
            raise ValueError(f"Duplicate endpoint {pin}")
        paths[pin] = (float(match[1]), kind.strip("()"))
    if not paths or abs(min(x for x, _ in paths.values()) - expected) > 0.000001:
        raise ValueError("Timing report and extracted worst slack disagree")
    return paths


def allowed(pin, cell):
    inst, _, port = pin.rpartition("/")
    if not inst or not re.fullmatch(r"[a-zA-Z_0-9.\[\]]+", inst):
        return False
    if cell == REGISTER:
        return port in ("D", "RESET_B")
    if cell == GATE:
        return port == "GATE"
    if cell == RAM:
        return bool(re.fullmatch(r"A_(ADDR\[[0-9]\]|DIN\[([0-9]|1[0-5])\])", port))
    return False


def select(early, late, threshold, reset_threshold=None, *, paired=False):
    if not 0.300 <= threshold <= 0.400:
        raise ValueError("Expected a selection threshold from 0.300 to 0.400 ns")
    if not early or max(t for t, _ in early.values()) <= threshold:
        raise ValueError("Need more hold paths")
    if not late or max(t for t, _ in late.values()) < 1.5:
        raise ValueError("Need more setup paths")
    if reset_threshold is not None:
        if not threshold <= reset_threshold <= 0.400:
            raise ValueError("Expected the reset threshold between the ordinary threshold and 0.400 ns")
        reset_slacks = [t for pin, (t, _) in early.items() if pin.endswith("/RESET_B")]
        if not reset_slacks or max(reset_slacks) <= reset_threshold:
            raise ValueError("Need more reset paths")
    result = {}
    for pin, (slack, cell) in early.items():
        reset = reset_threshold is not None and pin.endswith("/RESET_B")
        if slack >= (reset_threshold if reset else threshold):
            continue
        if not allowed(pin, cell):
            raise ValueError(f"Unexpected short path to {pin} at {cell}")
        # At an endpoint with little setup slack try only a small buffer.
        # In the other bands use the library's three delay cells. For
        # more than a single cell can reliably add, put two in series.
        setup, _ = late.get(pin, (float("inf"), None))
        # A data pin can be close to both limits. In this narrow band
        # try the middle delay, leaving at least 0.580 ns for its cost.
        # This is a trial. Only the next extracted report decides.
        if (paired and pin.endswith("/D") and 0.225 <= slack < 0.275
                and 1.080 <= setup < 1.2):
            code = "medium"
        elif setup < 1.2:
            if slack < 0.275:
                raise ValueError(f"Short and late at {pin}")
            code = "small"
        elif slack < 0.135:
            code = "pair"
        # Joining several reset loads behind a delay speeds up the
        # remaining branches. Budget for a loss of up to 0.100 ns.
        elif slack < (0.285 if reset else 0.240):
            code = "long"
        elif reset or slack < 0.285:
            code = "medium"
        else:
            code = "short"
        result[pin] = code
    return result


def plan(sta, threshold, reset_threshold=None, *, paired=False):
    metrics = json.loads(read(sta / "state_out.json"))["metrics"]

    def slacks(corner, mode, check):
        expected = metrics[f"timing__{check}__ws__corner:{corner}"]
        return times(read(sta / corner / (mode + ".rpt")).decode(), expected)

    early = slacks(FAST, "min", "hold")
    late = slacks(SLOW, "max", "setup")
    choice = select(early, late, threshold, reset_threshold, paired=paired)
    record = dict(guard_ns=threshold, hold_paths=len(early), setup_paths=len(late),
                  below_target=sum(x < 0.300 for x, _ in early.values()),
                  selected=len(choice), delay_types=dict(Counter(choice.values())),
                  ports=dict(Counter(p.split("/")[-1].split("[")[0] for p in choice)))
    if reset_threshold is not None:
        record["reset_guard_ns"] = reset_threshold
    if paired:
        record["paired_window"] = True
    return choice, record
