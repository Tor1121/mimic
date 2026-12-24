"""Choose a report after setup. See it in a UDP datagram from the output pins."""
import argparse
from copy import copy
from pathlib import Path
from struct import pack

from mimic.sim import Sim
from bench import Probe, Traffic
from relay import prepare
from repeat import arm


def parse(text):
    fault = text.startswith("bad-")
    data = bytes.fromhex(text[4:] if fault else text)
    if len(data) != 8:
        raise ValueError("give eight bytes per report")
    return data, "crc" if fault else None


def write_vcd(sim, path):
    # Sim logs each input before a step and its resulting outputs just
    # after it. Align them at the pre-step instant, as Probe sees them.
    view = copy(sim)
    view.out = [0] + sim.out[:-1]
    view.oe = [0] + sim.oe[:-1]
    view.pc = [(0,) * sim.model.n_sm] + sim.pc[:-1]
    # The library's nanosecond time base rounds 48 MHz to 21 ns.
    # First ask for cycle numbers, then round each absolute time to
    # the nearest picosecond. Three cycles always take 62,500 ps.
    view.write_vcd(path, names={0: "request", 2: "dm", 3: "dp", 4: "tdp", 5: "tdm"},
                   pins=[0, 2, 3, 4, 5], clk_hz=1_000_000_000)
    lines = path.read_text().splitlines()
    assert lines[0] == "$timescale 1ns $end"
    lines[0] = "$timescale 1ps $end"
    with path.open("w") as f:
        for text in lines:
            if text.startswith("#"):
                text = "#" + str((int(text[1:]) * 62_500 + 1) // 3)
            print(text, file=f)


def demo(reports, *, repeat=False, sof=False, recover=False, serial=False, capture=None, waveform=None):
    line = None
    recover |= serial
    sof |= recover
    repeat |= sof

    def wire():
        pads = 8 if line is None else line.sample(sim.model.pads_oe, sim.model.pads_out)
        return pads & ~1 if sof else pads

    sim = Sim(pads=wire)
    if sof:
        arm(sim.host, cadence="sof", first_frame=2046, ack_retry=recover,
            early_grant=recover and not serial)
    else:
        (arm if repeat else prepare)(sim.host)
    sim.host.bus = service = Traffic(sim.host.bus)
    print(f"Armed at 48 MHz after {len(sim.out)} setup clocks. SPI idle from here.")
    # Ethernet link type. Packet times in microseconds from setup return.
    pcap = bytearray(pack("<IHHIIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1))
    origin = len(sim.out)
    toggle = 0
    previous = None
    last = None
    for i, text in enumerate(reports):
        start = len(sim.out) - origin
        duplicate = text in ("retry", "bad-retry")
        if duplicate:
            if not recover or last is None:
                raise ValueError("retry needs --recover or --serial and a previous valid report")
            report, fault = last, "crc" if text == "bad-retry" else None
        else:
            report, fault = parse(text)
        pid = ("DATA0", "DATA1")[toggle ^ int(duplicate)]
        number = (2046 + i) % 2048 if sof else None
        line = Probe(report, pid=pid, repeat=repeat, fault=fault, frame_number=number)
        if sof:
            sim.run(48_000 + (8192 if i == 0 else 0))
        else:
            sim.run(4608 if repeat else 4032)
        assert line.check(None if fault else report, duplicate=duplicate and not fault)
        if sof:
            print(f"{start + line.sof_start:6}  SOF {number}")
            if previous is not None:
                assert start + line.token_start - previous == 48_000
            previous = start + line.token_start
        print(f"{start + line.token_start:6}  USB IN 11.1  {pid}  {report.hex()}")
        if fault:
            print("        Corrupt CRC. No ACK or frame.")
            continue
        print(f"        ACK at {start + line.ack_start}, USB released at {start + line.usb_end}")
        if duplicate:
            print("        Previous toggle. No second Ethernet frame.")
            continue
        last = report
        toggle ^= 1
        print(f"        Ethernet enabled at {start + line.ether_start}, released at {start + line.ether_end}")
        if line.usb_end > line.ether_start:
            print(f"        Both outputs enabled for {line.usb_end - line.ether_start} clocks.")
        print(f"        UDP 192.0.2.1:47000 -> 192.0.2.2:48000  {line.raw[50:-4].hex()}")
        print(f"        IPv4 and UDP checksums valid. Ethernet FCS {line.raw[-4:].hex()} valid.")
        # Capture only bytes decoded on the wire. As on a network interface,
        # omit preamble, delimiter and FCS. Timestamp the first MAC octet.
        first = start + line.ether_start + 1 + round(64 * 4.8)
        frame = line.raw[8:-4]
        pcap.extend(pack("<IIII", *divmod(first // 48, 1_000_000), len(frame), len(frame)))
        pcap.extend(frame)
    assert service.reads == service.writes == 0
    if capture:
        capture.write_bytes(pcap)
    if waveform:
        write_vcd(sim, waveform)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="*", help="16 hex digits each. Prefix bad- to flip a CRC bit.")
    parser.add_argument("--repeat", action="store_true", help="use the rearming program")
    parser.add_argument("--sof", action="store_true", help="use timed SOF and IN at one millisecond intervals")
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument("--recover", action="store_true", help="send SOF, ACK retries and overlap fresh traffic")
    profile.add_argument("--serial", action="store_true", help="same retry handling, start Ethernet after ACK")
    parser.add_argument("--capture", type=Path, help="Ethernet packet capture (pcap)")
    parser.add_argument("--waveform", type=Path, help="all signal changes (VCD)")
    args = parser.parse_args()
    default = ["7fc3ff018000a601"]
    if args.recover or args.serial:
        default.extend(["bad-retry", "retry", "abffffffffffffcd"])
    elif args.repeat or args.sof:
        default.extend(["bad-1234567890abcdef", "abffffffffffffcd"])
    try:
        demo(args.reports or default, repeat=args.repeat or len(args.reports) > 1,
             sof=args.sof, recover=args.recover, serial=args.serial,
             capture=args.capture, waveform=args.waveform)
    except ValueError as error:
        parser.error(str(error))
