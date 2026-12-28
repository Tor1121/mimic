// Mode 0, four chip clocks per half period. All stimulus and checks use package pins.
#include "Vtt_um_tor1121_mimic.h"
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <vector>
using U = uint32_t;
using Words = std::vector<U>;
constexpr U wait0 = 0x2080, push = 0x8020, pull = 0x80a0, nop = 0xa042;
constexpr U exact4 = 0x40090000; // WDT exact, enabled, vector 4

struct Chip {
    Vtt_um_tor1121_mimic d;
    U clk = 0, release = 0, checks = 0;
    const char *name = "";
    void check(const char *what, U got, U expected) {
        ++checks;
        if (got != expected) {
            fprintf(stderr, "%s at clock %u: %s got %08x expected %08x\n",
                    name, clk, what, got, expected);
            std::exit(1);
        }
    }
    void tick(U n = 1) {
        while (n--) {
            if (++clk == release) d.uio_in = 1;
            d.clk = 0;
            d.eval();
            d.clk = 1;
            d.eval();
        }
    }
    void reset(const char *label) {
        name = label;
        release = 0;
        d.ena = 1;
        d.ui_in = 1;
        d.uio_in = 0;
        d.rst_n = 0;
        tick(6);
        d.rst_n = 1;
        tick(8);
    }
    U bit(U value) {
        d.ui_in = (value & 1) << 2;
        tick(4);
        U sample = d.uo_out >> 3 & 1;
        d.ui_in |= 2;
        tick(4);
        return sample;
    }
    U command(U cmd) {
        U status = 0;
        for (int i = 7; i >= 0; --i) status = status * 2 + bit(cmd >> i);
        return status;
    }
    U data(U v = 0, U bits = 32) {
        U out = 0;
        for (U i = 0; i < bits; ++i) out |= bit(v >> (i ^ 7)) << (i ^ 7);
        return out;
    }
    void end() {
        d.ui_in = 0;
        tick(4);
        d.ui_in = 1;
        tick(4);
    }
    void wr(U a, U v) { command(a | 128); data(v); end(); }
    U rd(U a) { command(a); U v = data(); end(); return v; }
    void reg(U a, U v) {
        char tag[24];
        snprintf(tag, sizeof tag, "read %02x", a);
        check(tag, rd(a), v);
    }
    void program(U machines, Words words, U addr = 0) {
        wr(0x0f, (machines << 8) | addr);
        command(0x90);
        for (U v : words) data(v, 16);
        end();
    }
    void store(U addr, Words words) {
        wr(0x1b, addr);
        command(0x9c);
        for (U v : words) data(v);
        end();
    }
    void inject(U instruction, U machine = 0) { wr(0x24 + machine * 16, instruction); }
    // Filtered command copies on clock 65, consumes on 73. A write reaches
    // the bus on 321, config lands on 322. WAIT sees GPIO two clocks late.
    void issue(U edge) { release = clk + edge - 3; }

    void pads() {
        reset("pads");
        reg(0x09, 0x01200404); reg(0x0e, 0x4d494d43); reg(0x0f, 0xf00);
        reg(0x01, 0x0f000f00); reg(0x2d, 0x2000);
        wr(0x06, 0xffff0001); reg(0x06, 1);
        wr(0x11, 0x10005); wr(0x12, 0x101); wr(0x13, 0x10004);
        reg(0x11, 5); reg(0x12, 1); reg(0x13, 4);
        inject(0xe083); inject(0xe002);
        reg(0x07, 2); reg(0x08, 3);
        check("driven", d.uio_out, 7); check("directions", d.uio_oe, 2);
        wr(0x0c, 1); reg(0x0d, 0xfb);  // only bit 1 driven, released pads high
        wr(0x60, 0xff00fb); wr(0x67, 0x40004);
        reg(0x60, 0xff00fb); reg(0x67, 0x40004); reg(0x0d, 0x040000fb);
        wr(0x13, 0); reg(0x0d, 0x400000ff);
        wr(0x67, 0); reg(0x0d, 255);
        wr(0x05, 0x85); reg(0x0a, 0x5f0);
        wr(0x0b, 0xffff0400); reg(0x0b, 0x400);
        wr(0x0c, 3); check("interrupt", d.uo_out & 4, 4);
        reg(0x0d, 0x8500ff); // loopback observes GPIO10 before IRQ mux
        wr(0x04, 4); check("masked", d.uo_out & 4, 0);
        wr(0x11, 0x405); wr(0x0c, 1); check("restore GPIO10", d.uo_out & 4, 4);
        wr(0x0c, 2); wr(0x0b, 0x1000);
        wr(0x28, exact4); inject(wait0);
        reg(0x0a, 0x11f0); check("watchdog IRQ", d.uo_out & 4, 4);
        wr(0x02, 1u << 28); check("W1C", d.uo_out & 4, 0);

        reset("pad priority");
        program(1, {0xe01f, 1});
        program(8, {0xe000 | 0x1000, 0x1001}); // side-set 1 beats main 0
        wr(0x55, 0x34000000);
        wr(0x00, 9); reg(0x07, 1); wr(0x00, 0);
        wr(0x25, 0xffffffff); reg(0x25, ~0u);
        inject(0xffff); // reserved SET, five side bits wrap from 31
        reg(0x07, 15);
    }

    void instructions() {
        reset("readback");
        program(5, {0xe025, 0xe043}, 31);
        reg(0x0f, 0x501); reg(0x24, 0xe043); reg(0x44, 0xe043); reg(0x34, 0);
        inject(31); reg(0x24, 0xe025);
        wr(0x21, 0x1f000 | (7 << 7)); wr(0x00, 1); // wrap 31 -> 7, reset word jumps to 0
        reg(0x29, 5); reg(0x2a, 3);
        wr(0x00, 0); inject(0x40); inject(0x80);
        reg(0x29, 4); reg(0x2a, 2);
        inject(0xa0c1); inject(0x4020); // IN X,32
        reg(0x2b, 4); reg(0x2d, 0x2020);
        wr(0x26, 0x87654321); inject(pull); inject(0x603f); inject(0x6042);
        reg(0x29, 0x07654321); reg(0x2a, 1); reg(0x2c, 0); reg(0x2d, 0x2020);
        inject(0x80); reg(0x2a, 0); inject(0x80); reg(0x2a, ~0u);
        inject(wait0); reg(0x24, wait0); reg(0x2d, 0x0a002020);
        wr(0x00, 16); reg(0x2d, 0x2000); reg(0x2b, 0);
        wr(0x6a, ~0u); reg(0x6a, 0xdf); wr(0x00, 16);
        wr(0x21, 0x7fffffff); reg(0x21, 0x7fffff9f);
        wr(0x05, 1); check("virtual masked", rd(0x0d) >> 16, 0);
        inject(wait0); reg(0x24, 0xe043); reg(0x21, 0xffffff9f);
        wr(0x00, 16); inject(0x20e0); // V0 ignores WAIT JMPPIN
        reg(0x2d, 0x2000);
        inject(0xe035); inject(0xa0f9); reg(0x2c, 0x57ffffff);
        wr(0x6a, 0); wr(0x00, 16); reg(0x21, 0x7f01ff9f);
        reset("output modes");
        wr(0x6a, 1); wr(0x00, 16); wr(0x31, 0x60000); wr(0x35, 0x14100000);
        inject(0xe001, 1); inject(0xe000); reg(0x07, 1); // sticky SM1
        inject(0x6001, 1); inject(0xe000); reg(0x07, 0); // transparent OUT releases
        reset("stage");
        wr(0x06, 1); wr(0x6a, 16); wr(0x00, 16);
        program(1, {wait0, 0xe001, 2});
        program(2, {0x20a0, 0xe001, 2}); wr(0x35, (1 << 26) | (1 << 5));
        wr(0x00, 3); d.uio_in = 1;
        tick(2); check("GPIO", d.uio_out, 1);
        tick(); check("WAIT PIN", d.uio_out, 3);
    }

    void divider() {
        for (U measured : {0, 64}) {
            reset("fraction timing");
            wr(0x6a, measured); wr(0x00, 16);
            program(1, {0xe001, 0xe000}); wr(0x21, 1 << 12);
            wr(0x20, 0x380ff); reg(0x20, 0x38000);
            command(0x80); data(0x101); d.ui_in = 0; tick(); // CTRL accepted
            U next = 1, level = 0;
            for (U t = 1; t <= 25; ++t) {
                tick();
                if (t == 4) d.ui_in = 1;
                if (t == next) {
                    level ^= 1;
                    next += 3 + (measured ? (t > 4 && level) : !level);
                }
                check("fractional pad", d.uio_out, level);
            }
            wr(0x20, 0); reg(0x20, 0);
            wr(0x00, 0x101); level = d.uio_out;
            tick(65529); check("max period", d.uio_out, level);
            tick(); check("next tick", d.uio_out, level ^ 1);
            wr(0x20, 0x10000); reg(0x20, 0x10000); // old countdown still running
            U old = d.uio_out;
            tick(10); check("no automatic restart", d.uio_out, old);
            wr(0x00, 0x101); old = d.uio_out;
            tick(); check("restarted", d.uio_out, old ^ 1);
        }
        reset("edge sync versus restart");
        wr(0x06, 1); wr(0x20, 32 << 16); wr(0x28, 1 << 13);
        program(1, {0xe001, 1}); release = clk + 321;
        wr(0x00, 0x101); check("restart wins", d.uio_out, 1);
    }

    void collisions() {
        for (U t : {320, 321, 322}) {
            reset("IRQ set vs host clear");
            program(1, {wait0, 0xc000, 2}); wr(0x00, 1);
            issue(t); wr(0x04, 1); reg(0x04, t >= 321);
            reset("WAIT IRQ clear vs host set");
            wr(0x05, 1); program(1, {wait0, 0x20c0, 2}); wr(0x00, 1);
            issue(t); wr(0x05, 1); reg(0x04, t <= 321);
            reset("restart vs push");
            program(1, {0xe027, 0xa0c1, wait0, push, 4}); wr(0x00, 1);
            issue(t); wr(0x00, 16); reg(0x03, t <= 321 ? 16 : 0);
            reg(0x23, t <= 321 ? 4 : 3); reg(0x2b, 0);
            if (t <= 321) reg(0x27, 7);
            reset("empty pull vs write");
            program(1, {wait0, pull, 2}); wr(0x00, 1);
            issue(t); wr(0x26, 91); reg(0x2c, 91); reg(0x03, 0);
            reg(0x02, t <= 321 ? 1 << 24 : 0);
            reset("full pull vs write");
            for (U i : {1, 2, 3, 4}) wr(0x26, i);
            program(1, {wait0, pull, 2}); wr(0x00, 1);
            issue(t); wr(0x26, 5); reg(0x2c, 1); reg(0x03, t < 321 ? 4 : 3);
            reg(0x02, t < 321 ? 0 : 1 << 16);
            reset("link vs TX producer");
            wr(0x38, 2048); program(1, {0xe027, 0xa0c1, wait0, push, 4}); wr(0x00, 1);
            issue(t - 1); wr(0x36, 8); reg(0x03, 0x200);
            inject(pull, 1); reg(0x3c, t < 321 ? 7 : 8);
            inject(pull, 1); reg(0x3c, t < 321 ? 8 : 7);
            reset("join flush vs push");
            program(1, {0xe027, 0xa0c1, wait0, push, 4}); wr(0x00, 1);
            issue(t + 1); wr(0x22, 0x800c0000);
            reg(0x03, t == 322 ? 16 : 0); reg(0x02, 0);
        }
        for (U action : {0x00, 0x02, 0x24}) {
            reset("watchdog edge");
            wr(0x2e, 327); wr(0x28, exact4);
            program(1, {wait0, 1, 2, 3, 4, 5});
            wr(0x00, 1); // 7 ticks to CS gap end + 321 through next bus write
            wr(action, action == 0 ? 16 : action == 2 ? ~0u : 5);
            reg(0x02, 1 << 28); reg(0x23, action == 0x24 ? 5 : 4);
        }
        reset("lower running limit");
        wr(0x2e, 0xffffff); wr(0x28, exact4);
        program(1, {wait0, 1, 2, 3, 4}); wr(0x00, 1);
        tick(4096); reg(0x23, 0); wr(0x2e, 0xff000001);
        reg(0x2e, 0); reg(0x23, 4); reg(0x02, 1 << 28);

        reset("joined");
        wr(0x22, 0x800c0000);
        for (U round : {0, 1}) {
            for (U i = 1; i <= 8; ++i) {
                inject(0xe020 | i); inject(0xa0c1); inject(push);
            }
            reg(0x03, 128); inject(0x8000); reg(0x02, 1);
            for (U i = 1; i <= 8; ++i) reg(0x27, i);
        }
        wr(0x22, 0x400c0000);
        for (U i = 1; i <= 8; ++i) wr(0x26, i);
        reg(0x03, 8);
        for (U i = 1; i <= 8; ++i) { inject(pull); reg(0x2c, i); }
        wr(0x22, 0xc0000000); reg(0x01, 0x0f010f01);
        reg(0x27, 0); wr(0x26, 1); reg(0x02, 0x10101);
    }

    void cuts() {
        reset("abort and next frame");
        program(1, {0xe025, 0xa0c1, push, 0xe026, 0xa0c1, push, 6});
        wr(0x00, 1);
        command(0x27); end(); reg(0x03, 32);
        command(0x27); data(0, 1); end(); reg(0x03, 16); reg(0x27, 6);
        command(0x80 | 0x26); data(~0u, 31); end(); reg(0x03, 0);
        wr(0x26, 0x80000001); inject(pull); reg(0x2c, 0x80000001);
        command(0x90); data(0xffff, 15); end();
        reg(0x0f, 0x107); command(0x90); data(0x1234, 16); end();
        wr(0x00, 0); inject(7); reg(0x24, 0x1234);

        reset("status snapshot");
        program(1, {wait0, push, 2}); wr(0x00, 1);
        issue(16); check("before arrival", command(0x0e), 0xf0); end();
        check("next status", command(0x0e), 0xf1); end();
    }

    void paging(U m) {
        U base = 0x20 + m * 16;
        wr(base + 5, (5 << 26) | (27 << 5) | (1 << 20) | m);
        wr(base + 8, 1 << 29); reg(base + 8, 0);
    }
    Words page(U x) {
        Words p(32, 2);
        p[0] = 0xe020 | x;
        p[1] = 0xa001; // MOV PINS,X
        return p;
    }
    void pages() {
        for (U rotate : {0, 1}) {
            reset("page order");
            store(32, page(1));
            wr(0x6b, rotate); reg(0x6b, rotate);
            for (U m = 0; m < 4; ++m) paging(m);
            program(13, {wait0, 0xe001}); program(2, {0x2081, 0xe001});
            wr(0x00, 15);
            d.uio_in = 2; tick(10); d.uio_in = 3;
            for (U pads : Words{2, rotate ? 6u : 3u, rotate ? 14u : 7u, 15}) {
                tick(100); check("grant order", d.uio_out, pads);
            }
            reg(0x1d, 0);
        }
        for (U offset : {0, 1, 2}) {
            reset("page vs IMEM");
            store(32, page(1)); paging(0);
            program(1, {wait0, 0xe001}); wr(0x0f, 0x21f); wr(0x00, 1);
            // First page word accepted two clocks after the request.
            issue(191 - offset); command(0x90); data(0xabcd, 16); end();
            reg(0x0f, 0x200); inject(31, 1); reg(0x34, 0xabcd);
            reg(0x29, 1); reg(0x1d, 0);
        }
        for (U address : {0x1d, 0x66, 0x00}) {
            reset("page request collision");
            store(32, page(1)); store(64, page(2));
            wr(0x66, 1); store(32, page(3)); wr(0x66, 0);
            paging(0); program(1, {wait0, 0xe001}); wr(0x00, 1);
            issue(address == 0 ? 280 : 321);
            wr(address, address == 0x1d ? 2 : address == 0x66 ? 8 : 17);
            tick(120); reg(0x1d, 0);
            reg(0x29, address == 0x1d ? 2 : address == 0x66 ? 3 : 1);
        }
        reset("bank lock");
        store(32, page(1)); paging(0); program(1, {wait0, 0xe001}); wr(0x00, 1);
        issue(320); wr(0x66, 8); reg(0x66, 0); reg(0x29, 1);
        wr(0x66, 8); reg(0x66, 8); wr(0x66, 16); reg(0x66, 8);

        reset("page jump autopull");
        store(32, page(1)); wr(0x22, 0xe0000); wr(0x26, 0x81234567);
        reg(0x03, 1); reg(0x2c, 0); wr(0x1d, 1); tick(110);
        reg(0x00, 0); reg(0x03, 0); reg(0x2c, 0x81234567); reg(0x2d, 0);
        printf("Disabled page load: TX 1 -> 0, OSR 0 -> 81234567\n");
    }

    void streams() {
        reset("host bank and pointer");
        store(1023, {1, 2}); reg(0x1b, 1);
        wr(0x66, 1); store(1023, {3, 4}); wr(0x1b, 1023);
        wr(0x66, 0); reg(0x1c, 1); wr(0x66, 1); reg(0x1c, 4);
        wr(0x66, 0); wr(0x1e, 0x880203ff); reg(0x1e, 0x080203ff); // bad parity
        wr(0x1e, 0x880103ff); reg(0x1e, 0x08010001);
        inject(pull); reg(0x2c, 0x00020001);
        wr(0x1f, 0x800103ff);
        for (U x : {5, 6}) { inject(0xe020 | x); inject(0xa0c1); inject(push); }
        reg(0x1f, 0x10001); wr(0x1b, 1023); reg(0x1c, 5); reg(0x1c, 6);

        reset("cancel wide pair");
        store(0, {1, 2, 3, 4});
        for (U i : {9, 10, 11, 12}) wr(0x26, i);
        wr(0x1e, 0x88040000); reg(0x1e, 0x88040001);
        wr(0x66, 2); reg(0x66, 0);
        wr(0x1e, 0); inject(pull); reg(0x03, 3);
        wr(0x1e, 0x88040002); reg(0x03, 4);
        for (U v : {10, 11, 12, 0x40003}) { inject(pull); reg(0x2c, v); }

        reset("write at address");
        store(21, {0xaaaa, 0xbbbb}); wr(0x1b, 21);
        wr(0x1f, 0xc4000000); wr(0x28, 0x400);
        wr(0x26, 0x04150013); inject(pull); inject(0xa0c7); inject(push);
        reg(0x1f, 0xc4000015); reg(0x1c, 0x13); reg(0x03, 0);
        wr(0x26, 0x00150000); inject(pull); inject(0xa0c7); inject(push);
        inject(pull); reg(0x2c, 0x130013);
        wr(0x1f, 0xcc000000); reg(0x1f, 0xc8000000);

        for (U arrival : {63, 64, 65, 68, 74}) {
            reset("lookup vs SPI");
            store(7, {0xa123});
            program(1, {0xe027, 0xa0c1, wait0, push, 4});
            wr(0x1f, 0xc0000000); wr(0x00, 1);
            issue(arrival); reg(0x27, arrival == 64 ? 7 : 0);
            reg(0x03, arrival == 64 ? 0 : 1);
            reg(0x02, arrival == 64 ? 0 : 256);
            if (arrival != 64) { inject(pull); reg(0x2c, 0xa123a123); }
        }
        for (U arrival : {317, 318, 319, 320, 321}) {
            reset("cancel RX");
            store(7, {0xdead}); wr(0x1b, 7);
            program(1, {0xe027, 0xa0c1, wait0, push, 4});
            wr(0x1f, 0x80080007); wr(0x00, 1);
            issue(arrival); wr(0x1f, 0);
            reg(0x1c, arrival <= 319 ? 7 : 0xdead);
            reg(0x03, arrival == 321 ? 16 : 0);
        }
        for (U arrival : {61, 62, 63, 64}) {
            reset("overwrite and read");
            store(7, {0xdead}); wr(0x1b, 7);
            program(1, {0xe027, 0xa0c1, wait0, push, 4});
            wr(0x1f, 0x80080007); wr(0x00, 1);
            issue(arrival); reg(0x1c, arrival == 61 ? 7 : 0xdead);
            wr(0x1b, 7); reg(0x1c, 7);
        }
    }

    void longest() {
        reset("maximum watchdog");
        program(3, {wait0, 1, 2, 3, 4});
        program(2, {0x2081, 1, 2, 3, 4});
        wr(0x06, 3);
        for (U base : {0x20, 0x30}) { wr(base + 14, ~0u); wr(base + 8, exact4); }
        wr(0x00, 3);
        tick((1u << 24) - 1 - 7);
        d.uio_in = 2;
        tick();
        reg(0x02, 1 << 28); reg(0x23, 4); reg(0x33, 1);
    }

    void attach(U m) {
        wr(0x25 + m * 16, (3 << 26) | (24 << 5));
        wr(0x28 + m * 16, 0x1000);
    }
    void crc() {
        reset("two banks");
        wr(0x14, 0x80000000); wr(0x16, 0x40000000);
        wr(0x61, 0x80000000); wr(0x62, 0x40000000);
        wr(0x15, 0x80000000); wr(0x17, 0x40000000);
        wr(0x18, 0x404); wr(0x63, 2);
        for (U a : {0x14, 0x15, 0x16, 0x17, 0x61, 0x62}) reg(a, 0);
        attach(0); attach(1); inject(0xe001); inject(0xe005, 1);
        reg(0x18, 0x10404); reg(0x63, 0x50002);
        check("residues and top bits", rd(0x0d) >> 24, 0x13);
        wr(0x63, 1); reg(0x63, 0x50002);
        wr(0x62, 0); inject(0x4061, 1); // IN NULL,1, still from 40000000
        reg(0x64, 0x80000000);
        inject(0x4061, 1); reg(0x64, 0x40000000);
        wr(0x17, 0); check("live residue", rd(0x0d) >> 24, 3);
        inject(0xe000, 1); inject(0xe005, 1); reg(0x64, 0);
        wr(0x18, 0x606); check("inversion", rd(0x0d) >> 24, 0x31);
        program(1, {wait0, 0x4061, 2}); wr(0x00, 1);
        issue(322); wr(0x14, 0x20000000); reg(0x19, 0x80000000);
        inject(0x4061); reg(0x19, 0x20000000);
        inject(0xe000); reg(0x19, 0x20000000);
        inject(0xe000, 1); wr(0x63, 0); reg(0x64, 0);

        reset("ownership");
        attach(0); attach(1);
        wr(0x61, 1); wr(0x62, 9); wr(0x18, 0x404);
        program(1, {wait0, 0xe001, 0x4061, 0xe000, 4});
        program(2, {wait0, 0xe005, nop, 0xe005, 0x4061, 5});
        wr(0x00, 3); issue(321); wr(0x63, 1);
        reg(0x63, 0); reg(0x18, 0x50404); reg(0x19, 4);
        printf("CRC release + claim: after one B shift got 4, fresh B would be 18\n");
        inject(0xe000, 1); inject(0xe005, 1); inject(0x4061, 1);
        reg(0x19, 18);
    }

    void coder() {
        reset("stuff and refill");
        wr(0x25, 2 << 20); wr(0x12, 3); wr(0x28, 0x4000);
        wr(0x1a, 2); reg(0x1a, 2); // stuff after one 1
        wr(0x22, 0x020e0000); // autopull at one
        wr(0x26, 1); inject(pull); inject(0x6001);
        reg(0x07, 1); reg(0x2d, 0x100);
        inject(0x40); reg(0x29, 0); // counting jump held
        wr(0x26, 0xabcdef01); inject(0x6001);
        reg(0x07, 2); reg(0x03, 0); reg(0x2c, 0xabcdef01); reg(0x2d, 0);
        inject(0x40); reg(0x29, ~0u);
        reset("unfinished Manchester bit");
        wr(0x25, 2 << 20); wr(0x12, 3); wr(0x28, 0x4000);
        wr(0x1a, 0x400); wr(0x20, 2048 << 16);
        program(1, {0x6001, 1}); wr(0x00, 0x101);
        check("first half", d.uio_out, 1);
        wr(0x1a, 0); reg(0x1a, 0);
        tick(1500); reg(0x07, 2); // outstanding half still emitted
        reset("pair 15");
        wr(0x1a, 0x3e0); wr(0x05, 1);
        check("no extension to IRQ0", rd(0x0d) & (1 << 27), 0);
        wr(0x13, 0x8000); check("pair on", rd(0x0d) >> 27, 1);

        for (U mode : {0, 1, 2}) {
            reset("Manchester input");
            wr(0x69, 6); reg(0x69, 0); wr(0x69, 3); reg(0x69, 1);
            wr(0x69, mode); wr(0x1a, 0x420);
            wr(0x69, (mode + 1) % 3); reg(0x69, mode);
            wr(0x28, 0x4000); wr(0x22, 0);
            program(1, {0x4001, 0x4001, 0x4001, 0x4001, 4});
            wr(0x00, 1); reg(0x23, 0);
            // 10 Mb/s. Round the absolute half-bit times to whole chip clocks.
            U elapsed = 0, half = 0;
            for (U b : {1,0,1,0,1,0,1,0,1,0,1,0,1,1, 1,0,1,1}) {
                for (U level : {b ^ 1, b}) {
                    d.uio_in = level;
                    U stop = (++half * (mode ? 12 : 10) + 2) / 5;
                    tick(stop - elapsed);
                    elapsed = stop;
                }
            }
            tick(12); reg(0x23, 4); reg(0x2b, 11); reg(0x2d, 0x2004);
            wr(0x1a, 0); wr(0x69, 2); reg(0x69, 2);
        }
    }

    void forced_delay() {
        for (U compat : {0, 4, 64}) {
            reset("forced delay");
            wr(0x6a, compat); wr(0x00, 16);
            inject(0xa542); // NOP [5] while stopped
            reg(0x2d, 0x2000 | (compat ? 0 : 5 << 16));
        }
    }

    void live() {
        for (U lag : {3, 4}) {
            reset("pending carry");
            wr(0x6a, 64); wr(0x00, 16); wr(0x20, 0x38000);
            wr(0x12, 1); // drive the observed pin
            program(1, {0xe001, 0xe000}); wr(0x21, 1 << 12);
            wr(0x00, 0x101);
            tick(lag); command(0xa0); data(0); // lands at t332 or t333
            d.ui_in = 0;
            check("driver", d.uio_oe, 1);
            U before = d.uio_out;
            Words edges;
            for (U t = 328 + lag; t <= 340; ++t) {
                tick();
                if (t == 331 + lag) d.ui_in = 1;
                if (before != d.uio_out) {
                    printf("3.5 -> 65536 lands t%u: tick %u\n", 329 + lag, t);
                    edges.push_back(t);
                    before = d.uio_out;
                }
            }
            check("ticks", edges.size(), lag == 4 ? 3 : 1);
            check("first tick", edges[0], 333);
            if (lag == 4) {
                check("new tick", edges[1], 336);
                check("short period", edges[2], 337);
            }
            reg(0x20, 0);
        }
        reset("change execution mode during IRQ wait");
        wr(0x6a, 64); wr(0x00, 16);
        program(1, {0xc020, 0xe001, 2}); wr(0x00, 1);
        reg(0x2d, 0x04002000); reg(0x23, 1);
        wr(0x6a, 0); reg(0x07, 1); reg(0x04, 1);
        reset("live log limit");
        program(1, {wait0, 0xe001, 2, 3, 0xe002, 5});
        wr(0x28, 0x17090000); wr(0x00, 1); // 329 completed waits at new setting
        wr(0x28, 0x05090000); // bit 5 is clear until 352
        check("still waiting", d.uio_out, 0);
        tick(18); check("not at vector output yet", d.uio_out, 0);
        tick(); check("vector after wait 353", d.uio_out, 2);
        reset("empty snapshot and link");
        program(1, {0xe027, 0xa0c1, wait0, push, 4});
        program(2, {pull, 0xa007, 2}); wr(0x35, 3 << 20); wr(0x38, 2048);
        wr(0x00, 3); issue(80); command(0x27); d.ui_in = 0; tick(80);
        check("link paused", d.uio_out, 0);
        bit(0); end(); check("link resumed", d.uio_out, 7);
        reg(0x02, 0x02000100); reg(0x03, 0);
    }

    void more_streams() {
        // Free a slot, delivering pair 0 on 319. The next low half is
        // fetched on 320. Stop on the same edge as its high-half read.
        reset("cancel between halves");
        store(0, {1, 2, 3, 4});
        for (U i : {9, 10, 11, 12}) wr(0x26, i);
        program(1, {wait0, pull, 2}); wr(0x00, 1);
        wr(0x1e, 0x88040000);
        issue(318); wr(0x1e, 0); reg(0x2c, 9); reg(0x03, 4);
        for (U v : {10, 11, 12, 0x20001}) { inject(pull); reg(0x2c, v); }
        reg(0x03, 0);
        wr(0x1e, 0x88040002); inject(pull); reg(0x2c, 0x40003);

        reset("whole bank wide");
        Words all;
        for (U i = 0; i < 1024; ++i) all.push_back(i);
        store(0, all);
        // X starts at zero. Each successful PULL decrements X once.
        program(1, {pull, 0x40, 0}); wr(0x00, 1); wr(0x1e, 0x88000000);
        tick(3000); reg(0x29, 0xfffffe00); reg(0x2c, 0x03ff03fe);
        reg(0x1e, 0x08000000); reg(0x03, 0);
        wr(0x1e, 0x80000000); reg(0x1e, 0); reg(0x29, 0xfffffe00);
        wr(0x1f, 0x80000000); reg(0x1f, 0);
    }

    void watchdog() {
        for (U clear : {4, 6, 8}) {
            reset("interrupted wait count");
            wr(0x6a, 64);
            wr(0x06, 1);
            wr(0x12, 12); // drive GPIO3:2, leave GPIO0 free for WAIT
            wr(0x25, (2 << 26) | (2 << 5));
            wr(0x20, 4 << 16);
            wr(0x2e, 1);
            wr(0x28, exact4);
            program(1, {0xc120, wait0, 0xe001, 3, 0xe002, 5}); // IRQ WAIT 0 [1]
            program(2, {nop | ((clear - 2) << 8), 0xc040, 2});
            release = clk + 321 + 14;
            wr(0x00, 0x133);
            tick(24);
            U flag = rd(0x02) >> 28;
            printf("IRQ clear t%u, GPIO high t14: WDT=%u pad=%u (fresh count expects 0,1)\n",
                   clear, flag, d.uio_out >> 2);
            check("drivers", d.uio_oe, 12);
            check("WDT", flag, clear == 6);
            check("vector", d.uio_out >> 2, clear == 6 ? 2 : 1);
        }
    }
};

int main() {
    Chip c;
    c.watchdog();
    c.more_streams();
    c.live(); c.forced_delay();
    c.crc(); c.coder();
    if (std::getenv("LONG")) c.longest();
    c.pages(); c.streams();
    c.collisions(); c.cuts();
    c.pads(); c.instructions(); c.divider();
    printf("%u pin checks reproduced\n", c.checks);
}
