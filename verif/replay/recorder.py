"""A pytest plugin (`-p recorder`, with verif/replay on PYTHONPATH) that
gives the chip's Verilog everything a test gives the reference model.

Every model a test makes gets a compiled simulation of the Verilog of its
own (verif/replay/obj_dir/Vreplay_top, built by `make`). On every clock the
model is stepped, the simulation is sent what went into the model (the pads,
the pads at mid-clock if the test gives them, the host's access) and what
came out of it (the pads it drives and which, and the answer to a read). The
simulation stops at the first clock on which the Verilog does otherwise.
When a test ends, each of its simulations must have said "identical"; a test
whose Verilog differed fails, whatever the test itself found.

What this shows and what it does not: the Verilog, given the same inputs,
drives the same pads and answers the host the same on every clock. So what
a decoder or a peer made of the model's pins holds for the Verilog's. It
does not look inside (verif/lockstep does that, on random programs).

A model that a test has made different from the chip on purpose is not
replayed (`_is_the_chip`), and the last line of the output counts them.
"""
import os
import pathlib
import struct
import subprocess

import pytest

from mimic import model as _model
from mimic import store as _store

HERE = pathlib.Path(__file__).resolve().parent
SIM = os.environ.get("REPLAY_SIM", str(HERE / "obj_dir" / "Vreplay_top"))
LOG = os.environ.get("REPLAY_LOG")           # a file to append one line per test to

live = {}            # id(model) -> [process or None, clocks, model]; the model is held, so its id stays its own
done = []            # (clocks, verdict) of the simulations of the test now running
totals = {"tests": 0, "models": 0, "clocks": 0, "other": 0}


def _is_the_chip(obj, core):
    """Some tests model something that is not the chip on purpose: another
    number of machines, the chip as it was before it could look words up,
    before a host write waited or before a program could write the store,
    a store whose memory the test has broken. There is no Verilog of
    those."""
    if (core.n_sm, core.fifo_depth, core.imem_size) != (4, 4, 32):
        return False
    if getattr(obj, "set_by_hand", False):      # the test says so itself: it sets state past the host's bus
        return False
    if obj is not core and (not obj.lookup or not obj.waits or not obj.writes or type(obj.mem) is not list):
        return False
    return True


def _send(obj, core, pads_in, bus, mid, answer):
    entry = live.get(id(obj))
    if entry is None:
        if not _is_the_chip(obj, core):
            totals["other"] += 1             # nothing to replay it on
            entry = live[id(obj)] = [None, 0, obj]
        else:
            proc = subprocess.Popen([SIM], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            entry = live[id(obj)] = [proc, 0, obj]
    if entry[0] is None:
        return
    if obj is core and bus is not None and _store.STORE_PTR <= bus[1] <= _store.STREAM_RX:
        # a chip modelled without its store, asked for one of the store's registers: from
        # here on it is not the chip (the Verilog has the store), so it is left out
        entry[0].kill()
        entry[0].wait()
        entry[0] = None
        totals["other"] += 1
        return
    flags, addr, data = 0, 0, 0
    if mid is not None:
        flags |= 1
    if bus is not None:
        addr = bus[1]
        if bus[0] == "w":
            flags |= 2
            data = bus[2] & 0xFFFFFFFF
        else:
            flags |= 4
            if answer is not None:
                flags |= 8
                data = answer & 0xFFFFFFFF
    try:
        entry[0].stdin.write(struct.pack("<HHBBIHBxxx", pads_in & 0xFFFF, (mid or 0) & 0xFFFF, flags, addr, data,
                                         core.pads_out, core.pads_oe))
    except BrokenPipeError:                  # the simulation has stopped: it found a difference
        pass
    entry[1] += 1


_store_init = _store.MimicStore.__init__
_store_step = _store.MimicStore.step
_core_step = _model.Mimic.step


def store_init(self, *args, **kwargs):
    _store_init(self, *args, **kwargs)
    self.core._replayed_through_its_store = True


def store_step(self, pads_in=0, bus=None, mid=None):
    answer = _store_step(self, pads_in, bus, mid)
    _send(self, self.core, pads_in, bus, mid, answer)
    return answer


def core_step(self, pads_in=0, bus=None, mid=None):
    answer = _core_step(self, pads_in, bus, mid)
    if not getattr(self, "_replayed_through_its_store", False):       # a chip modelled without its store
        _send(self, self, pads_in, bus, mid, answer)
    return answer


_store.MimicStore.__init__ = store_init
_store.MimicStore.step = store_step
_model.Mimic.step = core_step


def _finish():
    for key in list(live):
        proc, clocks, _ = live.pop(key)
        if proc is None:
            continue
        try:
            proc.stdin.close()
        except BrokenPipeError:
            pass
        said = proc.stdout.read().decode().strip()
        proc.wait()
        done.append((clocks, proc.returncode, said))


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    done.clear()
    outcome = yield
    _finish()
    clocks = sum(c for c, _, _ in done)
    totals["tests"] += 1
    totals["models"] += len(done)
    totals["clocks"] += clocks
    bad = [said for c, rc, said in done if rc != 0 or said != "%d clocks identical" % c]
    if LOG:
        with open(LOG, "a") as f:
            f.write("%s\t%d\t%d\t%s\n" % (item.nodeid, len(done), clocks, "DIFFERENT: " + bad[0] if bad else "identical"))
    if bad and outcome.excinfo is None:
        outcome.force_exception(AssertionError("the Verilog differs from the model: " + bad[0]))


def pytest_terminal_summary(terminalreporter):
    terminalreporter.write_line("replayed on the Verilog: %(tests)d tests, %(models)d chips, %(clocks)d clocks" % totals
                                + (" (%(other)d models that a test made different from the chip were left out)" % totals
                                   if totals["other"] else ""))
