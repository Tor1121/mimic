# SPDX-License-Identifier: Apache-2.0
"""A live local UDP application between two simulated USB buses.

Run only in an isolated Linux network namespace. No socket is opened on
any real network. A TAP substitutes for the link-layer interface. Its
only job is to strip or add the Ethernet framing as a NIC would do.
"""
import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import select
import socket
import struct
import subprocess

from direct import configurator, deliver, send
from eth_10base_t import edges, frame
from live48 import DP
from mimic.sim import Sim
from relay import prepare
from reverse import Reverse
from traffic import HALF, RD


DEVICE = "mimic3"
LOCAL = ("192.0.2.2", 48000)
REMOTE = ("192.0.2.1", 47000)
LOCAL_MAC = "02:00:00:00:00:02"
REMOTE_MAC = "02:00:00:00:00:01"


@contextmanager
def link():
    if {name for i, name in socket.if_nameindex()} != {"lo"}:
        raise RuntimeError("Use a new unshare --net namespace with only loopback")

    def ip(*args):
        subprocess.run(["ip", *args], check=True)

    tap = os.open("/dev/net/tun", os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        # TUNSETIFF, IFF_TAP | IFF_NO_PI | IFF_TUN_EXCL
        fcntl.ioctl(tap, 0x400454CA, struct.pack("16sH", DEVICE.encode(), 0x9002))
        ip("link", "set", DEVICE, "address", LOCAL_MAC)
        ip("addr", "add", LOCAL[0]+"/24", "dev", DEVICE)
        ip("link", "set", DEVICE, "up")
        ip("neigh", "add", REMOTE[0], "lladdr", REMOTE_MAC, "nud", "permanent", "dev", DEVICE)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            # Linux asm-generic/socket.h. Some PyPy builds omit its name.
            bind_to_device = getattr(socket, "SO_BINDTODEVICE", 25)
            sock.setsockopt(socket.SOL_SOCKET, bind_to_device, DEVICE.encode())
            sock.bind(LOCAL)
            sock.settimeout(5)
            yield tap, sock
    finally:
        os.close(tap)


def counters():
    rows = [line.split() for line in Path("/proc/net/snmp").read_text().splitlines()
            if line.startswith("Udp:")]
    return dict(zip(rows[0][1:], map(int, rows[1][1:])))


def transform(report):
    """A visible application decision, reversible for any eight-byte input."""
    return bytes(x ^ 0xa5 for x in reversed(report))


def udp_service(tap, sock, packet):
    # Prove that this kernel distinguishes a damaged UDP payload from a
    # valid one, even though the Ethernet layer here has already accepted it.
    bad = bytearray(packet)
    bad[-1] ^= 1
    start = counters()
    if os.write(tap, bad) != len(bad):
        raise RuntimeError("incomplete TAP write")
    sock.settimeout(0.25)
    try:
        sock.recvfrom(2048)
    except socket.timeout:
        pass
    else:
        raise AssertionError("damaged UDP datagram accepted")
    after = counters()
    assert after["InCsumErrors"] == start["InCsumErrors"] + 1, (start, after)
    sock.settimeout(5)
    if os.write(tap, packet) != len(packet):
        raise RuntimeError("incomplete TAP write")
    data, addr = sock.recvfrom(2048)
    assert addr == REMOTE and len(data) == 18 and data[:2] == b"\x01\x08"
    assert all(data[i] ^ data[i+4] == 255 for base in (2, 10) for i in range(base, base+4))
    incoming = data[2:6] + data[10:14]
    reply = b"MIMIC-RX\x01\x08" + transform(incoming)
    assert sock.sendto(reply, addr) == len(reply)
    # Listen only for this UDP reply. TAP may also see IPv6 chatter.
    while select.select([tap], [], [], 5)[0]:
        outgoing = os.read(tap, 2048)
        if outgoing[12:14] != b"\x08\x00":
            continue
        assert outgoing[:12] == bytes.fromhex("020000000001020000000002")
        assert len(outgoing) == 60 and outgoing[14] == 0x45 and outgoing[23] == 17
        assert outgoing[26:34] == socket.inet_aton(LOCAL[0])+socket.inet_aton(REMOTE[0])
        assert struct.unpack("!HHH", outgoing[34:40]) == (LOCAL[1], REMOTE[1], 26)
        assert outgoing[40:42] != b"\x00\x00" and outgoing[42:] == reply
        # No checksum offload is enabled. Verify both outgoing checksums.
        for header in (outgoing[14:34], outgoing[26:34] + b"\x00\x11\x00\x1a" + outgoing[34:]):
            assert sum(v[0] for v in struct.iter_unpack("!H", header)) % 65535 == 0
        end = counters()
        delta = {k: end[k] - start[k] for k in ("InDatagrams", "OutDatagrams", "InCsumErrors")}
        assert set(delta.values()) == {1}, delta
        return incoming, outgoing, delta
    raise TimeoutError("no IPv4 reply from the kernel")


def line_samples(raw, phase):
    """A digital 10BASE-T peer supplies levels at the two sampling edges."""
    events = iter(edges(raw, start=504.7 + phase*(500/48/24), ppm=100, jitter=5, seed=phase+93))
    event = next(events, None)
    t = level = 0
    while True:
        while event and round(event[0]*1000) < t:
            level = event[1]
            event = next(events, None)
        yield level << RD
        t += HALF


def network(choose, *, phase=0, damage_return=False):
    tx, rx = Sim(), Sim()
    tx.pads_in = rx.pads_in = 1 << DP
    gate_tx, gate_rx = configurator(tx), configurator(rx)
    prepare(tx.host)
    port = Reverse(rx.host, 44, 1)
    rx.run(24)
    launch = gate_tx(True), gate_rx(True)
    report = bytes(choose())
    if len(report) != 8:
        raise ValueError("give eight bytes")
    probe, _ = send(tx, report)
    assert probe.check(report)
    with link() as (tap, sock):
        incoming, outgoing, udp_counts = udp_service(tap, sock, probe.raw[8:-4])
    assert incoming == report
    raw = frame(outgoing)  # NIC adds the FCS only. All higher layers came from Linux.
    if damage_return:
        raw = raw[:-1] + bytes([raw[-1] ^ 1])
    result = deliver(rx, port, gate_rx, transform(incoming), line_samples(raw, phase),
                     mode="fcs" if damage_return else "good", raw=raw, phase=phase)
    result.update(setup_sha256=launch, socket_hex=incoming.hex(), source_hex=report.hex(),
                  kernel_reply_hex=outgoing.hex(), kernel_udp_counters=udp_counts,
                  tx_frame_hex=probe.raw[8:].hex(), damaged_return=damage_return)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", nargs="?", default="000004007fffffc0")
    parser.add_argument("--damage-return", action="store_true")
    args = parser.parse_args()
    print(json.dumps(network(lambda: bytes.fromhex(args.report), damage_return=args.damage_return), indent=2))
