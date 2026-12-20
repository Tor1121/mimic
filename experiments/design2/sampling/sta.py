"""Inspect the first sampling registers of the routed receiver."""
from pathlib import Path
import re
import sys

CORNERS = {
    "fast": ("fast_1p32V_m40C", "fast_1p32V_3p6V_m40C", "fast_1p32V_m55C"),
    "typ": ("typ_1p20V_25C", "typ_1p2V_3p3V_25C", "typ_1p20V_25C"),
    "slow": ("slow_1p08V_125C", "slow_1p08V_3p0V_125C", "slow_1p08V_125C"),
}


def samplers(nl):
    sync, mid = {}, []
    for line in nl.read_text().split(";"):
        if "sync0[" not in line and "u_mrx.n0" not in line:
            continue
        instance = re.match(r"\s*sg13cmos5l_dfrbpq_\d+\s+(\w+)\s*\(", line)
        if instance is None:
            continue
        q = re.search(r"\.Q\(\\u_core\.sync0\[(\d+)\]\s*\)", line)
        if q:
            sync[int(q[1])] = instance[1]
        if re.search(r"\.Q\(\\u_core\.u_mrx\.n0\s*\)", line):
            mid.append(instance[1])
    if len(mid) != 1 or set(sync) != set(range(16)):
        raise ValueError("Could not find the first seventeen sample registers")
    return sync, mid[0]


def prepare(final, tech, name, trial=False):
    netlist, = (final / "nl").glob("*.nl.v")
    top = netlist.name.removesuffix(".nl.v")
    sdc = final / "sdc" / (top + ".sdc")
    spef, = (final / "spef/nom").glob(top + ".nom.spef*")
    logic, io, memory = CORNERS[name]
    corner = "nom_" + logic
    libraries = [
        tech / f"sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_{logic}.lib",
        tech / f"sg13cmos5l_io/lib/sg13cmos5l_io_{io}.lib",
        tech / f"sg13cmos5l_sram/lib/RM_IHPSG13_1P_1024x16_c2_bm_bist_{memory}.lib",
    ]
    for path in [netlist, sdc, spef, *libraries]:
        if not path.is_file():
            raise FileNotFoundError(path)
        if re.search(r"[{}\n]", str(path)):
            raise ValueError(path)
    if not re.fullmatch(r"\w+", top):
        raise ValueError(top)
    sync, mid = samplers(netlist)
    commands = [
        "set_cmd_units -time ns -capacitance pF -current mA -voltage V -resistance kOhm -distance um",
        f"define_corners {corner}",
        *(f"read_liberty -corner {corner} {{{path}}}" for path in libraries),
        f"read_verilog {{{netlist}}}",
        f"link_design {top}",
        f"read_sdc {{{sdc}}}",
        f"read_spef {{{spef}}}",
        "report_worst_slack -min -digits 9",
        "report_worst_slack -max -digits 9",
    ]
    for pin in ([6] if trial else range(16)):
        port = ("uio_in" if pin < 8 else "ui_in") + f"[{pin % 8}]"
        for edge, instance in [("rise", sync[pin]), ("fall", mid)]:
            for direction in ("max", "min"):
                ident = f"{pin}-{edge}-{direction}"
                select = (f"report_checks -from [get_ports {{{port}}}] "
                          f"-to [get_pins {{{instance}/D}}] -path_delay {direction}")
                commands.append(select + f" -format full_clock_expanded -digits 9 > {ident}.txt")
                commands.append(select + f" -format json > {ident}.json")
    return "\n".join(commands) + "\n"


if __name__ == "__main__":
    out = prepare(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3])
    Path("observe.tcl").write_text(out)
