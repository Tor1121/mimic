// SPDX-License-Identifier: Apache-2.0
// Replay captured pins into the serial side of the existing core + SPI harness.
// The reference bench samples outputs after the falling edge, before the next rise.
#include "Vswitch_top.h"
#include <array>
#include <cstdio>
#include <cstdint>

static int mismatch(unsigned n, const char *name, unsigned seen, unsigned expected) {
    std::fprintf(stderr, "clock %u: %s got %u expected %u\n", n, name, seen, expected);
    return 1;
}

int main() {
    Vswitch_top chip;
    chip.serial = 1;
    chip.csn = 1;
    chip.sck = chip.mosi = chip.rst_n = chip.clk = 0;
    chip.pads_in = 0x100;
    chip.direct_we = chip.direct_re = chip.direct_addr = chip.direct_wdata = 0;
    chip.eval();
    for (int k = 0; k < 16; ++k) {
        chip.rst_n = k >= 4;
        chip.clk = 1; chip.eval();
        chip.clk = 0; chip.eval();
    }
    unsigned n = 0, reads = 0, writes = 0, cut = 0, last = 0, low = 0, driven = 0;
    unsigned gpio = 0;
    enum Pin { STOP, CS, SCK, MOSI, MISO, SDA, SCL, EXT, CLAIM, RD, PLUS, MINUS, OE, LENGTH };
    std::array<uint8_t, LENGTH> p;
    while (const auto len = std::fread(p.data(), 1, p.size(), stdin)) {
        if (len != p.size()) return 2;
        if (p[STOP] && !cut) cut = n;
        if (cut && (!p[STOP] || !p[CS] || p[SCK])) return 2;
        chip.csn = p[CS];
        chip.sck = p[SCK];
        chip.mosi = p[MOSI];
        // SpiMaster._lead makes SPI changes before each rising edge.
        // pins() observes the outputs after that edge, then changes GPIO.
        // Its first sample is already inside the first CS assertion.
        chip.pads_in = gpio | (p[CS] << 8) | (p[SCK] << 9) | (p[MOSI] << 10);
        chip.eval();
        if (n) {
            if (chip.spi_we || chip.spi_re) {
                if (cut) return mismatch(n, "bus access after cutoff", 1, 0);
                if (chip.spi_addr == 0x6a || chip.spi_addr == 0x6b)
                    return mismatch(n, "new option register", chip.spi_addr, 0);
                last = n;
                reads += chip.spi_re;
                writes += chip.spi_we;
            }
            chip.clk = 1; chip.eval();
            chip.clk = 0; chip.eval();
        }
        const unsigned enable = (p[CLAIM] << 2) | (p[OE] << 4);
        const unsigned pair = p[PLUS] | (p[MINUS] << 1);
        if (chip.miso != p[MISO]) return mismatch(n, "MISO", chip.miso, p[MISO]);
        if (chip.pads_oe != enable) return mismatch(n, "output enable", chip.pads_oe, enable);
        if ((chip.pads_out >> 4 & 3) != pair)
            return mismatch(n, "transmit", chip.pads_out >> 4 & 3, pair);
        if ((enable & chip.pads_out & 4) || ((p[CLAIM] || p[EXT]) && p[SDA]))
            return mismatch(n, "SDA", 1, 0);
        if (cut) {
            low += p[CLAIM];
            driven += p[OE] == 3;
        }
        gpio = (p[SDA] << 2) | (p[SCL] << 3) | (p[RD] << 6);
        ++n;
    }
    if (std::ferror(stdin) || !cut || !writes || !(low || driven)) return 2;
    std::printf("{\"clocks\":%u,\"cutoff\":%u,\"last_access\":%u,\"writes\":%u,"
                "\"reads\":%u,\"sda_low\":%u,\"transmit\":%u}\n",
                n, cut, last, writes, reads, low, driven);
    return 0;
}
