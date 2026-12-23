# SPDX-License-Identifier: Apache-2.0
"""Independent digital edge perturbation during the tracking job. No chip model."""
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from check_forward import ACK, DM, DP, PAIR, stimulus
from check_skew import RATES, PHASES
from later import check_input, digest, need
from tracking_probes import ACTIVE, START, RATES as REFERENCES, verify


FAULTS = ("clean", "eth", "usb", "both")
SHAPES = ("alternating", "polarity", "scrambled")
WINDOW = 16*START, 16*(START+ACTIVE)
KEEP = bytes(x & ~PAIR for x in range(256))


def perturb(symbols, shape):
    """Displacements in 32nds of one chip cycle, applied to symbol boundaries."""
    if shape == "reference":
        return [0]*len(symbols)
    if shape == "alternating":
        signs = [i & 1 for i in range(len(symbols))]
    elif shape == "polarity":
        signs = [int(bool(x & (1 << DP))) for x in symbols]
    elif shape == "scrambled":
        # A fixed sign per symbol, shared by all four fault cases.
        signs = [sha256(str(i).encode()).digest()[0] & 1 for i in range(len(symbols))]
    else:
        raise ValueError(shape)
    return [6 if bit else -6 for bit in signs]


def drive(template, symbols, jitter, ppm, phase, acknowledge):
    """Sample both halves. Predict ACK from the first rising sample of DATA EOP."""
    rate = 1000000 + ppm
    boundaries = [(333*32 + phase + j)*rate + i*128000000 for i, j in enumerate(jitter)]
    need(all(t % (16*rate) for t in boundaries), "Transition exactly on a sample")
    half = [t//(16*rate)+1 for t in boundaries]
    incoming = bytearray([1 << DP])*(2*ACTIVE)
    for a, b, value in zip(half, half[1:]+[2*ACTIVE], symbols, strict=True):
        need(a < b <= len(incoming), "Edge order")
        incoming[a:b] = bytes([value])*(b-a)
    data = bytearray(template)
    lo, hi = WINDOW

    def overlay(pos, values):
        lane = slice(lo+pos, hi, 16)
        fixed = data[lane].translate(KEEP)
        # Each vector contains only the two bus bits.
        data[lane] = (int.from_bytes(fixed, "little") |
                      int.from_bytes(values, "little")).to_bytes(ACTIVE, "little")

    overlay(0, incoming[1::2])
    overlay(2, incoming[::2])
    gap = None
    if acknowledge:
        need(list(symbols[-3:]) == [0, 0, 1 << DP], "DATA EOP")
        # Two sync flops and 18 further clocks to J. K follows one cycle later.
        first = half[-3]//2 + 20
        gap = Fraction(2*first+3, 2) - Fraction(boundaries[-1], 32*rate)
        need(8 <= gap <= 26, "ACK timing")
        out = bytearray([1 << DP])*ACTIVE
        out[first+1:first+77] = bytes(v << DM for v in ACK for _ in range(4))
        oe = bytearray(ACTIVE)
        oe[first:first+77] = bytes([PAIR])*77
        need(len(out) == len(oe) == ACTIVE, "ACK length")
        overlay(10, out)
        overlay(12, oe)
    need(data[:lo] == template[:lo] and data[hi:] == template[hi:], "Changed bus traffic")
    return data, gap


def run(chip, fw, root, *, quick=False):
    check_input(chip, "base")
    original = verify(fw, root)
    binary = chip / "verif/replay/obj_dir/Vreplay_top"
    report = dict(tree=original["tree"], simulator=digest(binary), offset=333, silent=ACTIVE,
                  peak_in_32nds=6, references=0, cases={})
    for key in FAULTS:
        template = (root/("0-"+key)/"job.bin").read_bytes()
        symbols = stimulus(333, key)[2][::4]
        ack = key in ("clean", "eth")
        for ppm, phase in REFERENCES:
            baseline, _ = drive(template, symbols, perturb(symbols, "reference"), ppm, phase, ack)
            need(baseline == (root/f"{ppm}-{key}/job.bin").read_bytes(), "Different reference " + key)
            report["references"] += 1
        clocks = len(template)//16
        block = report["cases"][key] = {}
        for shape in SHAPES:
            jitter = perturb(symbols, shape)
            h, samples, gaps = sha256(), 0, []
            cases = REFERENCES if quick else [(p, t) for p in RATES for t in PHASES]
            for ppm, phase in cases:
                data, gap = drive(template, symbols, jitter, ppm, phase, ack)
                result = subprocess.run([binary], input=data, stdout=subprocess.PIPE)
                need(result.returncode == 0 and result.stdout == f"{clocks} clocks identical\n".encode(),
                     f"Mismatch on {key} {shape} {ppm} {phase} {result.stdout[:220]!r}")
                h.update(data)
                samples += 1
                if ack:
                    gaps.append(gap)
            row = block[shape] = dict(jobs=samples, clocks=samples*clocks, trace_sha256=h.hexdigest())
            if ack:
                row.update(min_gap=float(min(gaps)), max_gap=float(max(gaps)))
            print(key, shape, samples, file=sys.stderr, flush=True)
    total = [v for group in report["cases"].values() for v in group.values()]
    need(report["references"] == 12 and all(v["jobs"] == (3 if quick else 240) for v in total),
         "Incomplete sweep")
    return dict(**report, clocks=sum(t["clocks"] for t in total), quick=quick)


if __name__ == "__main__":
    need(__debug__ and sys.argv[4:] in ([], ["--quick"]), "Supply circuit, image and probes")
    print(json.dumps(run(*(Path(p).resolve() for p in sys.argv[1:4]), quick=len(sys.argv)>4), indent=2))
