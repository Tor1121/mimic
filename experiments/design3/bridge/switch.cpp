// SPDX-License-Identifier: Apache-2.0
// Resolve two live RTL cores. Use recorded outputs as checks only.
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
#include "Vswitch_top.h"

static uint32_t get32(const uint8_t* p) {
    return p[0] | (p[1] << 8) | (p[2] << 16) | (uint32_t(p[3]) << 24);
}

static int fail(unsigned n, const char* what, uint32_t got, uint32_t want) {
    std::fprintf(stderr, "clock %u: %s got %08x expected %08x\n", n, what, got, want);
    return 1;
}

static void reset(Vswitch_top& t) {
    t.clk = t.rst_n = t.pads_in = t.direct_addr = t.direct_we = t.direct_re = t.direct_wdata = 0;
    t.serial = t.sck = t.mosi = 0;
    t.csn = 1;
    t.eval();
    for (int k = 0; k < 3; ++k) {
        t.clk = 1; t.eval();
        t.clk = 0; t.eval();
    }
    t.rst_n = 1; t.eval();
    t.clk = 1; t.eval();
}

struct Checker {
    unsigned writes = 0, reads = 0, bits = 0;
    int step(Vswitch_top& t, const uint8_t* record, unsigned i,
             bool serial=false, bool active=false, uint8_t drive=2) {
        const uint8_t op = record[4], addr = record[5];
        const uint32_t data = get32(record + 6);
        const uint16_t output = record[10] | (record[11] << 8);
        if ((drive & 0xe0) || (drive & 8 && (drive & 3) != 1)) return 2;
        if (op & 1) {
            t.pads_in = record[2] | (record[3] << 8);
            t.eval();
        }
        t.clk = 0; t.eval();
        t.pads_in = record[0] | (record[1] << 8);
        t.serial = serial;
        t.csn = (drive >> 1) & 1;
        t.sck = drive & 1;
        t.mosi = (drive >> 2) & 1;
        t.direct_we = !serial && (op & 2);
        t.direct_re = !serial && (op & 4);
        if (!serial && (op & 6)) {
            t.direct_addr = addr;
            t.direct_wdata = (op & 2) ? data : 0;
        }
        t.eval();
        // Check chronological agreement before the core accepts this edge.
        if (serial && !t.filter_on) return fail(i, "filter", t.filter_on, 1);
        const unsigned strobes = t.spi_we * 2 + t.spi_re * 4;
        const unsigned expected = active ? op & 6 : 0;
        if (strobes != expected) return fail(i, "strobes", strobes, expected);
        if (serial && !active && (op & 6)) return fail(i, "live request", op & 6, 0);
        if (strobes && t.spi_addr != addr) return fail(i, "address", t.spi_addr, addr);
        if (t.spi_we && t.spi_wdata != data) return fail(i, "MOSI word", t.spi_wdata, data);
        if ((op & 8) && t.rdata != data) return fail(i, "read word", t.rdata, data);
        writes += t.spi_we;
        reads += t.spi_re;
        if (drive & 8) {
            unsigned want = (drive >> 4) & 1;
            if (t.miso != want) return fail(i, "MISO bit", t.miso, want);
            ++bits;
        }
        t.clk = 1; t.eval();
        if (t.pads_out != output) return fail(i, "output", t.pads_out, output);
        if (t.pads_oe != record[12]) return fail(i, "enable", t.pads_oe, record[12]);
        return 0;
    }
};

int main(int argc, char** argv) {
    Verilated::commandArgs(argc, argv);
    uint8_t header[36];
    if (std::fread(header, 1, sizeof header, stdin) != sizeof header ||
        std::memcmp(header, "BR02", 4) != 0) return 2;
    const unsigned n = get32(header + 4), start = get32(header + 8);
    const unsigned stop = get32(header + 12), count = get32(header + 16);
    const unsigned m = get32(header + 20), common = get32(header + 24);
    const unsigned mask_start = get32(header + 28), mask_end = get32(header + 32);
    if (!(start < stop && stop <= n && n <= 2000000 && count > 0 && count <= stop - start)) return 2;
    if (m && !(m <= 2000000 && common < m && common < n && common > 3 && stop == n-3 &&
               start >= n-common && mask_start <= mask_end && mask_end <= common-3)) return 2;
    if (!m && (common || mask_start || mask_end)) return 2;
    std::vector<uint8_t> pins(count), peripheral(16*n), master(16*m);
    for (auto* bytes : {&pins, &peripheral, &master}) {
        if (!bytes->empty() && std::fread(bytes->data(), 1, bytes->size(), stdin) != bytes->size()) return 2;
    }
    if (std::fgetc(stdin) != EOF) return 2;
    Vswitch_top d("peripheral"), h("host");
    reset(d);
    reset(h);
    Checker checker;
    // Initial bus uploads can have different lengths. Both computers
    // must start their shared clock just after the host enable.
    for (unsigned i = 0; i < m-common; ++i) {
        if (int err = checker.step(h, master.data()+16*i, i)) return err;
    }
    for (unsigned i = 0; i < n; ++i) {
        uint8_t* dr = peripheral.data()+16*i;
        if (i >= n-common) {
            const unsigned clock = i-(n-common), j = clock+(m-common);
            uint8_t* hr = master.data()+16*j;
            const unsigned he = h.pads_oe & 12, de = d.pads_oe & 12;
            if ((he && he != 12) || (de && de != 12) || (he & de))
                return fail(clock, "USB collision", he | de, 0);
            const uint8_t pair = (he ? h.pads_out : de ? d.pads_out : 8) & 12;
            const bool missed = clock >= mask_start && clock < mask_end;
            if (missed && !he) return fail(clock, "masked sender", he, 12);
            const uint8_t seen = missed ? 8 : pair;
            // Only peripheral RD is an external input. Sample the
            // actual resolved outputs before stepping either core.
            if (hr[0] != pair || hr[1] || hr[4]) return fail(clock, "host cable", hr[0], pair);
            hr[0] = pair;
            for (int k = 0; k <= int(dr[4] & 1); ++k) {
                uint8_t level = (dr[2*k] & 64) | seen;
                if (dr[2*k] != level || dr[2*k+1]) return fail(clock, "device cable", dr[2*k], level);
                dr[2*k] = level;
            }
            if (int err = checker.step(h, hr, j, true)) return err;
        }
        const bool serial = i >= start && i < stop;
        const bool active = serial && i-start < count;
        if (int err = checker.step(d, dr, i, serial, active, active ? pins[i-start] : 2)) return err;
    }
    h.final();
    d.final();
    if (!checker.writes || !checker.reads || checker.bits != 32*checker.reads) return 2;
    std::printf("%u host, %u device, %u coupled clocks, %u writes, %u reads, %u MISO bits identical\n",
                m, n, common, checker.writes, checker.reads, checker.bits);
    return 0;
}
