"""The bench of the documents, `mimic.sim.Sim`, is the whole chip: it has
the store. And the example of docs/registers.md is run as it is printed."""
import contextlib
import io
import pathlib
import re

from mimic import regs as R
from mimic.sim import Sim
from mimic.store import MimicStore, StoreHost

ROOT = pathlib.Path(__file__).resolve().parents[2]


def test_the_example_of_the_registers_page():
    text = (ROOT / "docs" / "registers.md").read_text()
    code = re.search(r"\*\*From a script\.\*\*.*?```python\n(.*?)```", text, re.S).group(1)
    printed = io.StringIO()
    scope = {}
    with contextlib.redirect_stdout(printed):
        exec(compile(code, "docs/registers.md", "exec"), scope)
    assert printed.getvalue().strip() == "True"
    sim, table = scope["sim"], scope["table"]
    shown = []
    for v in sim.out:
        if not shown or v >> 8 != shown[-1]:
            shown.append(v >> 8)
    assert shown[1:] == [table[y] for y in range(20, -1, -1)]   # every byte it asked for, in order
    assert 0x1F == R.STREAM_RX and (30, 27) == (R.STREAM_LOOK_LSB, R.STREAM_BYTES_LSB)


def test_the_bench_has_the_store():
    sim = Sim()
    assert isinstance(sim.model, MimicStore) and isinstance(sim.host, StoreHost)
    sim.host.store_write(100, [1, 2, 3])
    assert sim.host.store_read(100, 3) == [1, 2, 3]
    over_spi = Sim(spi=True)
    over_spi.host.store_write(1000, [0xBEEF, 0xCAFE])
    assert over_spi.host.store_read(1000, 2) == [0xBEEF, 0xCAFE]


def test_the_bench_without_it():
    sim = Sim(store=False)
    assert not isinstance(sim.model, MimicStore) and not hasattr(sim.host, "store_write")
    sim.bus.write(R.STORE_PTR, 5)
    assert sim.bus.read(R.STORE_PTR) == 0                       # an address nobody answers
