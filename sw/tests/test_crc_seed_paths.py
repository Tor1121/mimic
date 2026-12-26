"""Both units observe the new profile on the very first enabled clock."""
import pytest

from mimic import regs as R
from util import Bench, start


@pytest.mark.parametrize("width", range(1, 33))
def test_first_comparison_and_step(width):
    # No wait between selecting the profile, reading OK and giving it data.
    b = Bench()
    b.host.crc_route(2)
    expected = []
    for sm, size in enumerate((width, 33 - width)):
        mask = (1 << size) - 1
        poly = (0xA1B2C3D5 >> (32 - size)) | 1
        if sm:
            seed = 0xA55A3579 & mask
            b.host.crc_config(1, size, poly, residue=seed, init=seed)
        else:
            seed = mask
            b.host.crc_config(0, size, poly, residue=seed, init_ones=True)
        bit = size & 1
        shifted = (seed << 1) & mask
        if (seed >> (size - 1)) != bit:
            shifted ^= poly
        expected.append(shifted << (32 - size))
        start(b, f"""
            .program first
            set pins, {1 + 4 * sm}
            jmp pin matched
            irq {sm}
        matched:
            out x, 1
            set pins, 0
        done:
            jmp done
        """, sm=sm, set_pins=(24, 3), crc=(), tx=(bit,),
              out_shift=(True, True, 1), enable=False,
              jmp_pin=(R.VPIN_AUX_OK if sm else R.VPIN_CRC_OK,))
    b.host.enable_in_sync(3)
    b.run(16)
    assert b.model.irq == 0
    assert [b.host.crc_value(aux=aux) for aux in (False, True)] == expected
