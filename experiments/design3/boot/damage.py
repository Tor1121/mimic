# SPDX-License-Identifier: Apache-2.0
"""Change one response. Require silence and explicit fault status in the RTL."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
import subprocess

from examine import inspect, read, usb_remainder

RECORD = "<HHBBIHB3x"
PAD = tuple(pack(RECORD, level << 2, 0, 0, 0, 0, 8, 0) for level in range(4))
# With the timer still live the last tick leaves IRQ 1 set as well as the fault.
STATUS = pack(RECORD, 8, 0, 12, 4, 0x42, 8, 0)


def encode(pid, payload=None, *, damage_crc=False, omit_stuff=False):
    """One bit per element until the last step. CRC covers only the payload."""
    def bits(raw):
        return [b >> k & 1 for b in raw for k in range(8)]

    incoming = bits([0x80, pid])
    if payload is not None:
        body = bits(payload)
        remainder = usb_remainder(body, 16, 0xa001) ^ int(damage_crc)
        incoming += body+bits(remainder.to_bytes(2, "little"))
    out, state, ones, skipped = [], 2, 0, False
    for bit in incoming:
        if not bit:
            state ^= 3
        out.extend([state]*4)
        ones = ones+1 if bit else 0
        if ones == 6:
            if omit_stuff and not skipped:
                skipped = True
            else:
                state ^= 3
                out.extend([state]*4)
            ones = 0
    assert not omit_stuff or skipped
    return bytes(out+[0]*8+[2]*4)


def mutations(trace, entries, setup):
    """The chip may never acknowledge a wrong reply, even once."""
    edited = stuffed = missing = 0
    for i, p in enumerate(entries[:-4]):
        if p["source"] != "device":
            continue
        k, end = p["k"]+setup, p["end"]+setup
        levels = bytes(x >> 2 for x in trace[16*k:16*end:16])
        prefix = trace[:16*k]
        def case(name, wave):
            assert wave != levels
            tail = len(trace)//16-k-len(wave)
            assert tail > 0
            # Retain all setup and earlier traffic, substitute this response
            # and thereafter a released bus. Any further drive fails replay.
            return (f"{i:02d}-{name}", prefix+b"".join(PAD[v] for v in wave)+PAD[2]*tail+STATUS)
        yield case("silence", b"")
        missing += 1
        if p["name"] == "ACK":
            assert encode(0xd2) == levels
            yield case("nak", encode(0x5a))
        else:
            pid = {"DATA0": 0xc3, "DATA1": 0x4b}[p["name"]]
            data = bytes.fromhex(p["value"])
            clean = encode(pid, data)
            assert clean == levels
            yield case("toggle", encode(pid ^ 0x88, data))
            yield case("crc", encode(pid, data, damage_crc=True))
            if len(clean) > (len(data)+4)*32+12:
                yield case("stuff", encode(pid, data, omit_stuff=True))
                stuffed += 1
            for j in range(len(data)):
                changed = data[:j]+bytes([data[j]^1])+data[j+1:]
                yield case(f"valid-crc-{j}", encode(pid, changed))
                edited += 1
        if i in (3, 5, 45):
            for name, offset, value in (("sync", 4, 1), ("se1", 32, 3),
                                        ("se0-1", -12, 1), ("se0-2", -8, 2),
                                        ("end-k", -4, 1), ("end-se0", -4, 0)):
                change = bytearray(levels)
                change[offset:offset+4 if offset != -4 else None] = bytes([value]*4)
                yield case(name, bytes(change))
    assert missing == 15 and edited == 43 and stuffed > 0


def check(sim, raw):
    p = subprocess.run([str(sim.resolve())], input=raw, capture_output=True)
    wanted = f"{len(raw)//16} clocks identical\n".encode()
    if p.returncode or p.stdout != wanted:
        raise ValueError((p.stdout+p.stderr).decode(errors="replace")[:350].strip())


def sweep(host, device, sim, report, *, prefix=""):
    summary, entries = inspect(host, device, report=report, quick=True)
    cases, failures = {}, {}
    check(sim, host)
    check(sim, device)
    for name, trial in mutations(host, entries, summary["host"]["setup"]):
        if prefix and not name.startswith(prefix):
            continue
        assert name not in cases
        try:
            check(sim, trial)
        except ValueError as error:
            failures[name] = str(error)
            print(name, failures[name], flush=True)
        else:
            cases[name] = sha256(trial).hexdigest()
            print(name, "silent, IRQ 0x42", flush=True)
    assert cases or failures
    return dict(inputs=[summary[k]["replay_sha256"] for k in ("host", "device")],
                controls=(len(host)+len(device))//16, clocks_per_edit=len(host)//16+1,
                silent=cases, failed=failures)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("host", type=Path)
    cli.add_argument("device", type=Path)
    cli.add_argument("sim", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--report", default="7fc3ff018000a601")
    cli.add_argument("--prefix", default="")
    args = cli.parse_args()
    result = sweep(read(args.host), read(args.device), args.sim, args.report, prefix=args.prefix)
    with args.out.open("x") as stream:
        print(json.dumps(result, indent=2), file=stream)
    print(len(result["silent"]), "silent,", len(result["failed"]), "failed")
    assert not result["failed"]
