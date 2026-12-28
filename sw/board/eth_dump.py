"""Print frames on the 40 MHz Ethernet build without answering them.

    >>> import pico_fpga, eth_dump
    >>> host = pico_fpga.connect(clk_hz=40000000)
    >>> eth_dump.run(host)

Copy eth_store_demo.py and eth_ping.py too. Each line gives the byte count
(including the CRC), source, destination, EtherType and verdict. A dash
stands for a field that did not arrive. Beyond 1,518 bytes the chip stops
counting. It takes one frame at a time and keeps sending link pulses.
"""
import eth_store_demo


def _mac(addr):
    return ":".join("%02x" % b for b in addr) if len(addr) == 6 else "-"


def _line(eth, raw, state):
    kind = "%02x%02x" % (raw[12], raw[13]) if len(raw) >= 14 else "-"
    return "%s -> %s %s %s" % (_mac(raw[6:12]), _mac(raw[:6]), kind, state)


def run(host, log=print, td=4, rd=6, count=None, wait=None, pulse_log2=18):
    """Print up to count frames, or keep listening until Ctrl-C."""
    return eth_store_demo.capture(host, _line, log, td, rd, count, wait, pulse_log2)
