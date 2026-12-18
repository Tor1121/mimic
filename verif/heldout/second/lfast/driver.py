"""Non-blind second attempt. Frame opaque bytes for the original LfastTx."""

# AN5134 figure 2 gives the lengths. The header values are experimental,
# inferred from the pinned decoder's annotations for channel A with CTS set.
HEADERS = {4: 0x29, 8: 0x49, 12: 0x69, 36: 0xe9}


def channel_a(payload):
    """Return a (header, payload) frame. The caller owns any SIPI fields."""
    if len(payload) not in HEADERS:
        raise ValueError("expected 4, 8, 12 or 36 bytes")
    return HEADERS[len(payload)], bytes(payload)
