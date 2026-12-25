// Clock the unmodified TT top. Resolve released pads with external pulls.
#include "Vchip.h"
static Vchip chip;
extern "C" int clocks(int n, int spi, int pulls, unsigned char *trace) {
    chip.ena = 1;
    chip.rst_n = spi >= 0;
    chip.ui_in = spi;
    int pins = 0;
    while (n--) {
        chip.uio_in = (chip.uio_oe & chip.uio_out) | (~chip.uio_oe & pulls);
        if (pulls == 256) { int bus = ~(chip.uio_oe | (chip.uio_oe >> 4)) & 15; chip.uio_in = bus * 17; }
        if (pulls == 257) chip.uio_in = (chip.uio_oe & 3) ? 0 : 3;
        chip.clk = 0;
        chip.eval();
        chip.clk = 1;
        chip.eval();
        pins = (chip.uio_oe & chip.uio_out) | (~chip.uio_oe & pulls);
        if (pulls == 256) pins = chip.uio_in;
        if (pulls == 257) pins = chip.uio_in;
        if (trace) *trace++ = pulls == 258 ? chip.uo_out >> 4 : pins;
    }
    return pins | (chip.uio_oe << 8) | (chip.uo_out << 16);
}
