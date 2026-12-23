# SPDX-License-Identifier: Apache-2.0
"""Repeat the logical bit-error test on the tracking ROM, without a model."""
from binascii import crc32
from hashlib import sha256
import json
from pathlib import Path
from struct import pack_into, unpack_from
import subprocess
import sys

from check_forward import DP, PAIR, stimulus
from check_live import usb
from every_bit import SPAN, pins, templates
from later import check_input, digest, need
from tracking_probes import ACTIVE, START, trial


def inject(template, reference, frame, packet, case):
    # The same primary Manchester input and reflected Ethernet state
    # prediction apply. Now the peer drives USB on both sample phases.
    old, _ = pins(reference, frame, packet, case)
    new = bytearray(template)
    head, tail = 16*START, 16*(START+ACTIVE)
    rise = old[SPAN.start:SPAN.stop:16]
    fall = old[SPAN.start+2:SPAN.stop:16]
    levels = bytes([1 << DP]) + rise[:-1]
    new[head:tail:16] = rise
    new[head+2:tail:16] = bytes(e | (u & PAIR) for e, u in zip(fall, levels, strict=True))
    for index, addr in ((1, 0x23), (3, 0x2c)):
        offset = 16*index
        flags, source, value = unpack_from("<BBI", old, SPAN.stop+offset+4)
        need(flags == 13 and source == addr and new[tail+offset+5] == addr, "Unexpected read")
        if index == 3:
            # At the Ethernet verdict the strobe IRQ6 is pending and
            # IRQ4 equals USB success. MOV OSR, PINS has input base 18.
            value |= 16 + 4*(PAIR in template[head+12:tail:16])
        pack_into("<I", new, tail+offset+6, value)
    return new


def audit(chip, root):
    check_input(chip, "base")
    binary = chip/"verif/replay/obj_dir/Vreplay_top"
    prior = templates()
    current = {}
    for name in prior:
        folder = root/("0-"+name)
        trial(folder, 0, 1, name)
        current[name] = (folder/"job.bin").read_bytes()
    need(len({trace[:16*START] for trace in current.values()}) == 1, "Different setup")
    frame, data, _ = stimulus(333, "clean")
    clean = usb.data("DATA0", data)
    need(inject(current["clean"], prior["clean"], frame.rx, clean, frame.case) == current["clean"],
         "Wrong pin prediction")
    result = dict(simulator=digest(binary), rejected_controls={})
    for fault, count in (("eth", 544), ("usb", 528), ("both", 544)):
        template = current[fault]
        reference = prior[fault]
        wrong = inject(template, reference, frame.rx, clean, frame.case)
        proc = subprocess.run([binary], input=wrong, stdout=subprocess.PIPE)
        need(proc.returncode == 1 and proc.stdout.startswith(b"clock "), "Missed clean input")
        where = int(proc.stdout.split()[1].rstrip(b":"))
        need(where == START+(2966 if fault == "eth" else 2697), "Unexpected control failure")
        result["rejected_controls"][fault] = where
        history, clocks, tested = sha256(), 0, [set(), set()]
        for i in range(count):
            payload, packet = bytearray(frame.rx), list(clean)
            if fault != "usb":
                payload[i//8] ^= 1 << (i%8)
                need(crc32(payload[:-4]) != int.from_bytes(payload[-4:], "little"), "Valid frame")
                tested[0].add(i)
            if fault != "eth":
                j = i if fault == "usb" else (5*i+17)%528
                packet[8+j] ^= 1
                need(usb.crc(packet[8:-16], 16, 0x8005) != packet[-16:], "Valid command")
                tested[1].add(j)
            row = inject(template, reference, payload, packet, frame.case)
            n = len(row)//16
            proc = subprocess.run([binary], input=row, stdout=subprocess.PIPE)
            need(proc.returncode == 0 and proc.stdout == f"{n} clocks identical\n".encode(),
                 f"Wrong {fault} job {i}: {proc.stdout!r}")
            clocks += n
            history.update(row)
        need(tested == [set(range(544)) if fault != "usb" else set(),
                        set(range(528)) if fault != "eth" else set()], "Missed a location")
        result[fault] = dict(jobs=count, locations=list(map(len, tested)), clocks=clocks,
                             trace_sha256=history.hexdigest())
        print(fault, count, "jobs passed", file=sys.stderr, flush=True)
    return result


if __name__ == "__main__":
    need(__debug__, "Assertions required")
    print(json.dumps(audit(*(Path(p).resolve() for p in sys.argv[1:])), indent=2))
