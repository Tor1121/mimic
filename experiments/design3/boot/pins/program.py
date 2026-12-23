# SPDX-License-Identifier: Apache-2.0
"""Leave time for the peripheral's external control driver between USB transactions."""
from pathlib import Path

from mimic import isa, peers_usb as usb
from mimic.asm import assemble
import repeat
from startup import ADDRESS, CONFIG, DEVICE, FIRST, LIMIT, Deferred, PROGS, Script, put_register

FEED = assemble(Path(__file__).with_name("pace.pio").read_text())["paced_feed"]


class Paced(Script):
    def __init__(self):
        super().__init__()
        self.before = "copy"

    def issue(self, command, arg=0):
        # The previous response left the OSR with 28 bits for the
        # next command. Use the jump address to select the extra wait.
        target = self.before if command == "copy" else command
        self.before = "copy"
        value = FEED.public[target] | (arg << 16)
        if self.marker:
            assert self.words[-1] == 0 and value < 1 << 28
            self.words[-1] = value << 4
            self.marker = False
        else:
            self.words.append(value)

    def request(self, address, request, response=None, *, split=False, short=False):
        self.calls.append((address, bytes(request), response))
        ack = usb.handshake("ACK")
        self.exchange([usb.token("SETUP", address, 0), usb.data("DATA0", request)], ack)
        self.before = "between" if short else "after_setup"
        if response is None:
            self.exchange([usb.token("IN", address, 0)], usb.data("DATA1", b""), True)
            return
        for i in range(0, len(response), 8):
            if i == 16 and split:
                self.before = "copy"
                self.frame_start()
            kind = "DATA0" if i//8 % 2 else "DATA1"
            self.exchange([usb.token("IN", address, 0)], usb.data(kind, response[i:i+8]), True)
            self.before = "between"
        self.exchange([usb.token("OUT", address, 0), usb.data("DATA1", b"")], ack)


def schedule(*, network=False):
    plan = Paced()
    plan.issue("copy", 10)
    for _ in range(11):
        plan.frame_start(short=True)
    plan.request(0, usb.get_descriptor(1, 0, len(DEVICE)), DEVICE)
    plan.frame_start()
    plan.request(0, [0, 5, ADDRESS, 0, 0, 0, 0, 0])
    for _ in range(3):
        plan.frame_start()
    plan.request(ADDRESS, usb.get_descriptor(2, 0, len(CONFIG)), CONFIG, split=True)
    plan.frame_start()
    # Network mode needs a longer gap after the last status ACK.
    # Move the IN earlier without changing the SOF cadence or program size.
    plan.request(ADDRESS, [0, 9, 1, 0, 0, 0, 0, 0], short=network)
    plan.end()
    assert plan.frame == 17 and len(plan.turns) == 62
    assert FIRST + 2*len(plan.words) == LIMIT
    return plan


def arm(host, *, network=False):
    task = schedule(network=network)
    boot = Deferred(host)
    repeat.arm(boot, cadence="sof", first_frame=task.frame, ack_retry=True, early_grant=True)
    assert boot.mask == 15
    host.load_program(FEED, 1)
    host.load_program(PROGS["bus_reset"], 2)
    put_register(host, 2, 8, isa.MOVD_ISR)
    host.store_page(0, PROGS["control_tx"])
    host.store_page(13, FEED)
    host.store_page(14, PROGS["control_check"])
    host.put(1, task.head)
    host.sm_exec(1, isa.encode_pull())
    host.store_write(FIRST, task.words, wide=True)
    host.stream_tx(1, FIRST, len(task.words), wide=True)
    host.enable_in_sync(boot.mask)
    return task


if __name__ == "__main__":
    task = schedule()
    print(f"{len(FEED.instructions)} instructions, {2*len(task.words)} halfwords, "
          f"{len(task.turns)} packets through configuration")
    print([(name, index) for name, index in FEED.public.items()])
