# SPDX-License-Identifier: Apache-2.0
"""Replay the nominal tracking command on actual RTL with only Git, Python and Icarus."""
from argparse import ArgumentParser
from binascii import crc32
import gzip
from hashlib import sha256
import json
from pathlib import Path
from struct import iter_unpack
import subprocess

from stage import create, stage

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE / "evidence"
LIVE = slice(541, 541+8788)


def need(condition, message):
    if not condition:
        raise ValueError(message)


def trace(name, expected):
    raw = gzip.decompress((EVIDENCE / "silent" / (name+".bin.gz")).read_bytes())
    need(sha256(raw).hexdigest() == expected, "Changed " + name)
    rows = list(iter_unpack("<HHBBIHBxxx", raw))
    need(len(rows[LIVE]) == 8788 and all(x[2] == 1 for x in rows[LIVE]), "Host access")
    return raw, rows


def simulate(chip, out, form, top, raw, latch):
    out.mkdir()
    src = chip/"src"
    rtl = ["mimic_"+m+".v" for m in ("core", "sm", "fifo", "cfg", "seq", "crc", "mrx", "store")]
    defines = ["-DE2_LATCH_TRACE"] if latch else []
    if form == "disabled":
        defines.append("-DE2_CONTROL")
    subprocess.run(["iverilog", "-g2012", "-s", top, *defines, "-I"+str(src), "-o", "test.vvp",
                    HERE/(top+".sv"), chip/"verif/replay/replay_top.v", *(src/x for x in rtl)],
                   cwd=out, check=True)
    with (out/"job.hex").open("x") as f:
        for i in range(0, len(raw), 16):
            print(raw[i:i+16][::-1].hex(), file=f)
    log = subprocess.check_output(["vvp", "test.vvp"], cwd=out, text=True)
    (out/"replay.log").write_text(log)
    return log.splitlines()[0]


def check_command(out, rows, reference):
    # Decode the actual shift inputs and compare with the checked UART waveform.
    data = (out/"shifts.txt").read_bytes()
    need(sha256(data).hexdigest() == reference["shifts_sha256"], "Different shift record")
    shifts = [list(int(v, 16 if 5<=i<=8 else 10) for i,v in enumerate(line.split()))
              for line in data.splitlines()]
    common = [r[0] for r in shifts if r[1] and r[2]]
    need((len(common), common[0], common[-1]) == (99, 1093, 3205), "Missing concurrency")
    streams = []
    for lane, count in enumerate((544, 528)):
        active = [r for r in shifts if r[1+lane]]
        need(len(active) == count and active[-1][9+lane] == 1, "Incorrect CRC verdict")
        bits = [r[3+lane] for r in active]
        streams.append(bytes(sum(x<<k for k,x in enumerate(bits[i:i+8])) for i in range(0,count,8)))
    eth, usb = streams
    need(crc32(eth) == 0x2144df1c, "Ethernet check failed")
    remainder = 0xffff
    for byte in usb:
        remainder ^= byte
        for _ in range(8):
            remainder = (remainder>>1) ^ (0xa001 if remainder & 1 else 0)
    need(remainder == 0xb001, "USB check failed")
    payload = usb[:-2]
    wire = [1]*8788
    for i, byte in enumerate(payload):
        k = 2966 + 81*i + 2*(i//4)
        wire[k:k+80] = [b for b in [0, *((byte>>j)&1 for j in range(8)), 1] for _ in range(8)]
    need(wire == [(row[5]>>8)&1 for row in rows[LIVE]], "Serial command differs from USB")
    need([i for i,r in enumerate(rows[LIVE]) if r[6]] == list(range(2697,2774)), "ACK window")
    return dict(common_edges=len(common), first_common=common[0], last_common=common[-1],
                usb_bytes_sent=len(payload), command_sha256=sha256(payload).hexdigest())


def run(work, latch):
    info = json.loads((EVIDENCE/"tracking-probes.json").read_text())
    reference = info["checks"]["0-clean"]
    one_sha = "82dcb5266a37ba50f422aaaede4bfedea0acfddf9c724144bf4df94314a6852d"
    one, a = trace("one", one_sha)
    two, b = trace("two", reference["trace_sha256"])
    need(len(a) == 9405 and len(b) == 9407, "Truncated job")
    need([x[:5] for x in a[LIVE]] == [x[:5] for x in b[LIVE]], "Different wire stimulus")
    changes = [(i, x[2:5], y[2:5]) for i, (x,y) in enumerate(zip(a,b)) if i < LIVE.start and x != y]
    need(changes == [(3, (3,99,0), (3,99,4)), (4, (13,99,0), (13,99,4)),
                     (254, (3,16,0x7076), (3,16,0x707a))], "Unexpected control change")
    work.mkdir()
    create(work/"e1", "e1")
    stage(work/"e2", tracking=True)
    # Both staging functions also validate each intermediate tree and patch.
    results = {}
    for name, chip in (("original", "e1"), ("disabled", "e2")):
        results[name] = simulate(work/chip, work/name, name, "primary", one, latch)
    need(results["original"] == results["disabled"], "Control differs")
    results["enabled"] = simulate(work/"e2", work/"enabled", "enabled", "coincident", two, latch)
    return dict(storage="latch" if latch else "flop", jobs=results, host_silent_clocks=8788,
                single_sha256=one_sha, dual_sha256=reference["trace_sha256"],
                **check_command(work/"enabled", b, reference))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--latch", action="store_true")
    args = parser.parse_args()
    result = run(args.work.resolve(), args.latch)
    (args.work/"result.json").write_text(json.dumps(result, indent=2)+"\n")
    print(json.dumps(result, indent=2))
    print("Does not check physical hardware or timing.")
