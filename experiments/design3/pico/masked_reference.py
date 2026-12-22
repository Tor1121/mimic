# SPDX-License-Identifier: Apache-2.0
"""Capture every masked-write command from the pinned SDK in a native C stub."""
import ctypes
import os
import shlex
import subprocess

from sdk_reference import PIO, sdk, select


SHIM = """#include <assert.h>
#include <stdint.h>
typedef unsigned int uint;
#define PICO_PIO_VERSION 0
#define _u(v) v ## u
#define PARAM_ASSERTIONS_ENABLED(g) 1
#define valid_params_if(g,ok) assert(ok)
#define check_pio_param(p) assert(p)
#define check_sm_param(s) assert((s) < 4)
typedef struct {uint32_t pinctrl, execctrl;} machine_t;
typedef struct {machine_t sm[4]; uint32_t *words; uint count;} block_t;
typedef block_t *PIO;
static void hw_clear_bits(uint32_t *reg, uint32_t bits) { *reg &= ~bits; }
static void pio_sm_exec(PIO pio, uint sm, uint instruction) {
    assert(pio->count < 16);
    uint pos = 2 + 3 * pio->count++;
    pio->words[pos] = pio->sm[sm].pinctrl;
    pio->words[pos+1] = pio->sm[sm].execctrl;
    pio->words[pos+2] = instruction;
}
"""

CALL = """uint run(uint sm, uint dirs, uint32_t values, uint32_t mask,
                  uint32_t pins, uint32_t mode, uint32_t *words) {
    block_t hw = {0};
    hw.words = words;
    hw.sm[sm].pinctrl = pins;
    hw.sm[sm].execctrl = mode;
    if (dirs) pio_sm_set_pindirs_with_mask_internal(&hw, sm, values, mask);
    else pio_sm_set_pins_with_mask_internal(&hw, sm, values, mask);
    words[0] = hw.sm[sm].pinctrl;
    words[1] = hw.sm[sm].execctrl;
    return hw.count;
}
"""


def build(folder):
    regs = sdk("src/rp2040/hardware_regs/include/hardware/regs/pio.h")
    ops = sdk(f"{PIO}/include/hardware/pio_instructions.h")
    src = sdk(f"{PIO}/pio.c")
    definitions = [SHIM, *(line for line in regs.splitlines() if line.startswith("#define PIO_SM0_")),
                   select(ops, "enum pio_instr_bits {",
                          "return _pio_encode_instr_and_args(instr_bits, dest & 7u, value);\n}"),
                   select(ops, "static inline uint pio_encode_set(", "\n}")]
    for target in ("pins", "pindirs"):
        definitions.append(select(src, f"void pio_sm_set_{target}_with_mask_internal(", "\n}"))
    path = folder / "masked.c"
    out = folder / "masked.so"
    path.write_text("\n".join([*definitions, CALL]))
    subprocess.run([*shlex.split(os.environ.get("CC", "cc")), "-std=gnu11", "-O0",
                    "-fPIC", "-shared", path, "-o", out], check=True)
    run = ctypes.CDLL(str(out)).run
    u32 = ctypes.c_uint32
    run.argtypes = [u32] * 6 + [ctypes.POINTER(u32)]
    run.restype = ctypes.c_uint

    def capture(sm, dirs, values, mask, pins, mode):
        if not 0 <= sm < 4 or not 0 <= mask < 65536:
            raise ValueError("out of range")
        data = (u32 * 50)()
        n = run(sm, dirs, values, mask, pins, mode, data)
        return tuple(data[:2]), [tuple(data[i:i+3]) for i in range(2, 2 + 3*n, 3)]

    return capture
