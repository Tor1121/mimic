"""Let an isolated Linux network stack ask for an address and send a full ping."""
import select
import socket
import subprocess

import tap_ping
from mimic.peers_eth import Cable
from mimic.sim import Sim
from paced import Paced48
from send import bursts, decode
from util import EXAMPLES


def incoming(tap):
    assert select.select([tap.fd], [], [], 10)[0], "No frame on the private link"
    return tap.read().ljust(60, b"\0")


def test_reply_without_missing_the_first_ping():
    # Run in a fresh user and network namespace. Only the loopback interface
    # should exist before the test creates its own short-lived TAP.
    assert [name for _, name in socket.if_nameindex()] == ["lo"]
    line = Cable(sample_ns=500 / 48, seed=4)

    def sample():
        return line.sample() << 6

    sim = Sim(spi=True, clk_per_bit=8, pads=sample, mid=sample)
    port = Paced48(sim.host, 4, rd=6, examples=EXAMPLES, pulse_ticks=None)
    port.listen()

    def receive(frame, gap=9600):
        line.send(frame, gap=gap)
        sim.run(39 * (len(frame) + 12) + 800)
        assert port.poll() == (frame, True)
        return tap_ping.eth_ping.answer(frame)

    def answer(frame):
        start = len(sim.out)
        assert port.send(frame) == frame.ljust(60, b"\0")
        sim.run(2860 if len(frame) <= 60 else 59000)
        (at, wave), = bursts(sim, start)
        decoded = decode(wave)
        assert decoded == frame.ljust(60, b"\0")
        tap.write(decoded)
        # The cable's next sample is half a clock after the last output.
        # Measure the idle time from the return to zero after the end pulse.
        end = at + len(wave) - 1
        while not (sim.out[end] & 0x30):
            end -= 1
        return (len(sim.out) - end - 1.5) * 1000 / 48

    tap = tap_ping.Tap()
    cmd = ["ping", "-n", "-c", "1", "-s", "1472", "-W", "420", "-I", tap_ping.DEV, tap_ping.CHIP_IP]
    try:
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as peer:
            try:
                arp = incoming(tap)
                assert len(arp) == 60 and arp[12:14] == b"\x08\x06"
                reply = receive(arp)
                # Reserve the lower part of memory for RX *before* sending
                # the small ARP reply from the upper part.
                port.listen()
                elapsed = answer(reply)
                assert 0 < elapsed < 9600
                request = incoming(tap)
                assert len(request) == 1514 and request[34] == 8
                echo = receive(request, 9600 - elapsed)
                assert len(echo) == len(request) and echo[34] == 0
                answer(echo)
                out, _ = peer.communicate(timeout=10)
                assert peer.returncode == 0 and "1 packets transmitted, 1 received" in out, out
                assert out.count("icmp_seq=1 ") == 1 and "DUP" not in out
                assert port.sent()
            finally:
                if peer.poll() is None:
                    peer.kill()
    finally:
        tap.close()
