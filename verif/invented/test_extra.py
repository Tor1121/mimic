"""The extra test must see both ends pulling a wire at once, where the scored test does not."""
from pathlib import Path
import sys
import types
from zipfile import ZipFile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extra  # noqa: E402


@pytest.fixture(scope="module")
def bundle(tmp_path_factory):
    folder = tmp_path_factory.mktemp("sheets")
    ZipFile(extra.HERE / "sealed/hidden-v3.zip").extractall(folder)
    engine, = folder.rglob("engine.py")
    return engine.parent


def peer(at):
    """The inventor's own device. It also pulls wire A low from 300 to 600 ns into the request `at`."""
    class Child:
        process = types.SimpleNamespace(poll=lambda: 0)

        def __init__(self, candidate, phase, wires, stderr=None):
            import link
            from engine import specs
            self.device, self.pull, self.starts = link.Device(specs[4]), [], 0
            self.quiet, self.last = specs[4].quiet, 0

        def step(self, now, changes, wake):
            if self.pull and self.pull[0][0] == now:
                out, after = {"A": self.pull.pop(0)[1]}, self.device.next_own
                return out, self.pull[0][0] if self.pull else after
            out, after = self.device.step(now, changes, wake)
            if changes and now - self.last >= self.quiet:
                self.starts += 1
                if self.starts == at:
                    self.pull = [(now + 300, 0), (now + 600, None)]
                    self.device.next_own = after
                    return out, now + 300
            if changes:
                self.last = now
            return out, after

        def close(self):
            return 0
    return Child


@pytest.mark.parametrize("edits, at, reason", [
    ((), None, None), ((), 3, None),
    ((extra.WATCH, extra.VERDICT), None, None), ((extra.WATCH, extra.VERDICT), 3, "both ends at once")])
def test_both_ends_at_once(bundle, edits, at, reason):
    text = extra.changed("bench.py", *edits)
    bench = types.ModuleType("bench")
    bench.__file__ = str(extra.HERE / "bench.py")
    exec(compile(text, "bench.py", "exec"), bench.__dict__)
    bench.Child = peer(at)
    said, trace, _ = bench.trial(bundle, 4, 1, None)
    assert trace and (said is None if reason is None else said.startswith(reason))
