"""Runs the programs that need no processor on the FPGA board: the computer's side.

    python3 plan.py make DIR           write what the Pico needs: DIR/NN.load and DIR/NN.R.play
    python3 plan.py judge DIR [NN...]  judge what the Pico recorded: DIR/NN.R.rec

NN is a sheet, R one of its five runs. The requests are those of the scored round, from drand.json.
README.md says what is the same as in the simulation and what is not.

The Pico works in ticks of 8 ns. A .play file holds the 40 requests: for each one the number of
words, the number of 32-bit words to record, and then the words. A word is levels | drive << 4 |
(ticks - 4) << 8: a wire is pulled low, let go, or pushed high for a moment after it was low. A
.rec file holds for each request the number of changes and then tick << 4 | levels for each.
"""
import argparse
from array import array
import importlib
import importlib.util
import json
from pathlib import Path
import struct
import sys
import tempfile
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
INVENTED = HERE.parent
sys.path[:0] = [str(INVENTED), str(INVENTED.parents[1] / "sw")]
import invented  # noqa: E402

ALONE = (1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12)
TICK = 8                    # ns
IDLE = 8000                 # ticks (64 us) of idle that the Pico leaves before each request
PUSH = 8                    # ticks (64 ns) for which the Pico pushes a wire high that it lets go
SAMPLES = 16                # ns: the Pico's two looks at the ends of a time
NEAR = 200                  # ns that a recorded edge of a request may be away from the planned one


def sheets():
    """The original test files, opened from the archive with the announced hash."""
    folder = tempfile.mkdtemp()
    where = invented.unpack(INVENTED / "sealed/hidden-v3.zip", "hidden-v3.zip", folder)
    sys.path.insert(0, str(where))
    for batch in sorted(where.glob("batch*.py")):
        importlib.import_module(batch.stem)
    import engine
    import link
    return engine, link


def requests(engine, link, number, run):
    """[(runs in ns, the expected answer or None)], the 40 of this run."""
    randomness = json.loads((INVENTED / "drand.json").read_text())["randomness"]
    mode, seed, _ = invented.runs(randomness, number)[run - 1]
    a = engine.specs[number]
    requester = link.Requester(a, seed, mode)
    result = []
    state = a.initial()
    for kind, x, y in requester.cases:
        runs = a.frame(x, 0, requester.pick, kind)
        runs = whole_ticks(a, runs)
        read = engine.decode(a, runs, 0)
        if read != (x if y is not None else None):
            raise ValueError(f"sheet {number}: rounding changed a request")
        if y is not None:
            again, state = a.apply(state, x)
            assert again == y
        result.append((runs, x if y is not None else None, y))
    return a, result


def whole_ticks(a, runs):
    """Rounds to 8 ns. A legal length stays legal, also at its limit."""
    leader = runs[0][1] // TICK * TICK
    unit = leader // 8 if a.pilot else a.q
    result = [(runs[0][0], leader)]
    for mask, t in runs[1:]:
        near, least = (t + TICK // 2) // TICK * TICK, t // unit * unit
        if t - least <= a.j:
            near = min(max(near, -(-least // TICK) * TICK), (least + a.j) // TICK * TICK)
        result.append((mask, near))
    return result


def words_for(runs):
    """The words for the Pico's PIO machine, from idle to idle."""
    result, low = [(IDLE - 4) << 8 | 0xF], 0
    for mask, t in runs + [(0, None)]:
        up, ticks = low & ~mask, 2 * PUSH if t is None else t // TICK
        if up:
            result.append((PUSH - 4) << 8 | (mask | up) << 4 | ~mask & 0xF)
            ticks -= PUSH
        result.append((ticks - 4) << 8 | mask << 4 | ~mask & 0xF)
        low = mask
    return result


def window(engine, link, a, runs, x, y):
    """Ticks to record: the request, the latest and longest answer, and a rest."""
    length = sum(t for _, t in runs)
    if y is None:
        return (length + a.turn[1] + 60_000) // TICK
    longest = sum(t for _, t in a.frame(y, 1, link.timing(1, "max"), "ok"))
    return (length + a.window(x)[1] + longest + 20_000) // TICK


def loads(number):
    """The SPI transactions of the program's own setup(): after a reset, and once more after clear()."""
    from mimic.sim import Sim
    with ZipFile(INVENTED / f"delivered/{number:02}.zip") as z:
        name, = [n for n in z.namelist() if Path(n).name == "candidate.py"]
        source = z.read(name)
    spec = importlib.util.spec_from_loader("candidate", loader=None)
    candidate = importlib.util.module_from_spec(spec)
    exec(compile(source, "candidate.py", "exec"), candidate.__dict__)
    sim = Sim(pads=lambda: 0xFFFF, spi=True)
    sim.bus.xfer_nibble = None                      # the board has the four wires of plain SPI
    sent, xfer = [], sim.bus.xfer

    def record(tx):
        sent.append(bytes(tx))
        return xfer(tx)
    sim.bus.xfer = record

    class Desk:
        host, run = sim.host, staticmethod(sim.run)
    candidate.setup(Desk)
    first = list(sent)
    sent.clear()
    sim.host.clear()
    candidate.setup(Desk)
    return first, list(sent)


def make(folder):
    engine, link = sheets()
    folder.mkdir(parents=True, exist_ok=True)
    for number in ALONE:
        with (folder / f"{number:02}.load").open("wb") as f:
            for part in loads(number):
                f.write(struct.pack("<I", len(part)))
                for tx in part:
                    f.write(struct.pack("<H", len(tx)) + tx)
        for run in range(1, 6):
            a, plan = requests(engine, link, number, run)
            pins = {1: 1, 2: 2}.get(len(a.wires), 4)
            words = array("I", [pins])
            for runs, x, y in plan:
                samples = IDLE + window(engine, link, a, runs, x, y)
                play = words_for(runs)
                words.append(len(play))
                words.append(samples * pins // 32 + 1)
                words.extend(play)
            (folder / f"{number:02}.{run}.play").write_bytes(words.tobytes())
        print(f"{number:02}", invented.SHEETS[number][0], a.wires, flush=True)


def recorded(path):
    words = array("I", path.read_bytes())
    at, result = 0, []
    while at < len(words):
        n = words[at]
        result.append([((w >> 4) * TICK, w & 15) for w in words[at + 1:at + 1 + n]])
        at += 1 + n
    return result


def judge(engine, link, folder, number, run, correct=True):
    """None, or why the run failed; and the worst distance of a request's edge in ns.

    With `correct`, an edge at which the chip lets a wire go counts from the moment it let go: the
    recorded time less the rise time that the Pico measured. And a time may be outside a limit by
    SAMPLES, because the Pico looks only every 8 ns at each of its two ends."""
    a, plan = requests(engine, link, number, run)
    captures = recorded(folder / f"{number:02}.{run}.rec")
    if len(captures) != 40:
        return f"{len(captures)} recordings", 0
    every = (1 << len(a.wires)) - 1
    rises = [int(t) for t in (folder / f"{number:02}.rise").read_text().split()]
    trace, now, worst = [], a.quiet, 0

    def change(at, old, new):
        trace.append((at, {w: 1 - (new >> i & 1) for i, w in enumerate(a.wires) if (old ^ new) >> i & 1}))
    for index, ((runs, _, _), edges) in enumerate(zip(plan, captures), 1):
        edges = [(at, ~level & every) for at, level in edges]
        if len(edges) < len(runs) + 1 or edges[0][0] < a.quiet:
            return f"request {index}, only {len(edges)} changes on the wires", worst
        # The request: the recording must show the planned masks near the planned times.
        start, at, old = edges[0][0], 0, 0
        for (seen, level), (mask, length) in zip(edges, runs):
            if level != mask:
                return f"request {index}, the wires did not show the request", worst
            worst = max(worst, abs(seen - start - at))
            change(now + at, old, mask)
            at, old = at + length, mask
        seen, level = edges[len(runs)]
        if level:
            return f"request {index}, the wires did not show the request", worst
        worst = max(worst, abs(seen - start - at))
        change(now + at, old, 0)
        # The answer: times as recorded, counted from the end of the request.
        end, old = now + at, 0
        answer = [(end + later - seen, level) for later, level in edges[len(runs) + 1:]]
        if correct and answer:
            answer = settle(a, let_go(answer, rises))
        old = 0
        for when, level in answer:
            change(when, old, level)
            old = level
        now = trace[-1][0] + a.quiet
    if worst > NEAR:
        return f"a request was {worst} ns away from the plan", worst
    try:
        answers = link.check(a, trace, now)
    except link.Failure as reason:
        return str(reason), worst
    return (None if answers == [y for _, _, y in plan] else "answers differ"), worst


def let_go(answer, rises):
    """Each wire's rise at the moment it was let go. What the chip changed at once is one change again."""
    single, old = [], 0
    for at, low in answer:
        for wire, late in enumerate(rises):
            if (old ^ low) >> wire & 1:
                single.append((at if low >> wire & 1 else at - late, wire))
        old = low
    result, low = [], 0
    for at, wire in sorted(single):
        low ^= 1 << wire
        if result and at - result[-1][0] <= SAMPLES:
            result[-1] = result[-1][0], low
        else:
            result.append((at, low))
    return result


def settle(a, answer):
    """Moves edges so that a time that is outside a limit by at most SAMPLES is at the limit."""
    lengths = [y[0] - x[0] for x, y in zip(answer, answer[1:])]
    unit = lengths[0] // 9 if a.pilot and lengths else a.q
    if a.pilot:
        unit = min(max(unit, a.q), a.q + a.scale)
    for i, t in enumerate(lengths):
        n = max(1, round((t - a.j / 2) / unit))
        least, most = n * unit, n * unit + a.j
        if least - SAMPLES <= t < least:
            lengths[i] = least
        elif most < t <= most + SAMPLES:
            lengths[i] = most
    at, result = answer[0][0], [answer[0]]
    for t, (_, level) in zip(lengths, answer[1:]):
        at += t
        result.append((at, level))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("make", "judge"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("number", type=int, nargs="*", default=ALONE)
    a = parser.parse_args()
    if a.command == "make":
        make(a.folder)
        return 0
    engine, link = sheets()
    failed = 0
    for number in a.number:
        row = []
        for run in range(1, 6):
            if not (a.folder / f"{number:02}.{run}.rec").is_file():
                row.append("not run")
                continue
            reason, _ = judge(engine, link, a.folder, number, run)
            plain, _ = judge(engine, link, a.folder, number, run, correct=False)
            row.append(f"FAIL ({reason})" if reason else "pass" if not plain else f"pass, uncorrected: {plain}")
        failed += any(not r.startswith("pass") for r in row)
        print(f"{number:02}", invented.SHEETS[number][0], *row, sep="\t")
    return int(failed > 0)


if __name__ == "__main__":
    sys.exit(main())
