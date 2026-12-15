"""Try stronger cells on long paths with the original extracted wire loads.

This is a selection heuristic. Moving cells and routing them again changes
the loads. Check the new extracted design at all corners before using it.
"""

import json
import re
import subprocess

from electrical import report


def candidates(paths):
    """Large combinational arcs on the first 80 setup paths. Preserve path order."""
    seen = set()
    for path in paths.split("Startpoint:")[1:81]:
        for line in path.split("data arrival time")[0].splitlines():
            fields = line.split()
            if len(fields) != 8:
                continue
            pin = re.fullmatch(r"(_\d+_|(?:place|wire|max_cap|max_slew)\d+)/[XY]", fields[-2])
            cell = re.fullmatch(r"\((sg13cmos5l_([a-z0-9]+))_(1|2|4|8)\)", fields[-1])
            if not pin or not cell or pin[1] in seen:
                continue
            # Restrict replacements to simple gates, multiplexers and buffers.
            if not re.fullmatch(r"(?:buf|inv|mux[24]|[ao]\d+[oa]i?|n?(?:and|or)[2-4]b?|xn?or2)", cell[2]):
                continue
            # Capacitance in pF and delay in ns in the post-route path report.
            if float(fields[1]) < .014 or float(fields[3]) < .22:
                continue
            seen.add(pin[1])
            yield pin[1], f"{cell[1]}_{cell[3]}", f"{cell[1]}_{2*int(cell[3])}"


def choose(build):
    """Use OpenSTA to reject size changes which do not improve worst setup."""
    run = build / "runs/wokwi"
    stage, = run.glob("*-openroad-stapostpnr")
    slow, = stage.glob("nom_slow_*")
    nl, = (run / "final/nl").glob("*.nl.v")
    spef, = (run / "final/spef/nom").glob("*.spef*")
    log = report(slow / "sta.log")
    setup = [line[2:] for line in log.splitlines()
             if line.startswith(("+ set_cmd_units ", "+ define_corners ", "+ read_liberty "))]
    if len(setup) != 5:
        raise ValueError("Expected units, a corner and three libraries")
    commands = "\n".join(setup) + f"""
read_verilog {{{nl}}}
link_design {{{nl.name.split('.')[0]}}}
read_sdc {{{slow/'resolved.sdc'}}}
read_spef {{{spef}}}
""" + """
proc slack {} { return [sta::format_time [sta::worst_slack_cmd max] 6] }
set best [slack]
puts "Reference $best"
set count 0
proc consider {inst old new} {
    global best count
    if {$count >= 16 || ![llength [get_lib_cells -quiet */$new]]} {return}
    replace_cell $inst $new
    set now [slack]
    if {$now - $best >= 0.012} {
        puts "Strengthen $inst $old $new"
        set best $now
        incr count
    } else {
        replace_cell $inst $old
    }
}
"""
    options = list(candidates(report(slow / "max.rpt")))
    for inst, old, new in options:
        commands += f"consider {inst} {old} {new}\n"
    commands += 'puts "Estimate [slack]"\nexit\n'
    process = subprocess.run(["sta", "-no_splash", "-exit", "/dev/stdin"],
                             input=commands, text=True, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT)
    output = process.stdout
    if process.returncode or "Error:" in output or "Estimate " not in output:
        raise RuntimeError(output[-3000:])
    reference = float(re.search(r"^Reference ([-.\d]+)$", output, re.M)[1])
    measured = json.loads((stage / "state_out.json").read_text())["metrics"]
    if abs(reference - measured[f"timing__setup__ws__corner:{slow.name}"]) > .0002:
        raise ValueError("Could not reproduce the reference setup slack")
    selected = re.findall(r"^Strengthen (\S+) (\S+) (\S+)$", output, re.M)
    if not selected or any(edit not in options for edit in selected):
        raise ValueError("No valid drive changes found")
    return {inst: (old, new) for inst, old, new in selected}
