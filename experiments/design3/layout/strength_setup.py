# SPDX-License-Identifier: Apache-2.0
"""Recreate dev4's slow-corner commands for the original drive-strength search."""
from hashlib import sha256
import json
from pathlib import Path
import re


SLOW="nom_slow_1p08V_125C"
LIBS=(
    ("sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_slow_1p08V_125C.lib",
     "3ee222c580ba33acb2131ac2bf224ff8ee9700751835b73aaec72b670bb31d3c"),
    ("sg13cmos5l_io/lib/sg13cmos5l_io_slow_1p08V_3p0V_125C.lib",
     "77ed504bcf52862811d3eff8382b5f4f5a38a386f161a82722e4f3832d61af0b"),
    ("sg13cmos5l_sram/lib/RM_IHPSG13_1P_1024x16_c2_bm_bist_slow_1p08V_125C.lib",
     "9a732262065fa4b7ef48e1cbe41897cd3c8256356d2cc5255aed5517ea1e4bef"),
)
SDC="34c8f331c366db51a78ed8a0d2a7bbac3b6c1cfe0277a04c6aca9ba4948e7f78"
UNITS="set_cmd_units -time ns -capacitance pF -current mA -voltage V -resistance kOhm -distance um"
SETTINGS=dict(CLOCK_PORT="clk",CLOCK_PERIOD=20.833333,IO_DELAY_CONSTRAINT=20,
              MAX_FANOUT_CONSTRAINT=10,SYNTH_DRIVING_CELL="sg13cmos5l_buf_4/X",
              OUTPUT_CAP_LOAD=6,CLOCK_UNCERTAINTY_CONSTRAINT=0.25,
              CLOCK_TRANSITION_CONSTRAINT=0.15,TIME_DERATING_CONSTRAINT=5)
ABSENT=("SYNTH_CLK_DRIVING_CELL","MAX_TRANSITION_CONSTRAINT","MAX_CAPACITANCE_CONSTRAINT")


def check(ok,reason):
    if not ok:
        raise ValueError(reason)


def quote(path):
    check(not re.search(r"[{}\\\x00\r\n]",str(path)),"Unexpected character in STA path")
    return "{"+str(path)+"}"


def digest(path):
    h=sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()


def setup(log,slow,nl,spef):
    """Only read the original input files, never execute text from a log."""
    cfg=json.loads((slow.parent/"config.json").read_bytes())
    entry=json.loads((slow.parent/"state_in.json").read_bytes())
    check(cfg["meta"]["librelane_version"]=="3.1.0.dev4" and slow.name==SLOW and
          cfg["PDK"]=="ihp-sg13cmos5l","Unexpected timing step")
    check(all(cfg[k]==v for k,v in SETTINGS.items()) and all(cfg[k] is None for k in
          (*ABSENT,"PNR_SDC_FILE","SIGNOFF_SDC_FILE","EXTRA_LIBS")),"Different timing constraints")
    top=cfg["DESIGN_NAME"]
    check(nl.name==top+".nl.v" and re.fullmatch(r"[a-zA-Z0-9_]+",top),"Different design")
    root=Path(cfg["PDK_ROOT"])/cfg["PDK"]/"libs.ref"
    paths=[root/name for name,_ in LIBS]
    sdc=Path(cfg["FALLBACK_SDC"])
    expected=[f"+ define_corners {SLOW}"]
    expected.extend(f"Reading cell library for the '{SLOW}' corner at '{p}'…" for p in paths)
    expected.extend([f"Reading top-level netlist at '{entry['nl']}'…",
                     f"Linking design '{top}' from netlist…",
                     f"Reading design constraints file at '{sdc}'…",
                     f"Reading top-level design parasitics for the '{SLOW}' corner at '{entry['spef']['nom_*']}'…"])
    keys=("+ define_corners ","+ read_liberty ","+ set_cmd_units ","Reading cell library ",
          "Reading extra timing library ","Reading macro netlist ","Reading top-level ",
          "Reading design constraints file ","Linking design ")
    check([s for s in log.splitlines() if s.startswith(keys)]==expected,
          "Different slow corner, library list or timing inputs")
    for path,(_,sha) in zip(paths,LIBS):
        check(digest(path)==sha,"Different slow library "+path.name)
    check(digest(sdc)==SDC,"Different dev4 base.sdc")
    check(digest(nl)==digest(Path(entry["nl"])) and digest(spef)==digest(Path(entry["spef"]["nom_*"])),
          "Different trial netlist or parasitics")
    # Match corner.tcl and base.sdc including full precision and propagated clocks.
    commands=[UNITS,f"define_corners {SLOW}"]
    commands.extend(f"read_liberty -corner {SLOW} {quote(p)}" for p in paths)
    commands.extend([f"read_verilog {quote(nl)}",f"link_design {quote(top)}"])
    commands.extend(f"unset -nocomplain ::env({k})" for k in ABSENT)
    commands.extend(f"set ::env({k}) {quote(cfg[k])}" for k in SETTINGS)
    commands.extend(["set ::env(OPENLANE_SDC_IDEAL_CLOCKS) 0",
                     f"read_sdc {quote(sdc)}",f"read_spef -corner {SLOW} {quote(spef)}"])
    return "\n".join(commands)+"\n"
