"""Public PIO input manifest, verified assembly and fixed stimulus profiles."""
import csv
import hashlib
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "sw"))
from mimic import asm


def declarations():
    with (HERE / "sources.csv").open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def fetch(entry, cache):
    repo, rev, path = entry["repository"], entry["commit"], entry["path"].split("#")[0]
    digest = entry["sha256"]
    local = cache / digest
    if local.exists():
        data = local.read_bytes()
    else:
        url = f"https://raw.githubusercontent.com/{repo}/{rev}/{path}"
        for attempt in range(3):
            try:
                with urllib.request.urlopen(url, timeout=25) as response:
                    data = response.read(1024*1024)
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(1 + attempt)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"SHA-256 mismatch at {repo}/{path}")
    if not local.exists():
        local.write_bytes(data)
    return digest, data.decode("utf8")


def assemble(cache):
    cache.mkdir(parents=True, exist_ok=True)
    entries = declarations()
    unique = {row["sha256"]: row for row in entries}
    with ThreadPoolExecutor(6) as pool:
        sources = dict(pool.map(lambda r: fetch(r, cache), unique.values()))
    result = {}
    for row in entries:
        i = int(row["id"])
        source = sources[row["sha256"]]
        line = int(row["path"].split("#L")[1])
        # As in #49, keep the global header and isolate each declaration
        # so a sibling using a newer ISA cannot break the whole file.
        lines = asm._strip_blocks(source).splitlines(keepends=True)
        starts = [j for j, s in enumerate(lines) if re.match(r"\s*\.program\b", s, re.I)]
        start = line-1
        end = (starts + [len(lines)])[starts.index(start)+1]
        try:
            p = asm.assemble_one("".join(lines[:starts[0]] + lines[start:end]))
        except asm.AsmError:
            if row["excluded"].startswith("assembly error"):
                continue
            raise
        if p.name != row["program"] or row["excluded"].startswith("assembly error"):
            raise ValueError(f"changed declaration {i}")
        if not row["excluded"]:
            if p.pio_version or p.origin > 0 or not p.instructions:
                raise ValueError(i)
            result[i] = p
    return result


# "r"/"l" and threshold. Uppercase enables automatic transfers.
# Widths in order: OUT, SET, driven input. Side-set comes from the program.
PROFILES = {}


def group(ids, out="r32", inp="r32", join="-", widths=(0, 0, 0), entry=None):
    for i in ids:
        assert i not in PROFILES
        PROFILES[i] = out, inp, join, widths, entry


group([1], "R5", join="T", widths=(5, 0, 0))
group([2], "R32", join="T", widths=(1, 0, 0))
group([3, 21, 49, 50])
group([4, 75], "L32", join="T", widths=(1, 0, 0))
group([5], widths=(1, 1, 0))
group([6], inp="L8", join="R", widths=(0, 0, 2))
group([7, 17], "R32", join="T", entry="start")
group([8, 14, 18], inp="R32", join="R", widths=(0, 0, 1))
group([9, 57], widths=(1, 0, 0))
group([10, 69, 70, 72, 73], "R32", widths=(5, 0, 0))
group([11], "R24", "l32", "T", (6, 0, 0), "entry_point")
group([12], "L16", "L8", widths=(1, 1, 0), entry="entry_point")
group([13, 15, 20, 28, 29, 30], widths=(0, 1, 0))
group([16], join="T")
group([22], inp="l32", widths=(0, 0, 2))
group([24, 25, 79, 80], "L8", "L8", widths=(1, 0, 1))
group([26, 27, 81, 82], "L8", "L8", widths=(1, 0, 1), entry="entry_point")
group([31], "L8", join="T", widths=(1, 0, 0))
group([32], inp="R8", join="R", widths=(0, 0, 1))
group([33], join="R", widths=(0, 0, 1))
group([34, 92], join="T", widths=(1, 0, 0))
group([35, 76], "L24", join="T")
group([36], "R32", join="T", widths=(2, 0, 0))
group([37], widths=(0, 0, 1))
group([38, 39], widths=(1, 1, 1), entry="get_next_cmd")
group([40, 41], "R32", join="T", widths=(16, 0, 0), entry="entry_point")
group([42, 43], "L32", join="T", widths=(1, 0, 0), entry="entry_point")
group([44], "r30", widths=(1, 0, 0), entry="entry_point")
group([45], "r29", widths=(1, 0, 0), entry="entry_point")
group([46], "R32")
group([48], "R32", widths=(3, 0, 0))
group([51], "L32", "L32", widths=(1, 1, 0))
group([52, 53, 54, 55], "L32", "L32", widths=(1, 1, 1))
group([56], "L24")
group([68], inp="l1", join="R", widths=(0, 0, 2))
group([71, 74], "R32", "l32", "T", (6, 0, 0), "entry_point")
group([77, 78], "L32", widths=(2, 0, 0))
group([83], "L8", join="T", widths=(8, 0, 0))
group([84], widths=(0, 2, 0))
group([85, 87, 90], "L32", widths=(1, 0, 0), entry="entry_point")
group([86, 88, 91], "R32", join="T", widths=(4, 3, 0))
group([89], join="T", widths=(7, 4, 0))
group([93, 94], inp="l8", widths=(0, 0, 2))
group([95, 96], inp="R8", join="R", widths=(0, 0, 2))
group([97, 98, 99, 100], "L8", join="T", widths=(0, 2, 0))


def shiftctrl(out, inp, join):
    return (("-TR".index(join) << 30) | (int(out[1:]) % 32 << 25) |
            (int(inp[1:]) % 32 << 20) | ((out[0].lower() == "r") << 19) |
            ((inp[0].lower() == "r") << 18) | (out[0].isupper() << 17) |
            (inp[0].isupper() << 16))


def stimulus(i, p, t):
    # Short frames and legal in-program dispatch targets. No arbitrary
    # pixel, byte or count may be interpreted as an EXEC child or PC.
    v = (0x553399cc, 0xa5c35a81, 0x3cc39669)[t]
    if i in (6, 8, 13, 14, 15, 18, 22, 28, 29, 30, 32, 33, 37, 49, 50, 57, 68, 84, 93, 94, 95, 96):
        return ()
    if i == 3:
        return v, t+2
    if i in (10, 69, 70, 72, 73):
        return ((3+t) << 5 | t, (2+t) << 5 | 7)
    if i == 12:
        # Two injected operations, then a data record. The upper halfword
        # is shifted first. Only inert moves with bounded delays are sent.
        return 1 << 26, (0xa042 | t << 8) << 16, 0xa042 << 16, ((v & 255)*2+1) << 16
    if i in (20, 21):
        return (t+2,)
    if i in (38, 39):
        return ((p.public["write_cmd"] << 9) | 256 | 7, v,
                (p.public["read_cmd"] << 9) | 7)
    if i in (40, 41):
        return ((v & 65535) << 16 | p.public["raw_1p"], p.public["entry_point"])
    if i in (44, 45):
        return ((v & 0xffffc000) | 3 << 7 | (t+1),)
    if i == 48:
        return tuple((j << 29) | ((2+t) << 16) | (0xc000 + j) for j in (1, 2, 3))
    if i == 51:
        # CMD write path. First inline JMP selects send_bits. The final
        # halfword returns to the command pull.
        return ((p.public["state_send_bits"] << 16) | 15,
                (v & 0xffff0000) | p.public["no_arg_state_waiting_for_cmd"])
    if i in (52, 53, 54, 55):
        return (v,)
    if i in (77, 78):
        return v, 1+t
    if i in (86, 88, 91):
        return ((v & 0xffff0000) | 0x0303, v)
    if i >= 97:
        return ((0x55, 0x77, 0xdd)[t] << 24,)
    return v, v ^ 0xffffffff


def divider(i, t):
    # Native example first (125 MHz). Two additional phase probes.
    base = {12: 39.0625, 13: 39.0625, 14: 7031.25, 15: 125000000/152000, 16: 35156.25, 28: 2.5,
            29: 2.5, 30: 2.5, 32: 125000000/921600, 33: 125000000/921600,
            34: 125000000/921600, 35: 15.625, 36: 15.625, 40: 2.5, 41: 2.5,
            48: 2.5, 56: 15.625, 76: 15.625, 92: 125000000/921600,
            93: 125/96, 94: 125/96}.get(i, 125/48 if i >= 97 else 1)
    return (int(256*base), 256+96, 512+255)[t]


# Additional stopped-clock probes for the stalled OUT discrepancies in #49.
LATE = (12, 40, 41, 42, 43, 83, 85, 87, 90)


def case(i, p, t):
    late = t == 3
    if late:
        assert i in LATE
        t = 1
    out, inp, join, (width, sets, inputs), label = PROFILES[i]
    entry = p.labels[label] if label else int(i >= 97)
    base = 0 if width == 16 else 2
    set_base = base + width if i in (5, 86, 88, 89, 91) else base
    side = base + width
    if i in (13, 48, 52, 53, 54, 55):
        side = base + max(width, sets)
    if i in (34, 44, 45, 92):
        side = base
    if i in (86, 88, 91):
        side = set_base + sets
    if i == 89:
        side = set_base + 1
    if late and i not in (12, 40, 41):
        # Only SM0 owns these lanes. Test same-cycle priority by
        # mapping a data bit onto the low side-set lane of that SM.
        side = base
    last = max(base+width, set_base+sets, side+p.sideset_bits)
    source = last if inputs else base
    jmp = source + (i in (68, 93, 94))
    drive = ((1 << (last-base))-1) << base
    feed = ((1 << inputs)-1) << source
    assert not drive & feed and (drive | feed) <= 0xffff
    if i == 68:
        source += 1
        jmp = last
    pin = (p.sideset_size << 29 | sets << 26 | width << 20 | source << 15 |
           side % 32 << 10 | set_base << 5 | base)
    execute = (int(p.sideset_opt) << 30 | int(p.sideset_pindirs) << 29 | jmp << 24 |
               int(i in (40, 41)) << 17 | p.wrap << 12 | p.wrap_target << 7)
    initial = []
    if i in (8, 18):
        initial.append(0xe021)
    if i in (26, 27, 81, 82):
        initial += [0xe026, 0xe046]
    if i in (52, 53, 54, 55):
        initial += [0xe03f, 0xe05f]
    if i in (95, 96):
        initial.append(0xa0eb)
    if i == 21:
        initial += [0xe02f, 0xa0c1, 0xe020]
    if i == 5:
        initial += [0xe047]
    aux = []
    if i in (15, 40, 41, 95, 96):
        aux.append(0xc007 if i == 15 else 0xc004)
    if i in (93, 94):
        aux += [0xa342, 0xc042]
    if inputs:
        aux.append(0x6000 | inputs)
    if not aux:
        aux.append(0xa042)
    assert len(p.instructions) + len(aux) <= 31
    pattern = (0x66999966, 0x5a0ff0a5, 0xc3333ccc)[t]
    words = (pattern, pattern ^ 0xffffffff, pattern) if inputs else ()
    peer_div = (4 if i == 6 else 1+t)*256
    tx = stimulus(i, p, t)
    if late:
        if i == 12:
            tx = (1 << 26, p.public["entry_point"] << 16)
        elif i not in (40, 41):
            tx = (0 if i == 43 else 0x81000000,)
    assert len(tx) <= (8 if join == "T" else 0 if join == "R" else 4)
    return (10*i+(3 if late else t), tuple(p.instructions), entry, divider(i, t), execute,
            shiftctrl(out, inp, join), pin, tuple(initial), tx, drive, feed,
            tuple(aux), peer_div, last, inputs, words, base)


def settings(programs):
    """Human-readable audit table. Never serialize instructions or TX data."""
    import io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(("id", "name", "entry", "wrap_bottom", "wrap_top", "out", "in", "join",
                "out_base:count", "set_base:count", "side_base:bits", "optional", "side_dirs",
                "in_base", "jmp_pin", "SM0_GPIO", "SM1_GPIO", "first_div_256ths", "init_evidence"))

    def lanes(mask):
        return " ".join(str(j) for j in range(16) if mask >> j & 1) or "-"

    for i, p in programs.items():
        c = case(i, p, 0)
        pin = c[6]
        reference = {
            5: "PIO comments and pixel format", 13: "i2c helper in same file",
            21: "embedded init and pwm.c", 28: "squarewave.c", 29: "squarewave.c adaptation",
            30: "squarewave.c adaptation", 40: "scanvideo.c", 41: "scanvideo.c",
            44: "audio_pwm.c", 45: "audio_pwm.c", 48: "scanvideo.c",
            49: "timing.pio inline states", 50: "sd_card.c", 51: "sd_card.c",
            57: "single OUT fixture using default shift controls", 68: "encoder.cpp",
            75: "apa102.cpp", 76: "ws2812.cpp", 77: "pwm_cluster.cpp",
            78: "pwm_cluster.cpp", 83: "st7789.hpp", 86: "cosmic_unicorn.cpp",
            88: "galactic_unicorn.cpp", 89: "pico_unicorn.cpp", 91: "stellar_unicorn.cpp"
        }.get(i, "cyw43_bus_pio_spi.c" if 52 <= i <= 55 else "embedded init")
        w.writerow((i, p.name, c[2], p.wrap_target, p.wrap, *PROFILES[i][:3],
                    f"{pin & 31}:{pin >> 20 & 63}", f"{pin >> 5 & 31}:{pin >> 26 & 7}",
                    f"{pin >> 10 & 31}:{p.sideset_bits}", int(p.sideset_opt), int(p.sideset_pindirs),
                    pin >> 15 & 31, c[4] >> 24 & 31, lanes(c[9]), lanes(c[10]), c[3], reference))
    return buf.getvalue()
