"""Keep timestamped annotations in the external work directory."""

import os
from pathlib import Path
import subprocess
import tempfile
import sys
import numpy as np
from play import read, plan


def reference(kind, pins, baud):
    uart = f"uart:rx=0:baudrate={baud}"
    if kind in ("uart", "midi", "lin", "modbus"):
        return uart, "uart=rx-data:rx-start:rx-warning:rx-stop"
    if kind == "usb":
        speed = "low-speed" if baud == 1500000 else "full-speed"
        return (
            "usb_signalling:dm=0:dp=1:signalling=" + speed + ",usb_packet",
            "usb_packet=packet-setup:packet-out:packet-data0:packet-data1:crc5-err:crc16-err",
        )
    return {
        "wiegand": ("wiegand:d0=0:d1=1", "wiegand=bit"),
        "qi": ("qi:qi=0", "qi=byte-data:byte-error"),
        "mdio": ("mdio:mdio=0:mdc=1", "mdio=frame:frame-error"),
        "onewire": ("onewire_link:owr=0", "onewire_link=reset:bit:presence"),
        "gpib": (
            "ieee488:"
            + ":".join(f"dio{i+1}={i}" for i in range(8))
            + ":eoi=8:atn=9:ifc=10:ren=11:dav=12:nrfd=13:ndac=14:srq=15",
            "ieee488=raw",
        ),
        "flexray": ("flexray:channel=0", "flexray=data-byte:frame-crc:warning"),
        "i2c": (
            "i2c:scl=1:sda=0:address_format=unshifted",
            "i2c=start:repeat-start:address-read:address-write:data-read:data-write:ack:nack:warning",
        ),
        "spi": (
            "spi:clk=1:mosi=0"
            + (":cs=2" if len(pins) > 2 and pins[2] is not None else ""),
            "spi=mosi-data",
        ),
        "ps2": ("ps2:clk=1:data=0", "ps2=word:parity-err"),
        "dmx512": (
            "uart:rx=0:baudrate=250000:stop_bits=2,dmx512:show_zero=yes",
            "dmx512=databyte:startcode:error",
        ),
        "dali": ("dali:dali=0", "dali=raw:reply"),
        "caliper": ("caliper:clk=1:data=0", "caliper=measurement:warning"),
        "rc5": ("ir_rc5:ir=0", "ir_rc5=bit"),
        "rc6": ("ir_rc6:ir=0", "ir_rc6=bit"),
        "nec": ("ir_nec:ir=0", "ir_nec=bit:leader-code:warning"),
        "sirc": ("ir_sirc:ir=0:polarity=active-high", "ir_sirc=bit:start:warning"),
        "can": (
            f"can:can_rx=0:nominal_bitrate={baud}",
            "can=id:full-id:rtr:data:warning:eof",
        ),
        "em4100": ("em4100:data=0", "em4100=tag:rowparity-err:colparity-err"),
        "dsi": ("dsi:dsi=0", "dsi=raw"),
        "dcf77": ("dcf77:data=0", "dcf77=raw-bit:unknown-bit:warning"),
        "am230x": ("am230x:sda=0", "am230x=byte:checksum"),
        "tdm_audio": (f"tdm_audio:data=0:clock=1:frame=2:channels={baud}", "tdm_audio"),
        "xy2-100": ("xy2-100:sync=0:clk=1:data=2", "xy2-100=bit:warning"),
        "vpw": ("sae_j1850_vpw:data=0", "sae_j1850_vpw=byte:csum:warn"),
        "maple_bus": (
            "maple_bus:sdcka=0:sdckb=1",
            "maple_bus=size:source:dest:command:data:checksum:frame-error:checksum-error:size-error",
        ),
        "usb_power_delivery": (
            "usb_power_delivery:cc1=0",
            "usb_power_delivery=header:data:crc:warning:eop",
        ),
        "cec": ("cec:cec=0", "cec"),
    }[kind]


def decode(root, k, config, t, v, even=False, stack=False):
    hz, pins, baud, _ = config
    dec, ann = reference(k, pins, baud)
    if even:
        dec += ":parity=even"
    if stack:
        dec += "," + k
        ann = {
            "modbus": "modbus=sc-error:cs-error:sc-crc:cs-crc",
            "lin": "lin=error:inline_error",
        }[k]
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    env["SIGROKDECODE_DIR"] = str(root / "libsigrokdecode/decoders")
    with tempfile.NamedTemporaryFile(suffix=".bin") as f:
        for pad, n in zip(v, np.diff(t)) if len(v) < 1000 else []:
            while n > 0:
                f.write(pad.tobytes() * min(n, 1048576))
                n -= 1048576
        if len(v) >= 1000:
            np.repeat(v, np.diff(t)).tofile(f)
        f.flush()
        cmd = [
            "sigrok-cli",
            "-I",
            f"binary:numchannels={len(pins)}:samplerate={hz}",
            "-i",
            f.name,
            "-P",
            dec,
            "-A",
            ann,
            "--protocol-decoder-samplenum",
        ]
        r = subprocess.run(cmd, capture_output=True, env=env)
    if r.returncode or b"Traceback" in r.stderr or b"error" in r.stderr.lower():
        raise RuntimeError(r.stderr[-400:])
    return r.stdout


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    for f in sorted((root / "work").glob("*.npz"), key=lambda f: f.stat().st_size):
        n = int(f.stem)
        k = plan[n]["protocol"]
        dst = f.with_suffix(".ref")
        if sys.argv[2:] and k not in sys.argv[2:]:
            continue
        try:
            even = (
                "brainchild" in plan[n]["path"]
            )  # generator explicitly sets even parity
            if not dst.exists():
                data = decode(root, k, *read(f), even=even)
                dst.write_bytes(data)
                print(n, k, len(data), flush=True)
            extra = f.with_suffix(".stack")
            if k in ("lin", "modbus") and not extra.exists():
                extra.write_bytes(decode(root, k, *read(f), even=even, stack=True))
        except Exception as e:
            print("FAIL", n, k, repr(e), flush=True)
