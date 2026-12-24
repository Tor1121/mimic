// SPDX-License-Identifier: Apache-2.0
// Read-only observations on the same compiled E1 RTL, replaying the
// peripheral tape through the decision and the first driven symbol.
#include "Vreplay_top.h"
#include "Vreplay_top___024root.h"
#include <array>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <sys/wait.h>
#include <unistd.h>

using Row = std::array<uint8_t,16>;
constexpr unsigned split = 41835;
constexpr unsigned start = 652 + 1206569;
constexpr unsigned first = 41865, last = 41929, stop = 41950;

void need(bool ok, const char *message, int clock = 0) {
    if (ok) return;
    std::cerr << message << " at " << clock << std::endl;
    std::_Exit(1);
}

void replay(Vreplay_top& chip, std::ifstream& input, unsigned n, int label = -1) {
    Row row;
    need(bool(input.read(reinterpret_cast<char *>(row.data()), row.size())), "Short tape", n);
    chip.clk = 0;
    chip.eval();
    chip.pads_in = row[0] | row[1] << 8;
    need(row[4] == 0 || row[4] == 2 || row[4] == 12, "Unexpected strobe", n);
    chip.bus_we = row[4] == 2;
    chip.bus_re = row[4] == 12;
    const uint32_t value = row[6] | row[7] << 8 | row[8] << 16 | uint32_t(row[9]) << 24;
    if (row[4]) {
        chip.bus_addr = row[5];
        chip.bus_wdata = chip.bus_we ? value : 0;
    }
    chip.eval();
    if (chip.bus_re) need(chip.bus_rdata == value, "Read mismatch", n);
    // Values below settle before the active edge. No state is assigned here.
    if (label >= 0) {
#define STORE(name) chip.rootp->replay_top__DOT__dut__DOT__u_store__DOT__##name
#define SM(name) chip.rootp->replay_top__DOT__dut__DOT__g_sm__BRA__3__KET____DOT__u_sm__DOT__##name
        const auto irq5 = (chip.rootp->replay_top__DOT__dut__DOT__irq >> 5) & 1;
        std::cout << label << " " << n << " " << +SM(pc) << " " << +SM(stall) << " "
                  << +SM(delay) << " " << SM(x) << " " << irq5 << " "
                  << (chip.bus_we ? +chip.bus_addr : -1) << " " << +STORE(eng) << " "
                  << +STORE(rx_have) << " " << +STORE(f_look) << " " << +STORE(ans_have) << " "
                  << +STORE(h_mem_wr) << " " << +STORE(f_ahead) << " " << +STORE(m_addr) << "\n";
#undef SM
#undef STORE
    }
    chip.clk = 1;
    chip.eval();
    need(chip.pads_out == (row[10] | row[11] << 8) && chip.pads_oe == row[12],
         "Changed output or enable", n);
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    VerilatedContext ctx;
    Vreplay_top chip(&ctx);
    chip.clk = chip.rst_n = chip.bus_we = chip.bus_re = 0;
    chip.bus_wdata = chip.bus_addr = chip.pads_in = 0;
    chip.eval();
    for (int i = 0; i < 3; ++i) {
        chip.clk = 1; chip.eval();
        chip.clk = 0; chip.eval();
    }
    chip.rst_n = 1; chip.eval();
    chip.clk = 1; chip.eval();
    std::ifstream file(argv[1], std::ios::binary);
    file.seekg(0, std::ios::end);
    const unsigned rows = start + split + (stop-split)*(last-first+1);
    need(file.tellg() == std::streamoff(rows*sizeof(Row)), "Wrong tape length");
    file.seekg(0, std::ios::beg);
    for (unsigned i = 0; i < start + split; ++i) replay(chip, file, i);
    file.close();
    std::cout << "edge now pc stall delay x irq5 write engine have lookup answer mem_write ahead address"
              << std::endl;
    for (unsigned edge = first; edge <= last; ++edge) {
        chip.prepareClone();
        const auto child = fork();
        chip.atClone();
        need(child >= 0, "Fork");
        if (child == 0) {
            std::ifstream part(argv[1], std::ios::binary);
            part.seekg(std::streamoff((start+split+(edge-first)*(stop-split))*sizeof(Row)));
            for (unsigned n = split; n < stop; ++n) replay(chip, part, n, edge);
            chip.final();
            std::cout.flush();
            std::_Exit(0);
        }
        int status;
        need(waitpid(child, &status, 0) == child && WIFEXITED(status) && WEXITSTATUS(status) == 0,
             "Trial failed", edge);
    }
    chip.final();
    return 0;
}
