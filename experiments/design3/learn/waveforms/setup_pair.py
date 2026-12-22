# SPDX-License-Identifier: Apache-2.0
"""Prepare the two setup tapes and the compiled host port. No query results."""
from argparse import ArgumentParser
from base64 import b64encode
import json
from pathlib import Path
from random import Random
from struct import iter_unpack
from zlib import compress

from capture import Port, StoreHost
from chain import host_commands
from observe import digest, expect
from sample import install, receive

HERE=Path(__file__).resolve().parent


def encode(raw):
    return dict(size=len(raw),sha256=digest(raw),blob=b64encode(compress(raw,9)).decode("ascii"))


def uploads():
    player,speaker=Port(),Port()
    speaker.pins=0
    install(StoreHost(player),3,width=5)
    receive(StoreHost(speaker))
    for tape,writes in zip((player.tape,speaker.tape),host_commands(),strict=True):
        rows=list(iter_unpack("<HHBBIHB3x",tape))
        expect(all(r[2] in (0,2) for r in rows),"setup included a read")
        expect([(r[3],r[4]) for r in rows if r[2]==2]==writes,"different from serial load")
    expect(len(player.tape)==16*396,"recorder setup")
    expect(digest(player.tape)=="b115e23de900d35f6a3434f8c3d5b8fe901142354ddd2dc0846221f39c2b8076",
           "different from the standalone replay")
    from mimic import regs as R
    commands=dict(host_commands()[1])
    expect(commands[R.SYSCFG]==4 and R.SYSCFG_HOSTNIB_W_LSB==2 and R.SYSCFG_HOSTFILT_OFF_LSB!=2,
           "receiver SPI options")
    expect(all(commands[0x28+16*i]==256 for i in range(4)) and R.EXTCTRL_HOSTW_LSB==8,
           "receiver word widths")
    tx=encode(speaker.tape)
    speaker.idle(14)
    warm=b"".join(speaker.tape[n+10:n+13] for n in range(tx["size"],len(speaker.tape),16))
    expect(len(warm)==42 and warm[-3:]==bytes.fromhex("00f000"),"UART startup")
    return encode(player.tape),tx,warm.hex()


def messages(seed):
    rng=Random(seed)
    return [bytes(rng.randrange(256) for _ in range(i%3+1)).hex() for i in range(15)]


def prepare(chip,port):
    a,b,warm=uploads()
    raw=port.read_bytes()
    expect(raw[:8]==bytes.fromhex("0061736d01000000"),"expected wasm")
    files=[HERE/"port.py",HERE.parents[1]/"live/words.py",chip/"src/mimic_spi.v"]
    return dict(recorder=a,uart=b,warm=warm,spi=encode(raw),inputs={p.name:digest(p.read_bytes()) for p in files},
                samples=messages(119),alternate=messages(120))


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    for name in ("chip","port","output"):
        parser.add_argument(name,type=Path)
    args=parser.parse_args()
    record=prepare(args.chip,args.port)
    with args.output.open("x") as out:
        print(json.dumps(record,indent=2),file=out)
    print(record["inputs"],record["spi"]["size"],record["uart"]["size"]//16)
