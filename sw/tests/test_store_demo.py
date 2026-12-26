"""sw/board/store_demo.py on the reference model behind its SPI port.

The script is what the owner of a board runs to see the store work on the
board: the memory itself, the two streams, looking up and pages. Here it
runs against the model, in two of the tests with every register access
taking as long as it takes a Pico (`PICO` clocks, 200 microseconds at
24 MHz), and against stores that are broken on purpose, each of which one
part of the script has to name."""
import pathlib
import shutil
import subprocess
import sys

import pytest

from mimic.asm import assemble
from mimic.sim import Sim

SW = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SW / "board"))

import store_demo      # noqa: E402

PICO = 4800                                # clocks for one register access from a Pico
QUICK = 16

SOURCE = """
.program hand_on
    pull block
    mov isr, osr
    push block

.program ask
    pull block      ; an address, from the host
    mov isr, osr
    push block      ; ask the store
    pull block      ; its answer
    mov x, osr
    irq wait 0      ; until the host has read X

.program first_page
    set x, 21
    set pins, 2
stay:
    jmp stay

.program second_page
    set y, 13
    irq wait 1
stay:
    jmp stay
"""


def desk(pause=QUICK):
    sim = Sim(spi=True)
    inner = sim.bus.xfer

    def xfer(tx):
        rx = inner(tx)
        sim.run(pause)
        return rx
    sim.bus.xfer = xfer
    return sim


def go(sim, **kw):
    lines = []
    return store_demo.run(sim.host, log=lines.append, **kw), lines


def test_the_programs_in_the_script_are_what_the_assembler_makes():
    made = assemble(SOURCE)
    for name in ("hand_on", "ask", "first_page", "second_page"):
        mine = getattr(store_demo, name.upper())
        assert list(mine.instructions) == list(made[name].instructions), name
        assert (mine.wrap_target, mine.wrap) == (made[name].wrap_target, made[name].wrap), name


@pytest.mark.parametrize("seed", [1, 2, 77])
def test_the_pattern_has_no_two_neighbours_alike_and_uses_every_bit(seed):
    p = store_demo.pattern(seed)
    assert len(p) == 1024 and all(a != b for a, b in zip(p, p[1:]))
    ones = zeros = 0
    for w in p:
        ones |= w
        zeros |= ~w
    assert ones == 0xFFFF and zeros & 0xFFFF == 0xFFFF          # every bit is seen as 1 and as 0


def test_every_part_is_correct_on_the_model():
    ok, lines = go(desk())
    assert ok, lines
    said = [line for line in lines if not line.startswith(("store_demo:", "sha256"))]
    assert [line.split(":")[0] for line in said] == ["memory", "streams", "look-up", "pages", "upper half"]
    assert all(line.endswith(": correct") for line in said)


@pytest.mark.parametrize("seed", [5, 1000])
def test_other_contents_and_other_addresses(seed):
    ok, lines = go(desk(), seed=seed, parts=("streams", "look-up", "pages"))
    assert ok, lines


@pytest.mark.parametrize("part,pause", [("streams", PICO), ("pages", PICO), ("look-up", PICO // 10)])
def test_at_a_pico_s_pace(part, pause):
    """200 microseconds for every register access, as from MicroPython.
    (Looking up at a tenth of that: it fills and reads the whole store,
    two thousand accesses, and would run for minutes here.)"""
    ok, lines = go(desk(pause), parts=(part,))
    assert ok, lines


def test_the_parts_in_any_order_and_twice():
    sim = desk()
    for parts in (("pages", "streams", "look-up"), ("look-up", "pages"), ("streams", "streams")):
        ok, lines = go(sim, parts=parts)
        assert ok, (parts, lines)


def test_it_leaves_the_chip_as_other_scripts_expect_it():
    sim = desk()
    assert go(sim, parts=("streams", "look-up", "pages"))[0]
    R = store_demo.R
    assert sim.bus.read(R.CTRL) & 0xF == 0 and sim.bus.read(R.IRQ) == 0
    assert sim.bus.read(R.STREAM_TX) >> 31 == 0 and sim.bus.read(R.STREAM_RX) >> 31 == 0
    assert sim.bus.read(R.PAGE_LOAD) & 0xF == 0


# ---------------------------------------------------------------- broken on purpose
def broken(fault):
    """A model whose store has one fault."""
    sim = desk()
    store = sim.model                       # the model of the whole chip is the store's model
    mem = store.mem
    if fault == "a stuck bit":
        class Stuck(list):
            def __setitem__(self, k, v):
                list.__setitem__(self, k, v | 0x0100 if k == 513 else v)
        store.mem = Stuck(mem)
    elif fault == "two words on one address":
        class Alias(list):
            def __setitem__(self, k, v):
                list.__setitem__(self, k & ~0x200, v)
            def __getitem__(self, k):
                return list.__getitem__(self, k & ~0x200 if isinstance(k, int) else k)
        store.mem = Alias(mem)
    elif fault == "a stuck bit in the second half":
        class Stuck(list):
            def __setitem__(self, k, v):
                list.__setitem__(self, k, v | 0x0100 if k == 513 else v)
        store.upper = Stuck(store.upper)
        store.set_by_hand = True            # not the chip any more: verif/replay leaves it out
    elif fault == "both halves on the same cells":
        store.upper = mem
        store.set_by_hand = True
    return sim


@pytest.mark.parametrize("fault", ["a stuck bit", "two words on one address",
                                   "a stuck bit in the second half", "both halves on the same cells"])
def test_a_broken_memory_is_named(fault):
    ok, lines = go(broken(fault), parts=("memory",))
    assert not ok
    assert "came back changed" in lines[-1] and "word " in lines[-1], lines


def test_a_chip_without_a_second_half_is_named():
    sim = desk()
    inner = sim.bus.write
    sim.bus.write = lambda addr, data: None if addr == store_demo.R.STORE_BANK else inner(addr, data)
    for part in ("memory", "upper half"):
        ok, lines = go(sim, parts=(part,))
        assert not ok and "did not accept" in lines[-1], lines


@pytest.mark.parametrize("user,name", [(2, "streams"), (3, "pages")])
def test_one_user_left_in_the_lower_half_is_named(user, name):
    """The host's selector works, and one of the other three does not."""
    sim = desk()
    sim.model.set_by_hand = True                # not the chip any more: verif/replay leaves it out
    sim.model._memory = (lambda inner: lambda who: sim.model.mem if who == user else inner(who))(sim.model._memory)
    ok, lines = go(sim, parts=("upper half",), tries=300)
    assert not ok and lines[-1].startswith("upper half, " + name), lines


def test_a_stream_that_stops_is_named():
    sim = desk()
    R = store_demo.R
    inner = sim.bus.write

    def write(addr, data):
        if addr == R.STREAM_TX and data >> 31:
            data = (data & ~(0x3FF << 16)) | (((data & 0x3FF) + 40) % 1024) << 16     # the stream ends twenty words early
        inner(addr, data)
    sim.bus.write = write
    ok, lines = go(sim, parts=("streams",), tries=300)
    assert not ok and "had not arrived" in lines[-1], lines


def test_a_look_up_that_answers_the_neighbour_is_named():
    sim = desk()
    R = store_demo.R
    inner = sim.bus.write

    def write(addr, data):
        if addr % 16 == R.SM_TXF and addr >= R.SM_BASE:
            data ^= 1                                           # the address the program asks for is one off
        inner(addr, data)
    sim.bus.write = write
    ok, lines = go(sim, parts=("look-up",))
    assert not ok and "the store holds" in lines[-1], lines


def test_a_page_that_is_not_there_is_named():
    sim = desk()
    R = store_demo.R
    inner = sim.bus.write

    def write(addr, data):
        if addr == R.SM_BASE + 2 * R.SM_STRIDE + R.SM_EXTCTRL:
            data &= ~(1 << R.EXTCTRL_PAGES_LSB)                 # the machine may not ask for a page
        inner(addr, data)
    sim.bus.write = write
    ok, lines = go(sim, parts=("pages",), tries=300)
    assert not ok and "never said it was there" in lines[-1], lines


def test_the_first_lines_name_the_files(tmp_path, monkeypatch):
    import hashlib
    for name in store_demo.FILES:
        src = SW / ("board" if "/" not in name else "") / name
        dst = tmp_path / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(src.read_bytes())
    monkeypatch.chdir(tmp_path)
    ok, lines = go(desk(), parts=())
    named = [line.split() for line in lines if line.startswith("sha256")]
    assert [n[2] for n in named] == list(store_demo.FILES)
    for _, digest, name in named:
        assert digest == hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()[:16], name


@pytest.mark.skipif(shutil.which("micropython") is None, reason="micropython not installed")
def test_the_script_is_micropython():
    """MicroPython reads the script and makes its patterns."""
    code = ("import sys; sys.path.insert(0, %r); sys.path.insert(0, %r); "
            "import store_demo; print(len(store_demo.pattern(1)), store_demo.pattern(1)[5])"
            % (str(SW / "board"), str(SW)))
    out = subprocess.run(["micropython", "-c", code], capture_output=True, text=True, timeout=60)
    assert out.stdout.split() == ["1024", str(store_demo.pattern(1)[5])], out.stdout + out.stderr
