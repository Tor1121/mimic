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
        chip.clk = 0;
        chip.eval();
        chip.clk = 1;
        chip.eval();
        pins = (chip.uio_oe & chip.uio_out) | (~chip.uio_oe & pulls);
        if (trace) *trace++ = pins;
    }
    return pins | (chip.uio_oe << 8) | (chip.uo_out << 16);
}

// The optional keyboard samples Ethernet RX on both half cycles.
extern "C" int keyboard_clock(int spi, int falling, int rising) {
    chip.ui_in = spi;
    chip.uio_in = falling;
    chip.clk = 0;
    chip.eval();
    chip.uio_in = rising;
    chip.clk = 1;
    chip.eval();
    return chip.uio_out | (chip.uio_oe << 8) | (chip.uo_out << 16);
}
