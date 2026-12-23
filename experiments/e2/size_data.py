# SPDX-License-Identifier: Apache-2.0
"""Select changes on measured data paths in the local timing environment.

Run from the staged chip directory. No design or parasitic file is written.
The only timing numbers used for qualification come from the next full route.
"""
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys


SLOW = "nom_slow_1p08V_125C"
# No larger drive in the staged library. A long output wire on one of
# these gates cannot be repaired by doubling its drive.
FIXED = {"a221oi_1", "a22oi_1", "nand3_1", "nand4_1", "o21ai_1"}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def drivers(paths):
    """Rank slow internal outputs. An inverter or clock is never a candidate."""
    result = {}
    for block in paths.split("Startpoint: ")[1:]:
        value, = re.findall(r"^\s+([-\d.]+)\s+slack \((?:MET|VIOLATED)\)", block, re.M)
        if float(value) >= 1.60:
            continue
        before, found, _ = block.partition("data arrival time")
        need(found, "Missing arrival time")
        lines = before.splitlines()
        for i, line in enumerate(lines):
            fields = line.split()
            if len(fields) != 8:
                continue
            fan, cap, slew, delay, _, _, pin, cell = fields
            kind = re.fullmatch(r"\(sg13cmos5l_((?:n?(?:and|or)[2-4]b?|[ao][0-9]+[oa]i?|mux[24]|xn?or2)_[12])\)", cell)
            if not kind or not re.fullmatch(r"_[0-9]+_/[XY]", pin):
                continue
            net, label = lines[i + 1].split()
            need(label == "(net)", "Missing output wire")
            if not re.fullmatch(r"_[0-9]+_", net):
                continue
            cap, slew, delay = map(float, (cap, slew, delay))
            if cap < .047 or slew < .70 or delay < .47:
                continue
            fixed = kind[1] in FIXED or kind[1].endswith("_2")
            if not (slew > 1.45 or (fixed and cap >= .068 and delay >= .80)):
                continue
            need(1 <= int(fan) <= 8, "Out-of-range source fanout")
            row = dict(pin=pin, master=cell[1:-1], fanout=int(fan), pf=cap, slew_ns=slew, arc_ns=delay)
            if net in result:
                need(all(row[k] == result[net][k] for k in ("pin", "master", "fanout")), "Changed driver")
                if result[net]["arc_ns"] >= delay:
                    continue
            result[net] = row
    return dict(sorted(result.items(), key=lambda item: (-item[1]["arc_ns"], item[0])))


# Start a new search after each accepted change. Do not rely on a cached
# global slack after incremental edits. Skip gates already being isolated.
SEARCH = r"""
proc consider_data {tried} {
    set accepted 0
    set attempts 0
    while {$accepted < 144 && $attempts < 576} {
        set worst [get_property [worst_path] slack]
        set options {}
        foreach path [find_timing_paths -path_delay max -group_path_count 256 -sort_by_slack] {
            if {[get_property $path slack] >= 1.6} { break }
            set options [slow_outputs $path $tried]
            if {[llength $options]} { break }
        }
        if {![llength $options]} { break }
        foreach gate $options {
            if {$attempts >= 576} { break }
            incr attempts
            lassign $gate slew pin name old new
            lappend tried $name
            set before [get_property [get_pins $pin] slack_max]
            replace_cell $name $new
            set now [get_property [worst_path] slack]
            set after [get_property [get_pins $pin] slack_max]
            if {$now >= $worst - 0.0002 &&
                    ($now - $worst >= 0.010 || $after - $before >= 0.030)} {
                incr accepted
                puts "Follow $name $old $new"
                break
            }
            replace_cell $name $old
        }
    }
    puts "Search $attempts $accepted"
}
"""


def size(run):
    sys.path.insert(0, str(run.parents[1] / "verif/layout"))
    from strength import follow_changes, timing_inputs
    sta, = run.glob("*-openroad-stapostpnr")
    state = json.loads((sta / "state_out.json").read_bytes())
    nl, spef = Path(state["nl"]), Path(state["spef"]["nom_*"])
    slow = sta / SLOW
    setup, sdc = timing_inputs(sta, slow, (slow / "sta.log").read_text())
    hits = drivers((slow / "max.rpt").read_text())
    reserved = [record["pin"].split("/")[0] for record in hits.values()]
    follow = run.parents[1] / "verif/layout/follow.tcl"
    commands = "\n".join(setup) + f"""
read_verilog {{{nl}}}
link_design {{{nl.name.split('.')[0]}}}
read_sdc {{{sdc}}}
read_spef {{{spef}}}
puts "Reference [sta::format_time [sta::worst_slack_cmd max] 6]"
""" + follow.read_text() + SEARCH + f"""
puts "Path [get_property [worst_path] slack]"
consider_data {{{' '.join(reserved)}}}
exit
"""
    proc = subprocess.run(["sta", "-no_splash", "-exit", "/dev/stdin"], input=commands, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    output = proc.stdout
    need(not proc.returncode and "Error:" not in output, output[-2000:])
    actual = state["metrics"]["timing__setup__ws__corner:" + SLOW]
    for label in ("Reference", "Path"):
        value, = re.findall("^" + label + r" ([-.\d]+)$", output, re.M)
        need(math.isfinite(actual) and abs(float(value) - actual) <= .0002, "Different pre-edit " + label)
    changes = follow_changes(output, nl.read_text(), reserved)
    (attempts, accepted), = re.findall(r"^Search (\d+) (\d+)$", output, re.M)
    need(len(changes) == int(accepted) <= min(144, int(attempts)) and int(attempts) <= 576, "Size count")
    return dict(reference_ns=actual, attempts=int(attempts), stronger=changes, sources=hits,
                inputs=dict(sta=sha(sta / "state_out.json"), nl=sha(nl), spef=sha(spef), sdc=sha(sdc),
                            paths=sha(slow / "max.rpt"), follow=sha(follow)))


if __name__ == "__main__":
    print(json.dumps(size(Path.cwd() / "runs/wokwi"), indent=2))
