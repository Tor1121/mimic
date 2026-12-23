# SPDX-License-Identifier: Apache-2.0
"""Check recorded SPI data independently of the receiver's read() function."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

from mimic import regs as R
from stimulus import FLAG, HIGH, TABLE_SHA256, checksum, controls, stuff, table_hash, wave


def check(condition, message):
    if not condition:
        raise ValueError(message)


def packets(name, directory):
    if name == "pilot":
        for i, base in enumerate(("55", "55-bad")):
            record = json.loads((directory / (base + ".json")).read_text())
            check(record["source"] == controls(55).hex(), "ID 55 source")
            yield controls(55), bool(i), record["received"]
    else:
        decoded = json.loads((directory / (name + ".json")).read_text())
        if name == "series":
            raw = json.loads((directory / "series-source.json").read_text())
            sources = list(map(bytes.fromhex, raw))
            check([s[0] for s in sources] == list(range(1, 64)), "Series order")
        else:
            sources = [controls(i) for i in (55, 22, 62)]
        for source, parsed in zip(sources, decoded, strict=True):
            yield source, name == "changed", parsed


def parse_command(row):
    start, ticks, tx, rx = row
    tx, rx = bytes.fromhex(tx), bytes.fromhex(rx)
    write = bool(tx[0] >> 7)
    check(len(tx) == len(rx), "SPI lengths")
    check(ticks == (6 if write else 8), "SPI clock")
    end = start + ticks*(len(tx)*8 + 2)
    check(write or not any(tx[1:]), "MOSI read data")
    value = int.from_bytes((tx if write else rx)[1:], "little")
    return start, end, write, tx[0] & 127, value


def readback(commands, body, crc, residue):
    reads = commands[:12]
    check(all(not w for _, _, w, _, _ in reads), "Missing read")
    pc = [R.sm_reg(i, R.SM_ADDR) for i in range(3)]
    pop = R.sm_reg(1, R.SM_RXF)
    check([addr for _, _, _, addr, _ in reads] ==
          [R.IRQ, *pc, R.FDEBUG, R.CRC_REG, R.FLEVEL] + [pop]*5, "Read addresses")
    irq, sm0, sm1, sm2, debug, state, level, *words = [v for *_, v in reads]
    check(irq == (28 if residue else 24), "Status")
    check((sm0, sm1, sm2) == (21, 7, 27), "PCs")
    check(debug == (1 << 26), "Unexpected debug flags")
    check(state >> 16 == residue, "CRC state")
    check(level == 5 << 12, "Five words in RX1")
    check(b"".join(w.to_bytes(4, "big") for w in words[:4]) == body, "Payload")
    check(words[-1] == crc, "CRC word")
    writes = commands[12:]
    check(all(w for _, _, w, _, _ in writes), "Missing write")
    jumps = [(R.sm_reg(i, R.SM_INSTR), 0) for i in range(3)]
    check([(r, v) for _, _, _, r, v in writes] == [
        (R.CTRL, 0), (R.IRQ, 255), (R.FDEBUG, 0xffffffff), *jumps,
        (R.CTRL, 7 | (7 << R.CTRL_CLKDIV_RESTART_LSB))], "Rearm sequence")


def audit(trace, directory):
    name = trace["name"]
    files = ["55.bin", "55-bad.bin"] if name == "pilot" else [name + ".bin"]
    inputs = {base: (directory / base).read_bytes() for base in files}
    check(trace["inputs"] == {k: sha256(v).hexdigest() for k, v in inputs.items()},
          "Recording digest")
    data = b"".join(inputs.values())
    length, quiet = (224048, 192000) if name == "pilot" else (432000, 240000)
    origin = trace["origin"]
    check(trace["clocks"] == origin + len(data), "Uninterrupted recording")
    transactions = [parse_command(s) for s in trace["spi"]]
    check(all(a[1] <= b[0] for a, b in zip(transactions, transactions[1:])),
          "Overlapping transactions")
    setup = [t for t in transactions if t[0] < origin]
    check(setup[-1][1] == origin, "Playback origin")
    table = [v for _, _, w, r, v in setup if w and r == R.STORE_DATA]
    check(len(table) == 256 and table_hash(table) == TABLE_SHA256, "CRC table")
    rest = transactions[len(setup):]
    slots = trace["results"]
    check(len(rest) == 19*len(slots) and len(data) == len(slots)*length, "Slot totals")
    summaries = []
    for i, (slot, (source, bad, parsed)) in enumerate(
            zip(slots, packets(name, directory), strict=True)):
        body = bytes.fromhex("fedcba9876543210"*2) if bad else source
        crc = checksum(source)
        residue = checksum(body) ^ crc
        check(bool(residue) == bad, "Control CRC")
        check(parsed["body"] == body.hex() and int(parsed["check"], 16) == crc
              and parsed["valid"] == (not bad), "Independent observation")
        samples = data[i*length:(i+1)*length]
        first = samples.index(0)
        bits, positions = stuff(body + crc.to_bytes(2, "big"))
        pulses = wave(FLAG + bits + FLAG, lead=first)
        check(pulses.ljust(length, HIGH) == samples, "Unexpected pulse or idle data")
        end = len(pulses) - 1024
        check(end <= quiet, "SPI during pulses")
        check((slot["start"], slot["length"], slot["quiet"], slot["service"]) ==
              (origin+i*length, length, quiet, 5796), "Service plan")
        commands = rest[19*i:19*(i+1)]
        check(commands[0][0] == slot["start"] + quiet, "Read timing")
        check(commands[-1][1] == commands[0][0] + 5796, "Rearm timing")
        readback(commands, body, crc, residue)
        result = slot["receipt"]
        check(result["complete"] and result["accepted"] == (not bad)
              and result["body"] == body.hex() and result["wire_crc"] == crc
              and result["channels"] == parsed["channels"]
              and result["residue"] == residue, "Host interpretation")
        summaries.append(dict(model=source[0], crc=f"{crc:04x}", first=first,
                              end=end, inserted=len(positions), error=f"{residue:04x}"))
    if name == "series":
        check(len({s["first"] for s in summaries}) == 1, "Variable period")
        check(positions[-1] == len(bits)-1, "Closing CRC stuffing")
    return dict(name=name, frames=len(slots), accepted=sum(
                s["error"] == "0000" for s in summaries),
                setup=origin, samples=len(data), clocks=trace["clocks"],
                margin=quiet-max(s["end"] for s in summaries), rows=summaries)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("recordings", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(json.loads(args.trace.read_text()), args.recordings), indent=2))
