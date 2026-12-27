"""What the page in the browser runs: the reference model, the assembler
and the host library of this repository, unchanged, under Pyodide (Python
compiled for the browser). This file is the only Python written for the
page. `sw/tests/test_web.py` runs it under ordinary Python, so that the
page cannot fall behind the library.

    run(source, script)   assemble `source`, run `script` against a new chip
    demo(name)            one of the demonstrations of sw/examples/demos.py
    presets()             the examples the page offers
    vcd()                 the last run as a waveform file

A script sees the same objects as a script for the real chip:

    host        mimic.host.Host: load_program, sm_init, put, get, ...
    programs    what the assembler made of the source, by name
    SMConfig    the settings of one machine
    sim         the desk the chip sits on: sim.run(clocks), sim.pads_in,
                sim.clk_hz (only used to label the time axis)
    wire(a, b)  input pin b reads what the chip drives on pad a
    label(pin, name)   show this pin in the picture, under this name
"""
import importlib.util
import io
import json
import pathlib
import sys
import traceback

HERE = pathlib.Path(__file__).resolve().parent
SW = HERE.parent / "sw"
for p in (str(SW), str(SW / "board")):
    if p not in sys.path:
        sys.path.insert(0, p)

from mimic.asm import AsmError, assemble      # noqa: E402
from mimic.host import SMConfig               # noqa: E402
from mimic.sim import Sim                     # noqa: E402

BUDGET = 400_000          # clocks a script may use: about half a minute in a browser
_last = {}                # the last run, for vcd()
progress = None           # set by the page: called with the clock count now and then


class Stopped(Exception):
    pass


class Desk(Sim):
    """The model with a few wires around it. A pad the chip drives reads
    back what it drives; a pad nobody drives reads `pads_in` (0 unless the
    script sets it); `wire(a, b)` adds a wire from pad a to input pin b,
    pulled high while the chip does not drive pad a."""

    def __init__(self, budget=BUDGET):
        self.wires = []
        self.labels = {}
        self.clk_hz = 40_000_000
        self.budget = budget
        super().__init__(pads=self._wired)

    def _wired(self):
        m = self.model
        out, oe = m.pads_out, m.pads_oe | 0xFF00         # pads 8 to 15 are outputs only
        v = (self.pads_in & ~0xFF) | (self.pads_in & ~oe & 0xFF) | (out & oe & 0xFF)
        for a, b in self.wires:
            level = (out >> a) & 1 if (oe >> a) & 1 else 1
            v = (v & ~(1 << b)) | (level << b)
        return v & 0xFFFF

    def _trace(self, cycle, out, oe):
        super()._trace(cycle, out, oe)
        n = len(self.out)
        if progress is not None and n % 5000 == 0:
            progress(n)
        if n >= self.budget:
            raise Stopped("stopped after %d clocks: that is the most the page runs at once" % n)

    def wire(self, a, b):
        if not (0 <= a < 16 and 0 <= b < 16):
            raise ValueError("pads and pins are numbered 0 to 15")
        self.wires.append((a, b))

    def label(self, pin, name):
        self.labels[int(pin)] = str(name)


def _runs(samples):
    """A row of samples as [[index, value], ...]: one pair where the value
    changes. A value is 0, 1 or None (nobody drives the wire)."""
    runs, last = [], object()
    for k, v in enumerate(samples):
        if v != last:
            runs.append([k, v])
            last = v
    return runs or [[0, 0]]


def _rows(sim):
    """The pins worth drawing: those the script named, and those on which
    something happened."""
    n = len(sim.out)
    rows = []
    for pin in list(sim.labels) + [p for p in range(16) if p not in sim.labels]:
        line = sim.line(pin)
        named = pin in sim.labels
        if not named and len(set(line)) < 2:
            continue
        driven = [1] * n if pin >= 8 else [(e >> pin) & 1 for e in sim.oe]
        rows.append({"name": sim.labels.get(pin, "pad %d" % pin), "wave": _runs(line), "driven": _runs(driven)})
    for pin in range(8, 16):                 # the input pins beside the output pads
        inp = [(v >> pin) & 1 for v in sim.inp]
        if len(set(inp)) > 1:
            rows.append({"name": "input pin %d" % pin, "wave": _runs(inp), "driven": [[0, 0]]})
    return rows


def _script_error(exc):
    """The message and the line of the script it belongs to."""
    line = None
    for frame in traceback.extract_tb(exc.__traceback__):
        if frame.filename == "<script>":
            line = frame.lineno
    if isinstance(exc, SyntaxError) and exc.filename == "<script>":
        line = exc.lineno
    return {"where": "script", "line": line, "message": "%s: %s" % (type(exc).__name__, exc)}


def run(source, script, budget=BUDGET):
    """Assemble `source` and run `script`. Returns a dict (see the page)."""
    out = io.StringIO()
    result = {"ok": False, "out": "", "rows": [], "spans": [], "clocks": 0, "samples": 0, "clk_hz": 40e6,
              "title": "", "foot": "", "listing": ""}
    try:
        programs = assemble(source)
    except AsmError as e:
        result["error"] = {"where": "program", "line": e.line, "message": str(e)}
        return result
    result["listing"] = "\n\n".join(".program %s  (%d instructions)\n%s" % (p.name, len(p.instructions), p.listing())
                                    for p in programs.values())
    sim = Desk(budget)

    def say(*args, sep=" ", end="\n", **_):
        out.write(sep.join(str(a) for a in args) + end)

    env = {"host": sim.host, "sim": sim, "programs": programs, "SMConfig": SMConfig,
           "wire": sim.wire, "label": sim.label, "print": say, "__name__": "__main__"}
    try:
        exec(compile(script, "<script>", "exec"), env)
        result["ok"] = True
    except Stopped as e:
        result["ok"] = True
        result["note"] = str(e)
    except Exception as e:      # noqa: BLE001  whatever the script raises is shown to its author
        result["error"] = _script_error(e)
    result.update(out=out.getvalue(), rows=_rows(sim), clocks=len(sim.out), samples=len(sim.out),
                  clk_hz=float(sim.clk_hz))
    _last.clear()
    _last.update(sim=sim, names=dict(sim.labels), clk_hz=float(sim.clk_hz))
    return result


def _demos():
    spec = importlib.util.spec_from_file_location("mimic_demos", SW / "examples" / "demos.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def demo(name):
    """One of the six demonstrations, exactly as `python3 examples/demos.py`
    runs it, with the picture docs/demo.md shows."""
    d = _demos()
    lines = []
    sim, names, pic = d.DEMOS[name](lambda *a: lines.append(" ".join(str(x) for x in a)))
    _last.clear()
    _last.update(sim=sim, names=names, clk_hz=float(pic.clk_hz))
    return {"ok": True, "out": "\n".join(lines) + "\n", "clocks": len(sim.out), "clk_hz": float(pic.clk_hz),
            "samples": max(len(s) for _, s in pic.rows),
            "rows": [{"name": n, "wave": _runs(list(s)), "driven": [[0, 0]]} for n, s in pic.rows],
            "spans": [[a, b, text, kind] for a, b, text, kind in pic.spans],
            "title": pic.title, "foot": pic.foot, "listing": ""}


def presets():
    """The examples of the page: for each, its programs (files of
    sw/examples, as they are) and its script. A challenge has a program to
    finish, which lies beside its script."""
    out = []
    for p in json.loads((HERE / "presets" / "index.json").read_text()):
        entry = dict(p)
        if "demo" not in p:
            files = [HERE / "presets" / p["source"]] if "source" in p else [SW / "examples" / (n + ".pio") for n in p["programs"]]
            entry["source"] = "\n".join(f.read_text() for f in files)
            entry["script"] = (HERE / "presets" / p["script"]).read_text()
        out.append(entry)
    return out


def vcd():
    """The last run as the text of a VCD file (for GTKWave or Surfer)."""
    if not _last:
        return ""
    import os
    import tempfile
    fd, path = tempfile.mkstemp(suffix=".vcd")
    os.close(fd)
    try:
        _last["sim"].write_vcd(path, names=_last["names"] or None, clk_hz=_last["clk_hz"])
        return pathlib.Path(path).read_text()
    finally:
        os.remove(path)


# The page talks JSON.
def run_json(source, script):
    return json.dumps(run(source, script))


def demo_json(name):
    return json.dumps(demo(name))


def presets_json():
    return json.dumps(presets())


if __name__ == "__main__":          # python3 web/runner.py challenge-2 my.pio
    offered = {p["id"]: p for p in presets() if "demo" not in p}
    if len(sys.argv) not in (2, 3) or sys.argv[1] not in offered:
        sys.exit("python3 web/runner.py EXAMPLE [YOUR.pio]\nexamples: " + ", ".join(offered))
    if len(sys.argv) == 2:
        print(offered[sys.argv[1]]["source"])
    else:
        r = run(pathlib.Path(sys.argv[2]).read_text(), offered[sys.argv[1]]["script"])
        print(r["out"] + r.get("note", ""))
        if "error" in r:
            sys.exit("line %(line)s of the %(where)s: %(message)s" % r["error"])
