#!/usr/bin/env python3
"""The laptop's side of the CAN test (docs/parts-tests.md): answer every
frame from Mimic with all its data bits turned round.

    pip install python-can pyserial
    python3 sw/pc/parts_can.py slcan COM7            an adapter that is a serial port (slcan firmware)
    python3 sw/pc/parts_can.py gs_usb 0              candleLight firmware (needs: pip install "python-can[gs-usb]")
    python3 sw/pc/parts_can.py socketcan can0        Linux, after: sudo ip link set can0 up type can bitrate 125000

The adapter's own CAN controller acknowledges the frames, checks their CRC
and makes the CRC of the answers. Nothing of this project is in that.
Leave it running, start the test on the Pico, stop it with Ctrl-C.
"""
import argparse
import sys

FIRST, LAST = 0x100, 0x1FF


def answer(ident, data):
    """The reply to a frame, or None for a frame that is not Mimic's."""
    if not FIRST <= ident <= LAST:
        return None
    return ident + 0x100, bytes(b ^ 0xFF for b in data)


def serve(receive, send, log=print, running=lambda: True):
    """receive() gives (identifier, data) or None, send() takes the same."""
    count = 0
    while running():
        frame = receive()
        reply = answer(*frame) if frame else None
        if reply:
            send(*reply)
            count += 1
            log("%03x %s -> %03x %s" % (frame[0], frame[1].hex(" "), reply[0], reply[1].hex(" ")))
    return count


def main():
    p = argparse.ArgumentParser(description="Answer Mimic's CAN frames.")
    p.add_argument("interface", help="slcan, gs_usb, socketcan or another interface of python-can")
    p.add_argument("channel", help="COM7, 0, can0 ...")
    p.add_argument("--bitrate", type=int, default=125000)
    a = p.parse_args()
    import can                                      # python-can
    channel = int(a.channel) if a.interface == "gs_usb" else a.channel
    with can.Bus(interface=a.interface, channel=channel, bitrate=a.bitrate) as bus:
        print("listening at %d bit/s, Ctrl-C stops" % a.bitrate)

        def receive():
            m = bus.recv(0.5)
            if m is None or m.is_extended_id or m.is_remote_frame or m.is_error_frame:
                return None
            return m.arbitration_id, bytes(m.data)
        try:
            serve(receive, lambda i, d: bus.send(can.Message(arbitration_id=i, data=d, is_extended_id=False)))
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    sys.exit(main())
