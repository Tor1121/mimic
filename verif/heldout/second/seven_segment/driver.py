"""Non-blind second attempt. Use a closed 9 with the original LOOK program."""
from verif.heldout.runs3.seven_segment.driver import start as start_open


def start(host, sm, program, common_anode=False):
    """Keep the input at blank during setup, including the two table writes."""
    start_open(host, sm, program, common_anode)
    off = 0xff if common_anode else 0
    for point in (0, 1):
        host.store_write(9 + 16 * point, [(0x6f | (point << 7)) ^ off])
