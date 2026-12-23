# SPDX-License-Identifier: Apache-2.0
"""Apply bit errors to saved jobs and drive the compiled E2 RTL directly.

Re-encode after the flip, so changes in stuffing, transitions and jitter are
real. Freeze setup writes, pad outputs and enables. Predict the two variable
debug reads from the final Manchester midpoint and Ethernet remainder. No
E2 model generates answers for the damaged frames in this test.
"""
from binascii import crc32
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
from struct import iter_unpack, pack_into
import subprocess
import sys

from check_forward import DM, DP, HALF, PAIR, RD, TOKEN, TX, stimulus, symbols
from check_live import edges, usb
from later import check_input, digest, need

ROOT = Path(__file__).resolve().parent / "evidence/traces"
FIRST, SIZE = 516, 8788
SPAN = slice(FIRST*16, (FIRST+SIZE)*16)


def templates():
    result = {}
    summary = json.loads((ROOT/"summary.json").read_bytes())
    for name in ("clean", "eth", "usb", "both"):
        data = gzip.decompress((ROOT/name/"job.bin.gz").read_bytes())
        need(sha256(data).hexdigest() == summary[name]["trace_sha256"], "Changed template")
        active = list(iter_unpack("<HHBBIHBxxx", data[SPAN]))
        need(len(active) == SIZE and all(r[2] == 1 for r in active), "Unexpected host activity")
        need(sum(r[6] == PAIR for r in active) == (77 if name in ("clean", "eth") else 0),
             "Wrong ACK template")
        need(all(r[5] & (1 << TX) for r in active) == (name != "clean"), "Wrong release template")
        result[name] = data
    need(len({d[:SPAN.start] for d in result.values()}) == 1, "Different setup")
    return result


def pins(trace, ethernet, packet, case):
    wire = symbols(packet)
    need(usb.packet_bits([(v & 1, v >> 1) for v in wire]) == packet, "USB line coding")
    wave = bytes(v << DM for v in TOKEN + [2]*3 + wire for _ in range(4))
    posedge = bytearray([1 << DP]) * SIZE
    posedge[333:333+len(wave)] = wave
    negedge = bytearray(SIZE)
    stream = list(edges(ethernet, start=504.7, ppm=case.ethernet_ppm, jitter=case.jitter, seed=172))
    # The original sender advances transitions exactly on samples by 1 ps.
    times = ((round(ns*1000)//HALF+1, v) for ns, v in stream)
    last = level = 0
    for end, change in times:
        need(last <= end < 2 * SIZE, "Ethernet stimulus bounds")
        if level:
            for tick in range(last, end):
                (posedge if tick & 1 else negedge)[tick >> 1] |= 1 << RD
        last, level = end, change
    need(level == 0, "Missing idle")
    job = bytearray(trace)
    job[SPAN.start:SPAN.stop:16] = posedge
    job[SPAN.start+2:SPAN.stop:16] = negedge
    # The sender adds the high idle pulse if the last data level was low.
    # Locate the final data transition independently of the number of edges.
    last_bit = ethernet[-1] >> 7
    ns, end_bit = stream[-2 if last_bit else -3]
    nominal = 504.7 + (64 + 544 - .5) * 100 / (1 + case.ethernet_ppm / 1e6)
    need(abs(ns - nominal) <= case.jitter and end_bit == last_bit, "Missing last midpoint")
    half_tick = round(ns*1000)//HALF + 1
    # Pairs of samples (rise two clocks ago, fall one clock ago) become
    # visible at this edge. Then IN, JMP and nine stalled clocks through
    # watchdog expiry. PC 17..25 takes nine clocks to return to PC 0.
    # A valid frame takes two more through PC 26 and 28. PC 0/1 alternate.
    sampled = (half_tick + 3)//2
    good = crc32(ethernet[:-4]) == int.from_bytes(ethernet[-4:], "little")
    parked = sampled + 1 + 2 + 9 + 9 + 2*good
    pc = (SIZE + 1 - parked) % 2
    # MOV OSR, pins with input base 18 puts OK and the next outgoing bit
    # in positions 6 and 7. The reflected library result is complemented.
    status = 0x40121000 | (good << 6) | ((~crc32(ethernet) & 1) << 7)
    for index, address, value in ((1, 0x23, pc), (3, 0x2c, status)):
        start = SPAN.stop + index*16
        need(job[start+4:start+6] == bytes([13, address]), "Missing debug read")
        pack_into("<I", job, start+6, value)
    return job, len(wave)


def check(chip, *, reply=None):
    check_input(chip, "base")
    binary = chip / "verif/replay/obj_dir/Vreplay_top"
    traces = templates()
    frame, payload, original = stimulus(333, "clean")
    bits = usb.data("DATA0", payload)
    need(len(frame.rx) == 68 and len(bits) == 536 and frame.case.phase == 0, "Wrong lengths or phase")
    need(crc32(frame.rx[:-4]) == int.from_bytes(frame.rx[-4:], "little"), "Bad original Ethernet")
    clean, n = pins(traces["clean"], frame.rx, bits, frame.case)
    need(clean == traces["clean"] and n == len(original), "Changed stimulus")
    report = dict(simulator_sha256=digest(binary), silent_clocks=SIZE, rejected_controls={})

    def simulate(data, test, *, reject=False, track=None):
        if reply:
            data = reply(data)
        run = subprocess.run([binary], input=data, stdout=subprocess.PIPE, text=False)
        clocks = len(data)//16
        if reject:
            need(run.returncode == 1 and run.stdout.startswith(b"clock "), "Missed control")
            report["rejected_controls"][test] = int(run.stdout.split()[1].strip(b":"))
        else:
            need(not run.returncode and run.stdout == f"{clocks} clocks identical\n".encode(),
                 f"{test} failed at {run.stdout.decode().strip()}")
            if track is not None:
                track.update(data)
        return clocks

    for name, saved in traces.items():
        simulate(saved, name)
        if name != "clean":
            # Correct inputs must not be accepted against a rejection template.
            simulate(pins(saved, frame.rx, bits, frame.case)[0], name, reject=True)
    first = bytearray(frame.rx)
    first[0] ^= 1
    wrong, _ = pins(traces["eth"], first, bits, frame.case)
    # A fixed parked PC and fixed next bit fail on Ethernet bit zero.
    for index, label in [(1, "constant_pc"), (3, "constant_crc_bit")]:
        negative = bytearray(wrong)
        read = SPAN.stop + index*16 + 6
        negative[read:read+4] = traces["eth"][read:read+4]
        simulate(negative, label, reject=True)
        need(report["rejected_controls"][label] == FIRST + SIZE + index, label)
    for name, count in (("eth", 544), ("usb", 528), ("both", 544)):
        history = sha256()
        lengths = Counter()
        clocks = 0
        tested = [set(), set()]
        for i in range(count):
            packet = list(bits)
            raw = bytearray(frame.rx)
            if name != "usb":
                raw[i//8] ^= 1 << (i % 8)
                tested[0].add(i)
                need(crc32(raw[:-4]) != int.from_bytes(raw[-4:], "little"), "Still valid Ethernet")
            if name != "eth":
                # Permute positions for paired faults, covering all 528 at least once.
                j = i if name == "usb" else (5*i+17) % 528
                packet[8+j] ^= 1
                tested[1].add(j)
                need(usb.crc(packet[8:-16], 16, 0x8005) != packet[-16:], "Still valid USB")
            job, length = pins(traces[name], raw, packet, frame.case)
            lengths[length] += 1
            clocks += simulate(job, f"{name}[{i}]", track=history)
        need(tested == [set(range(544)) if name != "usb" else set(),
                        set(range(528)) if name != "eth" else set()], "Missing flips")
        report[name] = dict(jobs=count, clocks=clocks, locations=list(map(len, tested)),
                            usb_packet_clocks=dict(sorted(lengths.items())), sha256=history.hexdigest())
        print(name, count, "jobs passed", file=sys.stderr, flush=True)
    return report


if __name__ == "__main__":
    print(json.dumps(check(Path(sys.argv[1]).resolve()), indent=2))
