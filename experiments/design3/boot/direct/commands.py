# SPDX-License-Identifier: Apache-2.0
"""Extract a fixed startup driver. No USB symbols go into the command file."""
from argparse import ArgumentParser
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
LATE = HERE.parent/"evidence/late"
HASH = "97d71ab50857beb66787cab80d6ec8c3624bf4b871ad10e8ded67afc6101b939"
START, END = 1206569, 1255000


def require(test, message):
    if not test:
        raise ValueError(message)


def inputs():
    data = (LATE/"receipt.json").read_bytes()
    require(sha256(data).hexdigest() == HASH, "Different startup")
    receipt = json.loads(data)
    require(receipt["status_end"] == START-530 and receipt["queued"] == START and
            receipt["session"] == END, "Different timing")
    result = bytearray()
    prefixes = {}
    for name, start in (("host", 3097), ("device", 652)):
        raw = decompress((LATE/(name+".bin.gz")).read_bytes())
        first = receipt[name]["setup"]
        require(first == start and len(raw) == 16*(END+first) and
                sha256(raw).hexdigest() == receipt[name]["replay_sha256"], "Different "+name)
        prefix = raw[:16*(first+START)]
        prefixes[name] = sha256(prefix).hexdigest()
        require(set(prefix[:16*first:16]) == {8} and
                set(prefix[4::16]).issubset({0, 2, 12}), "Unexpected register flags")
        if name == "host":
            require(not any(raw[16*first+4::16]), "Extra access to the USB host")
            prefix = prefix[:16*first]
        # Keep only register fields. Reads contain a checked expectation.
        # Omit pins, input edges, output data, enables and all padding.
        block = bytearray(len(prefix)//16 * 6)
        for i in range(6):
            block[i::6] = prefix[4+i::16]
        result += block
    return bytes(result), prefixes


def prepare(folder):
    data, prefixes = inputs()
    with (folder/"commands.bin").open("xb") as stream:
        stream.write(data)
    return dict(commands=sha256(data).hexdigest(), bytes=len(data), expected_start=prefixes)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    args = cli.parse_args()
    print(json.dumps(prepare(args.folder), indent=2))
