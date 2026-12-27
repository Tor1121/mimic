import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
EXAMPLES = ROOT / "examples"


@pytest.fixture(scope="session")
def pico_loads():
    return {}


@pytest.fixture(params=[0, 0x50], ids=["compat00", "compat50"])
def pico_timing(request, monkeypatch, pico_loads):
    """Set timing before attaching any peers (some need a constructed bench)."""
    from mimic import regs as R
    from mimic.host import ModelBus
    from mimic.sim import Sim

    init = Sim.__init__
    mode = request.param
    loads = []

    def configure(sim, *args, **kwargs):
        init(sim, *args, **kwargs)
        bus = ModelBus(sim.model)
        bus.write(R.PIO_COMPAT, mode)
        assert bus.read(R.PIO_COMPAT) == mode
        # Observe the bus itself so direct writes such as HUB75's bit-plane
        # patches are included. Keep the trace of each chip separate.
        writes = []
        loads.append(writes)
        write = sim.model_bus.write

        def record(addr, data):
            if addr in (R.IMEM_PTR, R.IMEM_DATA):
                writes.append((addr, data))
            return write(addr, data)

        sim.model_bus.write = record

    monkeypatch.setattr(Sim, "__init__", configure)
    yield mode
    # Either order works. Selecting just one mode skips the pair comparison.
    key = request.node.nodeid.replace(f"compat{mode:02x}", "compat")
    assert loads == pico_loads.setdefault(key, loads)
