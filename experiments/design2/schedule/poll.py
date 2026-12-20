"""Show which host reads cost the store the same one bus slot."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from prove_legacy import cut, port, run

MEMORY = "RM_IHPSG13_1P_1024x16_c2_bm_bist"
IRQ, PC0, PC3, DATA = 4, 0x23, 0x53, 0x1C


def check(work, source):
    (work / "src").symlink_to(source.resolve(), target_is_directory=True)
    run(work, f"""
        read_verilog -lib src/{MEMORY}.v
        read_verilog -DMIMIC_SRAM_MACRO -Isrc src/mimic_store.v
        hierarchy -check -top mimic_store
        proc
        opt_clean
        dffunmap
        check -assert
        rename mimic_store mimic_core
        write_json controller.json
    """)
    mod, flops, _ = cut(work / "controller.json")
    port(mod, "past", "input", list(flops))
    port(mod, "future", "output", [f[0] for f in flops.values()])
    memory = mod["cells"].pop("u_sram")
    assert memory["type"] == MEMORY
    pins = memory["connections"]
    port(mod, "ram_response", "input", pins.pop("A_DOUT"))
    for name, bits in pins.items():
        port(mod, name, "output", bits)
    # A read should reach the exact requested register, without a write.
    (work / "cut.json").write_text(json.dumps({"modules": {"single": mod}}))
    for address in (IRQ, PC0, PC3):
        run(work, f"""
            read_json cut.json
            prep -top single
            sat -set h_addr {address} -set h_re 1 -set h_we 0 -prove c_addr {address} -prove c_re 1 -prove c_we 0 -verify
        """)
    # The core can return a different value at each address. Keep both
    # responses free. Compare every state input, the SRAM interface and
    # every output except the forwarded address and the data read.
    mod["ports"].pop("c_addr")
    mod["ports"].pop("h_rdata")
    first = max(v for w in mod["netnames"].values() for v in w["bits"] if isinstance(v, int)) + 1
    port(mod, "other", "input", list(range(first, first + 7)))
    port(mod, "response", "input", list(range(first + 7, first + 39)))
    right = deepcopy(mod)
    for objects in (right["ports"], right["netnames"]):
        for a, b in [("h_addr", "other"), ("response", "c_rdata")]:
            objects[a], objects[b] = objects[b], objects[a]
    (work / "compare.json").write_text(json.dumps({"modules": {"irq": mod, "poll": right}}))
    for address in (PC0, PC3, DATA):
        for fill in ("zero", "one"):
            # Reading STORE_DATA advances the pointer. It must fail.
            flag = "-falsify" if address == DATA else "-verify"
            run(work, f"""
                read_json compare.json
                miter -equiv -flatten irq poll compare
                hierarchy -check -top compare
                check -assert
                setundef -{fill}
                opt -full
                sat -set in_h_addr {IRQ} -set in_other {address} -set in_h_we 0 -set in_h_re 1 -prove trigger 0 {flag}
            """)
    print(f"IRQ, PC0 and PC3 give the same next values for all {len(flops)} controller bits")
    print("The STORE_DATA control differs with both fills")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    with TemporaryDirectory() as path:
        check(Path(path), Path(sys.argv[1]))
