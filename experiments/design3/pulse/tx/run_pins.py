# SPDX-License-Identifier: Apache-2.0
"""A serial programmer that leaves, then an independent data source."""
from argparse import ArgumentParser
import json
from pathlib import Path
from subprocess import PIPE, Popen
import sys

from mimic import regs
from mimic.spi import SpiBus
from mimic.store import StoreHost

from driver import install, message
from read_wire import check_value, need

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/"design2/startup"))
from clear import clear_at_power_on  # noqa: E402

PERIOD = 432000


class Link:
    def __init__(self, proc):
        self.proc = proc
        self.now = 12
        self.commands = []
        need(proc.stdout.readline().split()==["ready","12"], "Simulation did not reset")

    def ask(self, request, ticks):
        self.proc.stdin.write(request+"\n")
        self.proc.stdin.flush()
        response = self.proc.stdout.readline().split()
        need(len(response)==2 and int(response[1])==self.now+ticks, "Clock accounting")
        self.now += ticks
        return response[0]

    def idle(self, ticks):
        need(self.ask(f"i {ticks}",ticks)=="-", "Idle interval")

    def transfer(self, tx):
        start = self.now
        rx = self.ask("s "+tx.hex(), 64*len(tx)+16)
        need(len(rx)==2*len(tx), "SPI byte count")
        self.commands.append([start,tx.hex(),rx])
        return bytes.fromhex(rx)


def sources(sweep):
    if not sweep:
        for model in (55,22,62):
            yield message(model)
        return
    for model in range(1,64):
        channels = [1+((model*133+71*i+model*i*i*29) % 2046) for i in range(8)]
        if model == 1:
            channels = [1,2,511,512,1023,1024,2045,2046]
        if model == 2:
            channels = [2046]*8
        if model == 63:
            # Aim the last stuff bit directly at the closing flag.
            # No check byte or stuffing position is given to the transmitter.
            for end in range(1,2047):
                channels[-1] = end
                if check_value(message(model,channels)) & 63 == 31:
                    break
            else:
                raise ValueError("No boundary case")
        yield message(model,channels)


def trial(sim, out, change, sweep):
    out.mkdir()
    with Popen([str(sim.resolve()),str(out/"pins")],stdin=PIPE,stdout=PIPE,text=True) as proc:
        link = Link(proc)
        bus = SpiBus(link.transfer,link.idle)
        controller = StoreHost(bus)
        need(bus.read(regs.SYSCFG)==0, "Initial port")
        clear_at_power_on(controller)
        install(controller,change=change)
        disconnected = link.now
        link.idle(768)
        start = link.now
        request = dict(changed=change,sweep=sweep,commands=link.commands,
                       disconnected=disconnected,start=start,frames=[])
        for source in sources(sweep):
            need(link.ask("f "+source.hex(),PERIOD)=="-", "Data bus")
            request["frames"].append(source.hex())
            print(source.hex(),link.now,flush=True)
        proc.stdin.close()
        need(not proc.stdout.read() and proc.wait()==0, "Simulator failed")
    need((out/"pins").stat().st_size==5*link.now,"Capture length")
    with (out/"plan.json").open("x") as stream:
        print(json.dumps(request,indent=2),file=stream)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("sim",type=Path)
    p.add_argument("out",type=Path)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--change",action="store_true")
    mode.add_argument("--sweep",action="store_true")
    args=p.parse_args()
    trial(args.sim,args.out,args.change,args.sweep)
