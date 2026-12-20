"""Check every memory address touched by both streams in one transfer.

All counts use rising clock edges. Time 1 is the first edge after the
single write to start both streams. See the separate RTL proofs for
the bounds on arrivals, the queue and the sender.
"""
from collections import namedtuple

Limit = namedtuple("Limit", "lead words address tx_index last_read first_write")


def receive_bound(index):
    """Minimum clocks to obtain enough bits to write word index."""
    bits = max(0, 16 * (index + 1) - 32)
    # 47 * bits <= 10 * clocks + 101
    return max(0, (47 * bits - 101 + 9) // 10)


def send_bound(index):
    """Latest clock of taking the word from the queue. SRAM was read earlier."""
    if index == 0:
        return 31
    return 31 + 82 + (index - 1) * 77


def shared():
    """Return a bound for every pair of length and shared address."""
    for count in range(36, 764):
        first = 1024 - count
        for address in range(first, 761):
            index = address - first
            latest = send_bound(index)
            earliest = receive_bound(address)
            yield Limit(earliest - latest, count, address, index, latest, earliest)


if __name__ == "__main__":
    windows = list(shared())
    print("Shared words checked", len(windows))
    print("Tightest bound", min(windows))
    if min(windows).lead <= 0:
        raise SystemExit("Possible overwrite before transmission")
