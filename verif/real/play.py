"""Run unchanged driver setup on the model, replay its bus on RTL, drain RX."""

import ast
import importlib.util
import os
from pathlib import Path
import struct
import subprocess
import sys
import numpy as np
from fetch import HERE, rows

EX = HERE.parents[1] / "sw/examples"
sys.path.insert(0, str(EX.parent))
from mimic.host import Host, ModelBus, SMConfig
from mimic.model import Mimic
from mimic.store import MimicStore, StoreHost, StoreBus
from mimic.asm import assemble
from mimic.drivers import (
    can,
    can_mixed,
    dali,
    dmx,
    i2c_clone,
    lin,
    midi,
    modbus,
    ps2,
    rc5,
    spi_target,
)


def program(name):
    return assemble((EX / (name + ".pio")).read_text())


def archive(name):
    d = next((HERE.parent / "heldout").glob("runs*/" + name))
    spec = importlib.util.spec_from_file_location(name, d / "driver.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, assemble((d / (name + ".pio")).read_text())


def setup(k, baud, second=False):
    def variant(name, base):
        if second:
            return assemble((HERE / "second" / (k + ".pio")).read_text())[name]
        return base[name]

    trace = bytearray()
    store = k in ("cec", "usb_power_delivery", "flexray", "qi")

    class Chip(MimicStore if store else Mimic):
        def step(self, pads_in=0, bus=None, mid=None):
            result = super().step(pads_in, bus, mid)
            op = 0 if bus is None else 1 if bus[0] == "w" else 2
            trace.extend(
                struct.pack(
                    "<HBBI",
                    pads_in,
                    op,
                    bus[1] if bus else 0,
                    (bus[2] if op == 1 else result or 0) & 0xFFFFFFFF,
                )
            )
            return result

    idle = dict(
        wiegand=3,
        qi=0,
        usb=2,
        flexray=512,
        gpib=65535,
        i2c=3,
        spi=4,
        ps2=3,
        dcf77=0,
        sirc=0,
        rc6=0,
        vpw=0,
        maple_bus=3,
        caliper=0,
    ).get(k, 1)
    h = Host(ModelBus(Chip(), pads=lambda: idle))
    if store:
        h = StoreHost(StoreBus(Chip(), pads=lambda: idle))
    sm = irq = 0
    clock = 40000000
    if k == "i2c":
        sm = 1
        i2c_clone.I2CListener(
            h, program("i2c_target")["i2c_watch"], program("i2c_clone")["i2c_listen"], 0
        )
    elif k == "spi":
        spi_target.SpiTarget(h, 0, variant("spi_target", program("spi_target")), 0, 3)
    elif k in ("uart", "nec"):
        if k == "uart":
            p = variant("uart_rx", program("uart_rx"))
            clock = baud * 8
            irq = 16
        else:
            p = assemble(
                (
                    Path(os.environ["PIO_EXAMPLES"])
                    / "ir_nec/nec_receive_library/nec_receive.pio"
                ).read_text()
            )["nec_receive"]
            clock = 160000
        h.load_program(p, 0)
        cfg = SMConfig.for_program(p).set_in_pins(0).set_jmp_pin(0)
        cfg.set_in_shift(True, k == "nec", 32)
        if k == "nec":
            cfg.set_clkdiv(9).set_fifo_join("rx")
        h.sm_init(0, cfg)
        h.set_enabled(1)
    elif k == "midi":
        clock, irq = 250000, 16
        midi.MidiIn(h, 0, program("uart_rx")["uart_rx"], 0, clock)
    elif k in ("lin", "modbus"):
        clock = baud * 8
        name = k + "_rx"
        (lin.LinRx if k == "lin" else modbus.ModbusRx)(h, 0, program(name)[name], 0, 1)
    elif k == "can":
        sm, clock = 1, baud * 16
        can.CanRx(h, 1, None, 1, 0, clock, baud, mixed=can_mixed.programs())
    elif k == "ps2":
        clock = 500000
        ps2.Ps2Host(h, 0, program("ps2_rx")["ps2_rx"], 0, clock)
    elif k == "dmx512":
        clock = 2000000
        dmx.DmxRx(h, 0, program("dmx_rx")["dmx_rx"], 0, clock)
    elif k == "dali":
        clock = 76800
        dali.DaliRx(h, 0, program("dali_rx")["dali_rx"], 0, 4)
    elif k == "rc5":
        clock = 36000
        rc5.Rc5Rx(h, 0, program("rc5")["rc5_rx"], 0, clock)
    elif k == "wiegand":
        from mimic.drivers.wiegand import WiegandController

        clock = 200000
        WiegandController(
            h, 0, program(k)["wiegand_rx"], 0, clock, bits=1 if second else 18
        )
    elif k == "qi":
        sm = 1
        d, ps = archive(k)
        d.LoadListener(h, ps["qi_listen"], 0)
    elif k == "sent":
        from mimic.drivers.sent import SentRx

        clock = 2000000
        SentRx(h, 0, program("fall_period")["fall_period"], 0, clock)
    elif k == "onewire":
        from mimic.drivers.onewire_device import OneWireDevice, rom_code

        clock = 1000000
        OneWireDevice(h, 0, program("onewire_device"), 0, clock, rom_code(1, 0))
    elif k == "usb":
        from mimic.drivers.usb_device import UsbDevice

        full = baud == 12000000
        sm, irq, clock = 1, 8, 48000000 if full else 24000000
        UsbDevice(h, program("usb_device"), int(full), clk_hz=clock, full_speed=full)
    elif k == "gpib":
        sm, clock = 1, 8000000
        d, ps = archive("ieee488")
        d.Gpib(h, ps).listen()
    elif k == "flexray":
        d, ps = archive(k)
        d.FlexRayRx(h, 0, 9, store_base=0, count=1000)
    elif k == "cec":
        clock, sm = 40000, 2
        d, ps = archive(k)
        d.Follower(h, ps, 0, 0, clock)
    elif k == "tdm_audio":
        d, ps = archive(k)
        d.TdmRx(h, 0, 0, channels=baud, block=16, word=16)
    elif k == "xy2-100":
        d, ps = archive(k)
        d.Head(h, ps, pins_data=(2,))
    elif k == "maple_bus":
        d, ps = archive(k)
        d.MapleRx(h, ps, sm=0)
    elif k == "vpw":
        clock = 1000000
        d, ps = archive("sae_j1850_vpw")
        d.Receiver(h, ps["vpw_rx"], pin=0, clk_hz=clock)
    elif k == "usb_power_delivery":
        sm = 2
        d, ps = archive(k)
        d.Port(h, ps)
    elif k in ("caliper", "dcf77", "em4100", "sirc", "rc6", "dsi", "am230x"):
        driver, progs = archive("ir_" + k if k in ("sirc", "rc6") else k)
        if k == "rc6":
            clock = 72000
            driver.Rc6Rx(h, progs, 0, sm=0, clk_hz=clock)
        else:
            name, cls, clock = {
                "caliper": ("caliper_rx", "Readout", 2000000),
                "em4100": ("em4100_reader", "Em4100Reader", 125000),
                "sirc": ("ir_sirc_rx", "SircRx", 40000),
                "dsi": ("dsi_rx", "DsiRx", 38400),
                "dcf77": ("dcf77_rx", "Dcf77Rx", 640),
                "am230x": ("am230x_host", "Am230xHost", 1000000),
            }[k]
            if second and k == "caliper":
                p = variant(name, progs)
                h.load_program(p, 0)
                cfg = (
                    SMConfig.for_program(p).set_in_pins(0).set_in_shift(True, False, 32)
                )
                cfg.set_watchdog(p.public["armed"], 14).set_fifo_join("rx")
                h.sm_init(0, cfg)
                h.set_enabled(1)
            else:
                getattr(driver, cls)(h, 0, variant(name, progs), 0, clock)
    else:
        raise KeyError(k)
    return trace, sm, irq, clock


def stimulus(k, config, t, v, second=False):
    hz, pins, baud, invert = config
    trace, sm, irq, clock = setup(k, baud, second)
    if k in ("spi", "i2c"):
        periods = np.diff(t[:-1][(v & 2 != 0) & (np.roll(v, 1) & 2 == 0)])
        if len(periods):
            clock = min(clock, round(20 * hz / max(1, np.percentile(periods, 5))))
    lengths = np.diff((t * clock + hz - 1) // hz)
    # In these programs a stable input settles to a level wait (or the
    # SPI deselected self-loop). Keep a generous settling interval.
    if k in ("uart", "midi", "i2c"):
        lengths = np.minimum(lengths, 128 if k != "i2c" else 24)
    if k == "spi":
        lengths = np.where(v & 4, np.minimum(lengths, 64), lengths)
    # Keep all transitions and 64 bit times or more of recessive/idle.
    # Both engines resynchronise at the next start. Retain divider phase.
    if k in ("can", "usb", "gpib", "onewire"):
        idle = {
            "can": 1,
            "usb": 1 if baud == 1500000 else 2,
            "gpib": 4096,
            "onewire": 1,
        }[k]
        settled = (v & idle) != 0 if k == "gpib" else v == idle
        lengths = np.where(settled & (lengths > 1040), 1024 + lengths % 16, lengths)
    return trace, sm, irq, clock, lengths


def run(k, config, t, v, second=False):
    trace, sm, irq, clock, lengths = stimulus(k, config, t, v, second)
    if k == "usb" and config[2] == 1500000:
        v = (v >> 1) | ((v & 1) << 1)
    if k == "flexray":
        v = v.astype("u2") << 9
    if k == "am230x":
        # Issue the same request on every subsequent long low.
        for i, (pad, n) in enumerate(zip(v, lengths)):
            if not pad and n >= 100:
                trace.extend(struct.pack("<HBBI", 0, 1, 0x26, 39))
                n -= 1
            trace.extend(struct.pack("<HBBI", pad, 3, 0, n))
    else:
        data = np.empty(
            len(v), dtype=[("pads", "<u2"), ("op", "u1"), ("addr", "u1"), ("n", "<u4")]
        )
        data["pads"], data["op"], data["addr"], data["n"] = v, 3, 0, lengths
        trace.extend(data.tobytes())
    if k in ("cec", "flexray", "qi"):
        trace.extend(
            struct.pack(
                "<HBBI", int(v[-1]), 4, 0, {"cec": 32, "qi": 640, "flexray": 0}[k]
            )
        )
    result = subprocess.run(
        [HERE / "obj_dir/Vreplay_top", str(sm), str(irq)]
        + (["store"] if k in ("cec", "flexray", "qi") else []),
        input=trace,
        check=True,
        stdout=subprocess.PIPE,
    )
    return f"{clock} {sum(map(int,lengths))}\n".encode() + result.stdout


def read(file):
    with np.load(file) as z:
        return ast.literal_eval(str(z["config"])), z["t"], z["v"]


def task(file):
    n = int(file.stem)
    k = plan[n]["protocol"]
    dest = file.with_suffix(".rtl")
    if dest.exists():
        return
    try:
        data = run(k, *read(file))
        dest.write_bytes(data)
        print(n, k, len(data), flush=True)
    except Exception as e:
        print("FAIL", n, k, repr(e), flush=True)


plan = list(rows())
if __name__ == "__main__":
    from multiprocessing import Pool

    work = Path(sys.argv[1]) / "work"
    files = [
        f for f in work.glob("*.npz") if plan[int(f.stem)]["protocol"] in sys.argv[2:]
    ]
    with Pool(3) as pool:
        pool.map(task, sorted(files, key=lambda f: f.stat().st_size), chunksize=1)
