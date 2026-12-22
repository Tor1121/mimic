# SPDX-License-Identifier: Apache-2.0
"""Record both full-speed pairs at every clock. Also test two receiver cable faults."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from mimic import regs as R
from decode import decode, expect
from pair import boot, drive, trace, wire_trace
import quad


def window(wires):
    """Inputs begin at enable. A sample here is a level at the physical pad."""
    low = None
    for t in range(4, len(wires), 4):
        if t % 128 == 124:
            continue  # address reload
        if wires[t-2] & 4:
            low = 0
        elif low is not None:
            low += 1
            if low == 16:
                return t-2, (1+t//4) % 1024
    raise ValueError("no quiet interval")


def capture(reads):
    expect(reads[R.IRQ][0] & 0xe0 == 0xe0, "no trigger")
    expect(reads[R.FDEBUG] == [2 << R.FDEBUG_TXSTALL_LSB], "unexpected stall or FIFO error")
    pos = quad.chronological(reads[R.sm_reg(1, R.SM_DBG_Y)][0])
    return pos, bytes(quad.unpack(pos, reads[R.STORE_DATA]))


def feedback(raw, origin, close):
    # Reconstruct jumper levels independently from the recorder's output
    # pins. Rising edge t=2 launches address 1. It reaches the next input
    # edge after the modeled cable delay, and is sampled in SM1 at t=6.
    low, fixed = raw[4::7], raw[5::7]
    for t in range(3, close+5):
        k = origin+t
        address = (low[k] >> 4) | ((fixed[k] & 1) << 4)
        expect(address == ((t+1)//4) % 32, f"wrong jumper value at {t}")


def audit(seq, watch, raw, send, receive, report, delay, expected_error):
    fixed, answer, cable, frame = wire_trace(seq, watch, raw, report, quad=True)
    expect(not send.results(fixed), "extra reads")
    cursor, samples = capture(receive.results(answer))
    try:
        result = decode(samples)
    except ValueError as exc:
        if str(exc) != expected_error:
            raise
        result = dict(rejected=str(exc))
    else:
        expect(expected_error is None, "fault missed")
        expect(result["ethernet"]["report"] == report.hex(), "report mismatch")
    origin = watch - delay - 14
    close, position = window(cable[origin:])
    feedback(raw, origin, close)
    offset = origin + close - quad.DEPTH
    expect(cursor == position, f"SPI cursor {cursor}, expected {position}")
    expect(cable[offset:offset+quad.DEPTH] == samples, "history mismatch")
    if expected_error is None:
        expect(result["ethernet"]["frame"][0] == frame+watch-offset, "frame alignment")
    facts = dict(clocks=len(seq), boot=watch-delay, holdoff=delay, cursor=cursor,
                 history_start=offset-watch, recording=sha256(samples).hexdigest(),
                 result=result)
    return facts, samples, frame


def run(sim, folder, report, delay, case, change=None, replay=None):
    send, receive = boot(quad.arm)
    seq, watch = drive(send, receive, report, delay, change, 8 if case == "negative" else 12)
    inputs = "".join(f"{w:04x}\n" for w in seq).encode()
    folder.mkdir()
    (folder/"stim.hex").write_bytes(inputs)
    if replay is None:
        data = subprocess.run([sim, "--quad"], input=inputs, stdout=subprocess.PIPE, check=True).stdout
    else:
        data = Path(replay).read_bytes()
    (folder/"trace").write_bytes(data)
    raw = trace(data, len(seq))
    wanted = {"clean":None, "negative":"Ethernet differential levels", "coherent":"Ethernet FCS"}
    facts, samples, frame = audit(seq, watch, raw, send, receive, report, delay, wanted[case])
    facts.update(input_sha256=sha256(inputs).hexdigest(), trace_sha256=sha256(data).hexdigest())
    if change is not None:
        facts["changed"] = change
    (folder/"capture.raw").write_bytes(samples)
    (folder/"receipt.json").write_text(json.dumps(facts, indent=2)+"\n")
    return facts, frame, samples


def main():
    if not __debug__:
        raise SystemExit("Peer assertions must be enabled")
    p = ArgumentParser(description=__doc__)
    p.add_argument("sim", type=Path, help="two-package Verilator executable")
    p.add_argument("out", type=Path, help="fresh output directory")
    p.add_argument("--report", default="7fc3ff018000a601")
    p.add_argument("--delay", type=int, default=17123)
    p.add_argument("--replay", type=Path, help="recheck a clean text trace instead of running")
    args = p.parse_args()
    data = bytes.fromhex(args.report)
    args.out.mkdir()
    job = args.sim.resolve()
    clean, frame, good = run(job, args.out/"clean", data, args.delay, "clean", replay=args.replay)
    results = {"clean": clean}
    if args.replay is None:
        start, stop = (frame+(24*i+2)//5 for i in (52*8, 52*8+1))
        after = clean["history_start"]
        for key, last, mask in (("negative",start+1,8), ("coherent",stop,12)):
            trial, _, samples = run(job, args.out/key, data, args.delay, key, (start,last))
            difference = [(i+after,x ^ y) for i,(x,y) in enumerate(zip(good, samples, strict=True)) if x != y]
            expect(difference == [(t,mask) for t in range(start,last)], "unexpected wire change")
            results[key] = trial
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
