"""Does the one-clock reset error at the core port reach the package pins?"""
import argparse
from collections import Counter
import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile

import inventory

COMB = set("""$and $or $xor $not $neg $reduce_bool $reduce_or $logic_and $logic_not
$logic_or $mux $pmux $add $sub $eq $ne $gt $ge $le $lt $shiftx $shl $shift $mul
$shr $scopeinfo""".split())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def chip(src, mutate, latch):
    """Keep the top, SPI interface and four machines. Use the real macro ports."""
    top = Path(mutate.SHELL[-1]).stem
    cfg = json.loads((src / 'config.json').read_bytes())
    macro, = cfg["MACROS"]
    lib, = cfg["MACROS"][macro]["lib"]["nom_typ_1p20V_25C"]
    model = Path(os.environ["PDK_SRAM"]).parent / 'lib' / Path(lib).name
    flags = "-DMIMIC_SRAM_MACRO" + (" -DMIMIC_IHP_CELLS" if latch else "")
    source = " ".join(mutate.CORE + mutate.SHELL)
    script = f"""
read_liberty -lib {os.environ['PDK_LIB']}
read_liberty -lib {model}
read_verilog -defer -sv -I. {flags} {source}
hierarchy -check -top {top}
proc
flatten
opt_clean
memory_map
opt_clean
check -assert
write_json full.json
"""
    (src / 'run.ys').write_text(script)
    subprocess.run(['yosys', '-q', '-s', 'run.ys'], cwd=src, check=True)
    return json.loads((src / 'full.json').read_bytes())['modules'][top]


def bit(m, name):
    signal, = m['netnames'][name]['bits']
    return signal


def check_pair(a, b):
    """Require structural identity except for the one reset constant."""
    changed, = [k for k in a['cells'] if a['cells'][k] != b['cells'][k]]
    cell = b['cells'][changed]
    require(cell['connections']['Q'] == [bit(b, 'u_core.match_b_q')], changed)
    params = cell['parameters']
    require(params['ARST_VALUE'] == '1', "Expected a reset to one")
    params['ARST_VALUE'] = '0'
    try:
        require(a == b, "Another difference")
    finally:
        params['ARST_VALUE'] = '1'


def boundary(m, latch, control):
    """Cut at state outputs. Compare every input to state and all top outputs."""
    cells, ports = m['cells'], m['ports']
    data = bit(m, 'u_core.match_b_q')
    internal, meta = bit(m, 'rst_ni'), bit(m, 'rst_meta')
    clk, external = bit(m, 'clk'), bit(m, 'rst_n')
    reset = {}
    # Both synchronizer stages are arbitrary and shared. This includes
    # the instant of internal reset release as well as the reset interval.
    common = [internal, meta]
    watch, gates = [], []
    total = Counter()
    match = None
    if control == "pad":
        # Bad observation control. Route the held value straight to OE0.
        ports['uio_oe']['bits'][0] = data
    for name, cell in list(cells.items()):
        kind = cell['type']
        if kind in COMB:
            continue
        del cells[name]
        links = cell['connections']
        if kind == '$adff':
            p, q = cell['parameters'], links['Q']
            require(int(p['ARST_POLARITY'], 2) == 0, name)
            if q in ([meta], [internal]):
                require(links['ARST'] == [external] and p['ARST_VALUE'] == '0', name)
            else:
                require(links['ARST'] == [internal] and len(q) == len(p['ARST_VALUE']), name)
                # Bit vectors in connections are least significant bit first.
                reset.update(zip(q, p['ARST_VALUE'][::-1]))
            if data in q:
                require(q == [data] and links['CLK'] == [clk] and int(p['CLK_POLARITY'], 2), name)
                if control == "hold":
                    # Bad transition control. Let the difference persist.
                    links['D'] = q
                match = links['D']
            total['flops'] += len(q)
        elif kind == 'sg13cmos5l_dlhrq_1':
            q, = links['Q']
            require(links['RESET_B'] == [internal], name)
            gates += links['GATE']
            reset[q] = '0'
            total['latches'] += 1
        elif kind == 'sg13cmos5l_lgcp_1':
            common += links['GCLK']
            total['gates'] += 1
        else:
            require(kind.startswith('RM_IHP') and len(links['A_DOUT']) == 16, kind)
            common += links['A_DOUT']
            total['store'] += 1
        for k, direction in cell['port_directions'].items():
            if direction == 'input':
                watch += links[k]
            else:
                require(direction == 'output', name)

    require(match and data in reset and len(reset) == 5534, total)
    require(total == Counter(flops=5536 - latch * 2963, latches=2963 * latch,
                             gates=40 * latch, store=1), total)
    require(set(reset.values()) == set('01') and not set(reset) & set(common), "Bad reset")
    require(sum(len(p['bits']) for p in ports.values() if p['direction'] == 'output') == 24,
            "Not all outputs")
    free = max(b for n in m['netnames'].values() for b in n['bits'] if type(b) is int) + 1

    def replace(bits):
        nonlocal free
        result = []
        for b in bits:
            # Do not assume a convenient value for an unspecified input.
            if b == 'x':
                common.append(free)
                b = free
                free += 1
            require(b != 'z', "Floating driver")
            result.append(reset.get(b, b))
        return result

    for cell in cells.values():
        for k, direction in cell['port_directions'].items():
            if direction == 'input':
                cell['connections'][k] = replace(cell['connections'][k])
            else:
                require(direction == 'output', k)
    for p in ports.values():
        if p['direction'] == 'output':
            p['bits'] = replace(p['bits'])
    ports['watch'] = dict(direction='output', bits=replace(watch))
    ports['next_match'] = dict(direction='output', bits=replace(match))
    if gates:
        ports['latch_open'] = dict(direction='output', bits=replace(list(dict.fromkeys(gates))))
    ports['common'] = dict(direction='input', bits=common)
    m['netnames'] = {k: dict(bits=p['bits'], hide_name=0, attributes={}) for k, p in ports.items()}
    m['attributes'] = {}
    return len(watch)


def verdict(text, control):
    marker = "model found: FAIL!" if control else "no model found: SUCCESS!"
    require(text.count("SAT proof finished - ") == 1 and
            "SAT proof finished - " + marker in text, f"Missing result for {control}")


def compare(d, pair, latch, control, output):
    checks = []
    for name, original in zip(['gold', 'fault'], pair):
        mod = copy.deepcopy(original)
        checks.append(boundary(mod, latch, control))
        (d / (name + '.json')).write_text(json.dumps(dict(modules={name: mod})))
        del mod
    require(checks[0] == checks[1], checks)
    gates = ' -prove gold_latch_open 0' if latch else ''
    # A control must make the outputs of the two copies disagree.
    extra = '' if control else ' -prove gold_next_match 0' + gates
    script = f"""
read_json gold.json
read_json fault.json
miter -equiv -make_outputs -flatten gold fault both
hierarchy -check -top both
opt -full -keepdc
check -assert
sat -prove trigger 0{extra} both
"""
    (d / 'compare.ys').write_text(script)
    path = output / f"release-{latch}-{control or 'compare'}.log"
    with path.open('w') as log:
        subprocess.run(['yosys', '-Q', '-T', '-s', 'compare.ys'], cwd=d, stdout=log,
                       stderr=subprocess.STDOUT, check=True)
    verdict(path.read_text(), control)
    print("latches", latch, "state input bits", checks[0],
          f"detected {control}" if control else "proved", flush=True)


def run(output):
    output.mkdir(parents=True, exist_ok=True)
    with inventory.candidate() as (_, mutate):
        cases = [mutate.NONE, *inventory.changed(mutate)]
        for latch in (1, 0):
            pair = []
            for i in (0, 2):
                with tempfile.TemporaryDirectory() as tmp:
                    pair.append(chip(mutate.planted(cases[i], tmp), mutate, latch))
            check_pair(*pair)
            with tempfile.TemporaryDirectory() as tmp:
                for control in (None, "pad", "hold"):
                    compare(Path(tmp), pair, latch, control, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output.resolve())
