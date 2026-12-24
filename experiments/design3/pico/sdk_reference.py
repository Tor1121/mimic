# SPDX-License-Identifier: Apache-2.0
"""Host-only oracle. Compile selected unmodified SDK helpers in a register stub."""
import ctypes as C
import os
from pathlib import Path
import re
import shlex
import subprocess

REV = "079c6f39023649b154152db30f1d781e884879bc"
PIO = "src/rp2_common/hardware_pio"

# This fixture is local. No code block from a user's .pio file is ever compiled.
SOURCE = """.pio_version rp2040
.program tx_shell
.side_set 2 opt pindirs
.in 32 left auto 8
.out 2 right auto 3
.set 2
.clock_div 3.125
.fifo tx
.mov_status txfifo < 3
set pins, 3 side 3
.wrap_target
public entry:
out pins, 3
jmp entry
.wrap
.program receiver
.origin 4
.fifo rx
.mov_status rxfifo < 1
.in 32 right auto 16
wait 1 gpio 2
in pins, 16
"""

SHIM = """#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#define PICO_PIO_VERSION 0
#define PICO_PIO_USE_GPIO_BASE 0
#define PIO_INSTRUCTION_COUNT 32
#define _u(n) n##u
#define valid_params_if(group,x) assert(x)
#define invalid_params_if(group,x) assert(!(x))
#define bool_to_bit(b) ((unsigned)(b))
#define REG_FIELD_WIDTH(x) ((x##_MSB) - (x##_LSB) + 1)
#define pio_get_index(pio) 0
#define is_program_gpio_compatible(pio,program) true
enum { PICO_OK=0, PICO_ERROR_GENERIC=-1, PICO_ERROR_VERSION_MISMATCH=-2,
       PICO_ERROR_BAD_ALIGNMENT=-3, PICO_ERROR_INSUFFICIENT_RESOURCES=-4 };
typedef unsigned int uint;
typedef struct { uint32_t instr_mem[32]; } pio_hw_t;
typedef pio_hw_t *PIO;
static uint32_t _used_instruction_space[1];
"""

WRAPPERS = """#include "fixture.h"
uint32_t divider(float x) {
    pio_sm_config cfg = {0};
    sm_config_set_clkdiv(&cfg, x);
    return cfg.clkdiv;
}
int place(int rx, uint32_t used, uint32_t *result) {
    pio_hw_t hw = {0};
    const pio_program_t *p = rx ? &receiver_program : &tx_shell_program;
    _used_instruction_space[0] = used;
    int off = find_offset_for_program(&hw, p);
    if (off < 0) return off;
    if (add_program_at_offset(&hw, p, off) != off) return -1;
    pio_sm_config cfg = rx ? receiver_program_get_default_config(off) :
                             tx_shell_program_get_default_config(off);
    result[0] = cfg.clkdiv;
    result[1] = cfg.execctrl;
    result[2] = cfg.shiftctrl;
    result[3] = cfg.pinctrl;
    for (unsigned i = 0; i < p->length; ++i) result[4 + i] = hw.instr_mem[off + i];
    return off;
}
"""


def sdk(path):
    root = os.environ.get("PICO_SDK_PATH") or Path(os.environ["PIOASM"]).resolve().parents[3]
    return subprocess.check_output(["git", "-C", root, "show", f"{REV}:{path}"], text=True)


def select(source, start, end):
    begin = source.index(start)
    return source[begin:source.index(end, begin) + len(end)] + "\n"


def build(folder):
    # Use the git objects so a tools-only sparse checkout is sufficient.
    h = sdk(f"{PIO}/include/hardware/pio.h")
    ops = sdk(f"{PIO}/include/hardware/pio_instructions.h")
    src = sdk(f"{PIO}/pio.c")
    regs = sdk("src/rp2040/hardware_regs/include/hardware/regs/pio.h")
    platform = sdk("src/rp2040/pico_platform/include/pico/platform.h")
    assert "#define PICO_CLKDIV_ROUND_NEAREST 1" in platform
    assert "#define PICO_PIO_CLKDIV_ROUND_NEAREST PICO_CLKDIV_ROUND_NEAREST" in h
    pieces = [SHIM, *(line for line in regs.splitlines() if line.startswith("#define PIO_SM0_")),
              select(h, "enum pio_fifo_join {", "\n};"),
              select(h, "enum pio_mov_status_type {", "\n};"),
              select(h, "typedef struct {\n    uint32_t clkdiv;", "} pio_sm_config;"),
              select(h, "typedef struct pio_program {", "} pio_program_t;"),
              "#define " + re.search(r"pio_instr_bits_jmp = 0x[0-9a-f]+", ops)[0].replace(" =", ""),
              select(ops, "static inline uint _pio_major_instr_bits(", "\n}")]
    for name in ("sm_config_set_in_pin_count", "sm_config_set_in_shift",
                 "sm_config_set_out_pin_count", "sm_config_set_out_shift",
                 "sm_config_set_set_pin_count", "sm_config_set_sideset",
                 "sm_config_set_mov_status", "sm_config_set_fifo_join", "sm_config_set_wrap",
                 "sm_config_set_clkdiv_int_frac8", "sm_config_set_clkdiv_int_frac",
                 "pio_calculate_clkdiv8_from_float", "sm_config_set_clkdiv"):
        pieces.append(select(h, "static inline void " + name + "(", "\n}"))
    pieces.append(select(h, "static inline pio_sm_config pio_get_default_sm_config(", "\n}"))
    for name in ("find_offset_for_program", "add_program_at_offset_check", "add_program_at_offset"):
        pieces.append(select(src, "static int " + name + "(", "\n}"))
    (folder / "hardware").mkdir()
    (folder / "hardware/pio.h").write_text("/* Definitions precede the generated header. */\n")
    (folder / "fixture.pio").write_text(SOURCE)
    subprocess.run([os.environ["PIOASM"], "-v", "0", "-o", "c-sdk", "fixture.pio",
                    "fixture.h"], cwd=folder, check=True)
    (folder / "check.c").write_text("\n".join(pieces + [WRAPPERS]))
    libs = []
    for nearest in (0, 1):
        lib = folder / f"sdk{nearest}.so"
        subprocess.run([*shlex.split(os.environ.get("CC", "cc")), "-std=gnu11", "-O0",
                        "-fPIC", "-shared", f"-DPICO_PIO_CLKDIV_ROUND_NEAREST={nearest}",
                        "check.c", "-o", lib], cwd=folder, check=True)
        api = C.CDLL(str(lib))
        api.divider.argtypes = [C.c_float]
        api.divider.restype = C.c_uint32
        api.place.argtypes = [C.c_int, C.c_uint32, C.POINTER(C.c_uint32)]
        libs.append(api)
    return tuple(libs)
