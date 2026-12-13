// Replays on the Verilog what a test gave the reference model.
//
// Standard input: one record of 16 bytes for every clock,
//   pads_in u16, mid u16, flags u8, addr u8, data u32, pads_out u16, pads_oe u8, three bytes unused
// flags: 1 = `mid` is given (the pads at the falling edge), 2 = the host writes
// `data`, 4 = the host reads, 8 = `data` is what the model answered that read.
// The clocking is that of verif/lockstep/test_lockstep.py: the pads and the
// bus change just after the falling edge, the read data is looked at before
// the rising edge, and the pads the chip drives just after it.
// Exit 0 and "identical" if every clock agreed; exit 1 at the first that did not.
#include <cstdio>
#include <cstdint>
#include <cstring>
#include "Vreplay_top.h"
#include "verilated.h"

static uint32_t u32(const unsigned char *p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }
static uint16_t u16(const unsigned char *p) { return p[0] | p[1] << 8; }

int main(int argc, char **argv) {
    Verilated::commandArgs(argc, argv);
    Vreplay_top *t = new Vreplay_top;
    t->clk = 0; t->rst_n = 0; t->bus_addr = 0; t->bus_we = 0; t->bus_re = 0; t->bus_wdata = 0; t->pads_in = 0;
    t->eval();
    for (int i = 0; i < 3; i++) { t->clk = 1; t->eval(); t->clk = 0; t->eval(); }
    t->rst_n = 1; t->eval();                    // reset is let go after a falling edge
    t->clk = 1; t->eval();                      // and the first clock out of reset goes by

    unsigned char r[16];
    unsigned long n = 0;
    while (fread(r, 1, 16, stdin) == 16) {
        uint16_t pads = u16(r), mid = u16(r + 2);
        uint8_t flags = r[4], addr = r[5];
        uint32_t data = u32(r + 6);
        uint16_t want_out = u16(r + 10);
        uint8_t want_oe = r[12];
        if (flags & 1) { t->pads_in = mid; t->eval(); }
        t->clk = 0; t->eval();
        t->pads_in = pads;
        t->bus_we = (flags & 2) ? 1 : 0;
        t->bus_re = (flags & 4) ? 1 : 0;
        // With no access the address and data lines stay as they are, as the
        // SPI port leaves them: a write that waits for the sequencer (a page
        // word of the store's was in its way) is made again from them.
        if (flags & 6) {
            t->bus_addr = addr;
            t->bus_wdata = (flags & 2) ? data : 0;
        }
        t->eval();
        if ((flags & 8) && t->bus_rdata != data) {
            printf("clock %lu: read of 0x%02x: the Verilog answers 0x%08x, the model answered 0x%08x\n",
                   n, addr, t->bus_rdata, data);
            return 1;
        }
        t->clk = 1; t->eval();
        if (t->pads_out != want_out || t->pads_oe != want_oe) {
            printf("clock %lu: the Verilog drives 0x%04x (enables 0x%02x), the model drove 0x%04x (0x%02x)\n",
                   n, t->pads_out, t->pads_oe, want_out, want_oe);
            return 1;
        }
        n++;
    }
    printf("%lu clocks identical\n", n);
    t->final();
    delete t;
    return 0;
}
