# SPDX-License-Identifier: Apache-2.0
"""Check generated defaults, relocation, float conversion and unedited examples."""
import ctypes as C
import json
import os
from pathlib import Path
from struct import pack, unpack
import subprocess

import pytest
from mimic import regs as R
from mimic.host import SMConfig
from mimic.sim import Sim

import sdk_loader as loader
import sdk_reference


@pytest.fixture(scope="module")
def reference(tmp_path_factory):
    folder = tmp_path_factory.mktemp("sdk_reference")
    libs = sdk_reference.build(folder)
    image = folder / "fixture.json"
    subprocess.run([os.environ["PIOASM"], "-v", "0", "-o", "json", folder / "fixture.pio",
                    image], check=True)
    return libs, image


def test_dividers(reference):
    libs, _ = reference
    # All 256 half-way points per exponent, at the nearest representable
    # binary32 and either neighbour. Include exact fractional values too.
    inputs = {1.0, 65536.0, 65536 - 1 / 256}
    for exponent in range(16):
        for frac in range(256):
            x = 2**exponent + frac / 256
            inputs.add(x)
            center, = unpack("=I", pack("=f", x + 1 / 512))
            for k in (-1, 0, 1):
                v, = unpack("=f", pack("=I", center + k))
                if 1 <= v <= 65536:
                    inputs.add(v)
    for nearest, ref in enumerate(libs):
        for value in inputs:
            fields = loader.sdk_divider(value, nearest=nearest)
            expected = ref.divider(value)
            assert SMConfig().set_clkdiv_int_frac(*fields).clkdiv == expected, (nearest, value)
    print(f"{len(inputs)} distinct values x two SDK rounding modes")
    assert loader.sdk_divider(1 + 1 / 512) == (1, 1)
    assert SMConfig().set_clkdiv(1 + 1 / 512).clkdiv == 1 << 16
    assert loader.sdk_divider(65536) == (0, 0)
    for bad in (0.999, 65536.1, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            loader.sdk_divider(bad)


def test_placement_and_registers(reference):
    (_, ref), image = reference
    data = json.loads(image.read_bytes())
    for name in ("tx_shell", "receiver"):
        # Occupy each possible high prefix plus each isolated slot.
        masks = {0, 0xffffffff, 0xaaaaaaaa, 0x13575cfc}
        masks.update(1 << i for i in range(32))
        masks.update((0xffffffff << i) & 0xffffffff for i in range(32))
        for used in masks:
            result = (C.c_uint32 * 36)()
            offset = ref.place(name == "receiver", used, result)
            if offset < 0:
                with pytest.raises(ValueError):
                    loader.convert(data, name, used=used)
                continue
            program = loader.convert(data, name, used=used)
            assert program.offset == offset and not program.mask & used
            cfg = program.config
            registers = (cfg.clkdiv, cfg.execctrl, cfg.shiftctrl, cfg.pinctrl)
            assert registers + program.words == tuple(result[:4 + len(program.words)])
        print(name, len(masks), "occupancy masks")
    assert loader.read(image, "tx_shell").labels == {"entry": 30}
    assert loader.read(image, "tx_shell", offset=6).words == (0xfc03, 0x6003, 0x0007)
    assert loader.read(image, "receiver").offset == 4


def test_rejections(reference):
    _, image = reference
    for name, opts in ((None, {}), ("missing", {}), ("tx_shell", {"offset": 30}),
                       ("receiver", {"offset": 3}), ("receiver", {"used": 16})):
        with pytest.raises(ValueError):
            loader.read(image, name, **opts)
    for change in ({"pioVersion": 1}, {"clockDiv": {"int": 0, "frac": 1}},
                   {"fifoConfig": "PIO_FIFO_JOIN_TXPUT"}, {"in": {"pinCount": 8}},
                   {"setCount": 6}, {"instructions": [{"hex": "001f"}]}):
        doc = json.loads(image.read_bytes())
        doc["programs"][0].update(change)
        with pytest.raises(ValueError):
            loader.convert(doc, "tx_shell")


def test_installer(reference):
    _, image = reference
    sim = Sim()
    host = sim.host
    program = loader.read(image, "tx_shell")
    program.config.set_out_special(True, True, 2)
    with pytest.raises(RuntimeError, match="pio_compat"):
        program.install(host, 1)
    host.pio_compat(outputs=True)
    program.install(host, 1, shared=True, entry="entry")
    assert sim.bus.read(R.sm_reg(1, R.SM_ADDR)) == 30
    assert sim.bus.read(R.CTRL) == 0
    for sm in (0, 2, 3):
        assert host.read_program(sm, 3, program.offset) == list(program.words)
    program.install(host, 1)
    host.put(1, 6)
    host.enable_in_sync(2)
    sim.run(32)
    assert sim.out[-4:] == [2] * 4 and sim.oe[-4:] == [3] * 4
    with pytest.raises(RuntimeError, match="stop the target"):
        program.install(host, 1)
    with pytest.raises(RuntimeError, match="stop the target"):
        program.install(host, 0, shared=True)


def test_squarewave():
    sim = Sim()
    path = Path(os.environ["PIO_EXAMPLES"]) / "squarewave/squarewave.pio"
    program = loader.read(path)
    assert program.offset == 28 and program.words[-1] == 29
    program.config.set_set_pins(2, 1)
    program.install(sim.host, 0)
    sim.host.enable_in_sync(1)
    sim.run(17)
    assert sim.wave(2)[-17:] == [0] + [1, 1, 0, 0] * 4
    assert sim.oe[-17:] == [4] * 17


def test_pwm():
    # Standard PWM example. Supply one duty word and let PULL NOBLOCK
    # recycle X twice. The period is ISR + 1, three ticks per count
    # plus the three setup instructions in each period.
    sim = Sim()
    host = sim.host
    program = loader.read(Path(os.environ["PIO_EXAMPLES"]) / "pwm/pwm.pio")
    program.config.set_sideset_pins(2)
    host.sm_set_pindirs(0, 4, 4)
    program.install(host, 0)
    host.put(0, 3)
    host.sm_exec(0, 0x80a0)       # PULL
    sim.run(1)
    host.sm_exec(0, 0xa0c7)       # MOV ISR, OSR
    sim.run(1)
    host.put(0, 2)
    host.enable_in_sync(1)
    sim.run(45)
    assert sim.wave(2)[-45:] == ([0] * 7 + [1] * 8) * 3
    assert sim.oe[-45:] == [4] * 45
    assert sim.bus.read(R.FDEBUG) & (1 << R.FDEBUG_TXSTALL_LSB)
