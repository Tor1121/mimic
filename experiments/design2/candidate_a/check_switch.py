"""Switch receive windows over SPI on a single running candidate."""
from check_lengths import MODE, RD, R, select, frame, bad_frame, receiver, receive


def test_switch_and_block():
    assert MODE == "follow48", "Run this one on the candidate in tracking mode"
    port = receiver(spi=True)
    b, wire, _ = port
    h = b.host
    # Keep the same program, chip and store. Release the shared decoder only
    # between windows. Do not use a chip reset to change modes or recover.
    for index, mode in enumerate(("follow48", "off40", "fixed48", "off40", "follow48", "off40")):
        if index:
            h.coder_config(nrzi=False, stuff=0)
            select(b, wire, mode)
            h.coder_config(nrzi=False, stuff=0, pair=RD, manchester=True)
        code = {"off40": 0, "fixed48": 1, "follow48": 2}[mode]
        for wrong in sorted({0, 1, 2} - {code}):
            b.bus.write(R.MRX_CLOCK, wrong)
            assert b.bus.read(R.MRX_CLOCK) == code
        packet = frame((64, 65, 1517, 1518, 511, 512)[index])
        receive(port, bad_frame(packet))
        receive(port, packet)
        assert b.bus.read(R.MRX_CLOCK) == code
    h.coder_config(nrzi=False, stuff=0)
    select(b, wire, "follow48")
    h.clear()
    assert b.bus.read(R.MRX_CLOCK) == 0
