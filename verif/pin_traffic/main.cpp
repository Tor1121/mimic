// Pin-only scoreboard. Encodings and expected results from registers.md and isa.md.
#include "Vtt_um_tor1121_mimic.h"
#include <algorithm>
#include <cstdio>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>
using U = uint32_t;
using Words = std::vector<U>;
struct Bench {
    Vtt_um_tor1121_mimic d;
    std::mt19937 rng;
    uint64_t clocks = 0, gate = 0;
    U mode = 0, status = 0, half = 4, seed, trial = 0;
    U phase = 0, fraction = 0, hits[7] = {}, steals = 0, aborted = 0;
    U modes[8] = {}, widths[3] = {}, cuts[137] = {}, phases[8] = {};
    const char *test = "";
    explicit Bench(U s) : rng(s), seed(s) {}
    void check(const char *name, U got, U want) {
        if (got != want) {
            fprintf(stderr, "seed=%u trial=%u %s clk=%llu %s got=%08x want=%08x\n", seed, trial,
                    test, (unsigned long long)clocks, name, got, want);
            throw std::runtime_error(name);
        }
    }
    void tick(int n) {
        while (n--) {
            if (++clocks == gate)
                d.uio_in = 1;
            d.clk = 0;
            d.eval();
            d.clk = 1;
            d.eval();
        }
    }
    void reset() {
        mode = gate = phase = fraction = 0;
        d.ena = 1;
        d.ui_in = 1;
        d.uio_in = 0;
        d.rst_n = 0;
        tick(10);
        d.rst_n = 1;
        tick(10);
    }
    // Quantize edge times to chip samples. Fraction in eighths of a clock.
    void interval() {
        phase += fraction;
        tick(half + phase / 8);
        phase %= 8;
    }
    U symbol(U value, int lanes) {
        d.ui_in = value << 2;
        interval();
        U result = lanes == 4 ? d.uo_out & 15 : (d.uo_out >> 3) & 1;
        d.ui_in |= 2;
        interval();
        return result;
    }
    // Stop after any complete SCK pulse. Writes commit at word end, reads on the first data edge.
    Words frame(U cmd, Words data, int bytes = 4, int budget = 10000, int speed = 4,
                int pause = 0) {
        half = speed;
        bool fifo = (cmd & 127) >= 32 && (cmd & 127) < 96 && ((cmd & 15) == 6 || (cmd & 15) == 7);
        int lanes = fifo && (mode & (cmd & 128 ? 4 : 8)) ? 4 : 1;
        status = 0;
        for (int i = 7; i >= 0 && budget > 0; i--, budget--)
            status = status * 2 + symbol((cmd >> i) & 1, 1);
        d.ui_in = 0;
        tick(pause);
        Words result;
        for (U word : data) {
            U out = 0;
            for (int b = 0; b < bytes; b++) {
                U byte = 0;
                for (int i = 8 - lanes; i >= 0 && budget > 0; i -= lanes, budget--)
                    byte |= symbol((word >> (8 * b + i)) & ((1 << lanes) - 1), lanes) << i;
                out |= byte << (8 * b);
            }
            result.push_back(out);
        }
        d.ui_in = 0;
        interval();
        d.ui_in = 1;
        tick((mode & 16) ? 2 : 3);
        return result;
    }
    void write(U a, U v) {
        frame(a | 128, {v}, 4, 40, (mode & 16) ? 2 : 3);
        if (a == 12)
            mode = v;
    }
    U read(U a) { return frame(a, {0})[0]; }
    void program(U mask, Words p) {
        write(15, mask << 8);
        frame(144, p, 2, 10000, (mode & 16) ? 2 : 3);
    }
    void levels(U expected) {
        check("levels", read(3), expected);
        U stat = 0, flags = 0;
        for (int i = 0; i < 4; i++) {
            U tx = (expected >> (8 * i)) & 15, rx = (expected >> (8 * i + 4)) & 15;
            stat |= ((tx == 0) << 24 | (tx == 4) << 16 | (rx == 0) << 8 | (rx == 4)) << i;
            flags |= ((tx < 4) * 16 + (rx != 0)) << i;
        }
        check("status", status, flags);
        check("FSTAT", read(1), stat);
        check("INTR FIFO", read(10) & 255, flags);
    }
    static U crc(U poly, U data, int count) {
        U r = 0;
        for (int i = 0; i < count; i++)
            r = (r << 1) ^ (((r >> 31) ^ ((data >> i) & 1)) ? poly : 0);
        return r;
    }
    static constexpr U wait = 0x2080, push = 0x8020, pull = 0x80a0, copy = 0xa0c7;
    void empty() {
        test = "arrival";
        reset();
        program(1, {0xe021, 0xa0c1, wait, push, 4});
        write(0, 1);
        gate = clocks + 100;
        check("copy", frame(39, {0}, 4, 40, 4, 80)[0], 0);
        levels(16);
        check("retained", read(39), 1);
        levels(0);
        check("underflow", read(2), 256);
    }
    void link() {
        test = "link";
        reset();
        program(1, {0xe021, 0xa0c1, push, 0xe022, 0xa0c1, push, 6});
        program(2, {wait, pull, copy, push, 1});
        for (U i = 3; i <= 6; i++)
            write(54, i);
        write(56, 2048);
        write(0, 3);
        gate = clocks + 100;
        check("host", frame(39, {0}, 4, 40, 4, 80)[0], 1);
        for (U i = 3; i <= 6; i++)
            check("prefix", read(55), i);
        check("linked", read(55), 2);
        levels(0);
    }
    void store(int offset) {
        test = "store";
        reset();
        write(27, 0);
        write(28, 123);
        write(27, 0);
        program(1, {0xe021, 0xa0c1, wait, push, 0xe022, 0xa0c1, push, 7});
        write(31, 0x800a0008);
        write(0, 1);
        gate = clocks + offset;
        check("snapshot", read(28), 123);
        tick(30);
        check("stream", read(31), 0x000a000a);
        write(27, 8);
        check("first", read(28), 1);
        check("second", read(28), 2);
        levels(0);
    }
    // Every legal cut in a four-word burst, including CS before SCK.
    void burst(U cut) {
        test = "store burst";
        reset();
        phase = cut % 8;
        fraction = (cut / 8) % 8;
        write(12, (cut & 1) * 16);
        Words data = {0xff01, 0x22cc, 0x3737, 0x8001};
        write(27, 1022);
        frame(156, data, 4, cut, (mode & 16) ? 2 : 3);
        U bits = cut > 8 ? cut - 8 : 0;
        check("write pointer", read(27), (1022 + bits / 32) % 1024);
        write(27, 1022);
        frame(156, data);
        write(27, 1022);
        Words rx = frame(28, Words(4), 4, cut);
        check("read pointer", read(27), (1022 + (bits + 31) / 32) % 1024);
        for (U i = 0; i < 4; i++) {
            U seen = 0;
            for (U k = 0; k < 32 && i * 32 + k < bits; k++)
                seen |= 1u << (k ^ 7);
            check("store prefix", rx[i], data[i] & seen);
        }
    }
    // Sweep cuts independently of random coverage. Change HOSTW with
    // queued data to distinguish high/low selection from TX replication.
    void fifo_cut(U config, U width, U cut, bool reading) {
        test = reading ? "RX grid" : "TX grid";
        reset();
        phase = cut % 8;
        fraction = (cut / 8) % 8;
        write(12, config);
        U bytes = width ? width : 4, top = (cut + config / 4) % 2;
        U mask = bytes == 4 ? ~0u : (1u << (bytes * 8)) - 1;
        U ext = (width << 8) | (top << 10);
        U lanes = (config & (reading ? 8 : 4)) ? 4 : 1;
        U bits = cut > 8 ? (cut - 8) * lanes : 0;
        Words data = {0xa103e0bc, 0xfa010902, 0x8d4315ff, 0x651222ee};
        program(1, {pull, copy, push, 0});
        if (reading) {
            frame(166, data);
            write(0, 1);
            tick(30);
            write(40, ext);
            Words rx = frame(39, Words(4), bytes, cut);
            U done = (bits + 8 * bytes - 1) / (8 * bytes);
            levels((4 - done) * 16);
            write(40, 0);
            Words tail = frame(39, Words(4 - done));
            for (U i = 0; i < 4; i++) {
                if (i >= done)
                    check("untouched", tail[i - done], data[i]);
                else {
                    U seen = 0;
                    for (U k = 0; k < 8 * bytes && i * 8 * bytes + k < bits; k++)
                        seen |= 1u << (k ^ 7);
                    check("selected bits", rx[i], seen & (data[i] >> (top ? (4 - bytes) * 8 : 0)));
                }
            }
        } else {
            write(40, ext);
            frame(166, data, bytes, cut, (mode & 16) ? 2 : 3);
            U n = bits / (8 * bytes);
            levels(n);
            write(40, 0);
            write(0, 1);
            tick(30);
            Words rx = frame(39, Words(n));
            for (U i = 0; i < n; i++)
                check("replication", rx[i], (data[i] & mask) * (~0u / mask));
        }
        levels(0);
    }
    void random_case();
};
int main(int argc, char **argv) {
    bool grid = argc == 2 && std::string(argv[1]) == "grid";
    Bench b(!grid && argc > 1 ? std::stoul(argv[1]) : 1);
    uint64_t target = argc > 2 ? std::stoull(argv[2]) : 0;
    int failures = 0;
    auto run = [&](auto f) {
        try {
            f();
        } catch (const std::runtime_error &) {
            failures++;
        }
    };
    if (grid) {
        for (U mode = 0; mode < 32; mode += 4)
            for (U width = 0; width < 3; width++)
                for (bool reading : {true, false}) {
                    U lanes = (mode & (reading ? 8 : 4)) ? 4 : 1;
                    U end = 8 + 32 * (width ? width : 4) / lanes;
                    for (U cut = 0; cut <= end; cut++) {
                        run([&] { b.fifo_cut(mode, width, cut, reading); });
                        b.trial++;
                    }
                }
        printf("grid trials=%u clocks=%llu failures=%d\n", b.trial, (unsigned long long)b.clocks,
               failures);
        return failures != 0;
    }
    run([&] { b.empty(); });
    run([&] { b.link(); });
    for (b.trial = 48; b.trial <= 80; b.trial++)
        run([&] { b.store(b.trial); });
    for (b.trial = 0; b.trial <= 136; b.trial++)
        run([&] { b.burst(b.trial); });
    b.trial = 0;
    while (b.clocks < target && failures < 10) {
        run([&] { b.random_case(); });
        b.trial++;
    }
    printf("seed=%u trials=%u clocks=%llu failures=%d\n", b.seed, b.trial,
           (unsigned long long)b.clocks, failures);
    auto counts = [](const char *label, const auto &a) {
        printf("%s", label);
        for (auto n : a)
            printf(" %u", n);
        puts("");
    };
    counts("scenarios", b.hits);
    counts("modes", b.modes);
    counts("widths", b.widths);
    counts("phases", b.phases);
    counts("cuts", b.cuts);
    printf("host wins vs stream=%u link aborts=%u\n", b.steals, b.aborted);
    return failures != 0;
}
void Bench::random_case() {
    reset();
    phase = rng() % 8;
    phases[phase]++;
    fraction = rng() % 8;
    write(12, (rng() % 8) << 2);
    U width = rng() % 3, top = rng() % 2, bytes = width ? width : 4;
    U mask = bytes == 4 ? ~0u : (1u << (8 * bytes)) - 1;
    U ext = width << 8 | top << 10;
    auto expand = [&](U v) { return (v & mask) * (~0u / mask); };
    auto sample = [&](U v) { return (v >> (top ? (4 - bytes) * 8 : 0)) & mask; };
    U delay = (rng() % 16) << 8, inv = (rng() % 2) * 8;
    U flip = inv ? ~0u : 0;
    U speed = (mode & 16 ? 2 : 3) + rng() % 4;
    auto mem = [&](U addr, Words data) {
        write(27, addr);
        frame(156, data, 4, 10000, speed);
    };
    modes[mode >> 2]++;
    widths[width]++;
    hits[trial % 7]++;
    switch (trial % 7) {
    case 0: {
        test = "partial";
        U sm = rng() % 4, base = 32 + 16 * sm;
        write(base + 8, ext);
        program(1 << sm, {wait, pull | delay, copy | inv, push, 1});
        Words tx(4);
        for (auto &x : tx)
            x = rng();
        U ticks = 8 * bytes / (mode & 4 ? 4 : 1), cut = rng() % (9 + 4 * ticks);
        frame(base + 134, tx, bytes, cut, speed);
        cuts[cut]++;
        U count = cut < 8 ? 0 : (cut - 8) / ticks;
        levels(count << (8 * sm));
        if (count == 4) {
            frame(base + 134, {0}, bytes, 40, speed);
            check("overflow", read(2), 65536 << sm);
            write(2, 65536 << sm);
            check("clear overflow", read(2), 0);
        }
        write(0, 1 << sm);
        gate = clocks + 75 + rng() % 20;
        check("empty", frame(base + 7, {0}, bytes, 40, 4, 50)[0], 0);
        tick(150);
        levels(count << (8 * sm + 4));
        check("underflow", read(2) & 0xf00, 256 << sm);
        write(2, 256 << sm);
        check("clear", read(2) & 0xf00, 0);
        ticks = 8 * bytes / (mode & 8 ? 4 : 1);
        cut = rng() % (9 + count * ticks);
        Words rx = frame(base + 7, Words(count), bytes, cut, 4 + rng() % 4);
        U done = cut <= 8 ? 0 : (cut - 8 + ticks - 1) / ticks;
        cuts[cut]++;
        levels((count - done) << (8 * sm + 4));
        Words tail = frame(base + 7, Words(count - done), bytes);
        for (U i = 0; i < count; i++) {
            U expected = sample(expand(tx[i]) ^ flip);
            if (i < done) {
                // Little endian bytes, most significant symbol first.
                U bits = std::min(ticks, cut - 8 - i * ticks) * (mode & 8 ? 4 : 1);
                U seen = 0;
                for (U k = 0; k < bits; k++)
                    seen |= 1u << (k ^ 7);
                check("prefix", rx[i], expected & seen);
            } else
                check("tail", tail[i - done], expected);
        }
        levels(0);
        break;
    }
    case 1: {
        test = "pipeline";
        U wide = rng() % 2, n = 5 + rng() % 12, size = n << wide;
        Words data(size);
        for (auto &x : data)
            x = rng() & 65535;
        mem(1020, data);
        Words page = {pull, copy | inv, push | delay, 0};
        page.resize(32);
        mem(64, page);
        program(1, {wait, pull, copy, push, 1});
        write(56, 2048 | ext);
        write(30, 0x800003fc | wide << 27 | ((1020 + size) & 1023) << 16);
        write(31, 0x90000080 | (128 + n) << 16);
        write(29, 258);
        check("loading", read(29), 2);
        check("loaded", read(29), 0);
        write(0, 3);
        gate = clocks + 100;
        check("before", read(31), 0x90000080 | (128 + n) << 16);
        tick(500);
        check("sent", read(30), wide << 27 | ((1020 + size) & 1023) * 65537);
        check("received", read(31), 0x10000000 | (128 + n) * 65537);
        levels(0);
        write(27, 128);
        auto out = frame(28, Words(n));
        for (U i = 0; i < n; i++)
            check("stored", out[i], data[(i << wide) + wide * top] ^ (flip & 65535));
        check("pointer", read(27), 128 + n);
        break;
    }
    case 2: {
        test = "lookup";
        U x = rng() & 65535, byte = rng() % 2, odd = rng() % 2;
        mem(5, {x});
        write(31, 0xc0000000 | byte << 27);
        program(1, {wait, 0xe020u + (byte ? 10 + odd : 5), 0xa0c1, push, pull, 5});
        write(0, 1);
        gate = clocks + 100;
        check("old PC", read(35), 0);
        check("answer", read(44), byte ? ((x >> (8 * odd)) & 255) : x * 65537);
        write(102, 4);
        check("busy bank", read(102), 0);
        write(31, 0);
        write(102, 4);
        check("idle bank", read(102), 4);
        levels(0);
        break;
    }
    case 3: {
        test = "dual CRC";
        U p = rng() | 1, n = 1 + rng() % 24;
        write(20, p);
        write(99, 8);
        Words prog = {wait, 0xe001, pull};
        for (U i = 0; i < n; i++)
            prog.push_back(0x6061 | (rng() % 4) << 8);
        prog.push_back(prog.size());
        program(12, prog);
        U data[2] = {U(rng()), U(rng())};
        for (U i = 0; i < 2; i++) {
            U base = 64 + i * 16;
            write(base + 5, (3 << 26) | (24 << 5));
            write(base + 8, 4096);
            write(base + 6, data[i]);
        }
        write(0, 12);
        gate = clocks + 100;
        check("before CRC", read(25), 0);
        check("CRC", read(25), crc(p, data[0], n));
        check("aux", read(100), crc(p, data[1], n));
        write(99, 0);
        check("route busy", read(99), 65544);
        check("owner", read(24), 65536);
        levels(0);
        break;
    }
    case 4: {
        // Release three pushes near the copy. The stream can take any
        // unclaimed word. Every word must be delivered exactly once.
        test = "stream vs host";
        program(1, {wait, 0xe021, 0xa0c1, push, 0xe022, 0xa0c1, push, 0xe023, 0xa0c1, push, 10});
        write(31, 0x800b0008);
        write(0, 1);
        fraction = 0;
        gate = clocks + 52 + rng() % 16;
        U word = frame(39, {0}, 4, 40, 4, 40)[0];
        if (word > 3)
            check("invalid claim", word, 0);
        steals += word != 0;
        check("stream progress", read(31), word ? 0x800b000a : 0xb000b);
        check("RXUNDER", read(2), word ? 0 : 256);
        write(27, 8);
        for (U i = 1; i <= 3; i++)
            if (word != i)
                check("unclaimed", read(28), i);
        levels(0);
        break;
    }
    case 5: {
        // Free two destination slots during the hold. A command without
        // a data edge releases the hold without taking the copied word.
        test = "link vs CS";
        U first = 1 + rng() % 15;
        program(1, {0xe020 + first, 0xa0c1, push, 0xe030 + first, 0xa0c1, push, 6});
        program(2, {wait, pull, copy, push, pull, copy, push, 7});
        for (U i = 0; i < 4; i++)
            write(54, 100 + i);
        write(56, 2048);
        write(0, 3);
        bool take = rng() % 2;
        aborted += !take;
        gate = clocks + 100;
        U word = frame(39, {0}, 4, take ? 40 : 8, 4, 80)[0];
        if (take)
            check("claim", word, first);
        tick(12); // Let released link transfers settle before sampling status.
        levels(take ? 0x2300 : 0x2400);
        write(0, 0);
        for (U i = 0; i < 2; i++)
            check("prefix", read(55), 100 + i);
        program(2, {pull, copy, push, 0});
        write(52, 0);
        write(0, 2);
        tick(40);
        for (U i = 2; i < 4; i++)
            check("suffix", read(55), 100 + i);
        if (!take)
            check("released", read(55), first);
        check("last", read(55), first + 16);
        levels(0);
        break;
    }
    default: {
        test = "watchdog";
        U limit = 90 + rng() % 120;
        program(1, {wait, 1, 0xc000, 3});
        write(46, limit);
        write(40, 0x40050000);
        write(38, rng());
        write(0, 0x111);
        check("old IRQ", read(4), 0);
        check("timeout", read(2), 1u << 28);
        check("vector", read(4), 1);
        write(4, 1);
        write(5, 2);
        check("force", read(4), 2);
        write(0, 16);
        levels(1);
        write(34, 0x800c0000);
        write(34, 0xc0000);
        levels(0);
        break;
    }
    }
}
