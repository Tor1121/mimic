#!/usr/bin/env python3
"""The laptop's side of the DMX512 test (docs/parts-tests.md): read each
frame of lighting levels, and answer a faultless one with every level the
other way round.

    pip install pyserial
    python3 sw/pc/parts_dmx.py COM8                  (Linux: /dev/ttyUSB0)

The adapter has to manage 250,000 baud and a break. Leave the program
running, start the test on the Pico, stop it with Ctrl-C.
"""
import argparse
import sys
import time

SLOTS = 24
MARKS = b"\x00\xa5\x5a"                             # start code 0, then the first two levels


def find(data):
    """The last whole and faultless frame in what the port has read, and
    what is left of the bytes after it. A break reads as one or more zeros,
    depending on the adapter, so a frame is known by its marks and its sum."""
    frame = None
    while True:
        at = data.find(MARKS)
        if at < 0:
            return frame, data[-2:]
        levels = data[at + 1:at + 1 + SLOTS]
        if len(levels) < SLOTS:
            return frame, data[at:]
        if sum(levels[:-1]) & 255 == levels[-1]:
            frame, data = bytes(levels), data[at + 1 + SLOTS:]
        else:
            data = data[at + 1:]


def answer(levels):
    """Start code and levels of the reply, as bytes for the port."""
    return bytes([0]) + bytes(v ^ 255 for v in levels)


def serve(port, log=print, running=lambda: True, sleep=time.sleep):
    data, count = b"", 0
    while running():
        data += port.read(max(1, port.in_waiting))
        frame, data = find(data)
        if frame:
            sleep(0.010)                            # the Pico needs about 3 ms to let go of the pair and listen
            port.break_condition = True
            sleep(0.001)
            port.break_condition = False
            port.write(answer(frame))
            port.flush()
            count += 1
            log("frame %d: %s" % (frame[2], frame.hex(" ")))
    return count


def main():
    p = argparse.ArgumentParser(description="Answer Mimic's DMX512 frames.")
    p.add_argument("port", help="COM8, /dev/ttyUSB0 ...")
    a = p.parse_args()
    import serial                                   # pyserial
    with serial.Serial(a.port, 250000, stopbits=serial.STOPBITS_TWO, timeout=0.05) as port:
        print("listening at 250000 baud, Ctrl-C stops")
        try:
            serve(port)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    sys.exit(main())
