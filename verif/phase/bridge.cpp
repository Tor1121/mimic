// Clock the two-edge replay wrapper from the unmodified software drivers.
#include "Vreplay_top.h"
static Vreplay_top *t;

extern "C" void start_chip() {
    if (!t) t = new Vreplay_top;
    t->clk = t->rst_n = t->bus_addr = t->bus_we = t->bus_re = t->pads_in = 0;
    t->bus_wdata = 0;
    t->eval();
    for (int i = 0; i < 3; ++i) {
        t->clk = 1; t->eval();
        t->clk = 0; t->eval();
    }
    t->rst_n = 1; t->eval();
    t->clk = 1; t->eval();
}

extern "C" unsigned cycle(unsigned mid, unsigned pins, int addr, int write, unsigned data) {
    t->pads_in = mid; t->eval();
    t->clk = 0; t->eval();
    t->pads_in = pins;
    t->bus_we = write;
    t->bus_re = addr >= 0 && !write;
    if (addr >= 0) {
        t->bus_addr = addr;
        t->bus_wdata = data;
    }
    t->eval();
    unsigned value = t->bus_rdata;
    t->clk = 1; t->eval();
    return value;
}

extern "C" unsigned drives() {
    return (t->pads_oe << 8) | (t->pads_out & 255);
}
