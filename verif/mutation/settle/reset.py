# SPDX-License-Identifier: Apache-2.0
"""Compare every cell, then discharge reset and retained-data differences by SAT."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import subprocess
from tempfile import TemporaryDirectory

from sites import SRC, Path, cases, mutate, require

TOP = Path(mutate.SHELL[-1]).stem
RAM = 'RM_IHPSG13_1P_1024x16_c2_bm_bist'
LATCH = 'sg13cmos5l_dlhrq_1'
GATE = 'sg13cmos5l_lgcp_1'
# Keys are edit IDs. Values are the exact low bits allowed to differ on reset.
RESET = {6: ['match_b_q'], 72: ['input_stage'], 76: [f'g_output_mode[{i}].mode' for i in range(4)],
         200: []}
for site, signal in enumerate(['valid', 'data', 'dir', 'set'], 320):
    RESET[site] = [f'g_sm[{i}].u_sm.held_{signal}' for i in range(4)]


def yosys(folder, cmd):
    result = subprocess.run(['yosys', '-Q', '-p', cmd], cwd=folder, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, timeout=240)
    require(not result.returncode, result.stdout[-2400:])
    return result.stdout


def compile_one(work, key, edit, latch):
    folder = work / str(key)
    folder.mkdir()
    for name in mutate.CORE + mutate.SHELL + ['mimic_regs.vh', RAM + '.v']:
        text = edit[1] if edit and name == edit[0] else (SRC / name).read_text()
        (folder / name).write_text(text)
    lib = ''
    if latch:
        # Cut the cell boundary. Compare D, GATE and RESET_B on every latch.
        (folder / "cell.v").write_text(
            f"module {LATCH}(output Q, input D,GATE,RESET_B); endmodule\n"
            f"module {GATE}(output GCLK, input CLK,GATE); endmodule\n")
        lib = "read_verilog -lib cell.v;"
    yosys(folder, f"""
        read_verilog -lib {RAM}.v
        {lib}
        read_verilog -defer -DMIMIC_SRAM_MACRO {'-DMIMIC_IHP_CELLS' if latch else ''} {' '.join(mutate.CORE+mutate.SHELL)}
        hierarchy -check -top {TOP}
        proc
        flatten
        opt_clean
        check -assert
        write_json design.json
    """)
    return folder / 'design.json'


def load(path):
    mod = json.loads(path.read_bytes())['modules'][TOP]
    for cell in mod['cells'].values():
        del cell['attributes']
    return mod


def check_graph(gold, path, site):
    other = load(path)
    require(gold['ports'] == other['ports'] and gold['cells'].keys() == other['cells'].keys(),
            f'netlist shape changed for {site}')
    differences = set()
    for key, a in gold['cells'].items():
        b = other['cells'][key]
        if a == b:
            continue
        require(a['type'] == b['type'] == '$adff', key)
        old = a['parameters']['ARST_VALUE']
        new = b['parameters']['ARST_VALUE']
        b['parameters']['ARST_VALUE'] = old
        require(a == b and int(old, 2) == 0 and int(new, 2) == 1, key)
        differences.add(a['connections']['Q'][0])
    expected = {gold['netnames']['u_core.' + wire]['bits'][0] for wire in RESET[site]}
    require(differences == expected and len(expected) == len(RESET[site]), (site, differences, expected))
    print(site, 'identical graph except', len(differences), 'reset bits', flush=True)
    return differences


def cut(mod, latch):
    """Turn state into ports. Keep both D and Q ordering and all macro terminals."""
    nets = mod['netnames']
    clk, rst, release = [nets[k]['bits'] for k in ('clk', 'rst_n', 'rst_ni')]
    flops, latches, gate, memory = {}, [], [], []
    inputs, enables = [], []
    known = {'$mux', '$pmux', '$eq', '$and', '$gt', '$logic_not', '$logic_and', '$not',
             '$scopeinfo', '$add', '$logic_or', '$or', '$shiftx', '$ge', '$sub', '$reduce_bool',
             '$lt', '$ne', '$xor', '$neg', '$shift', '$shl', '$mul', '$le', '$reduce_or', '$shr'}
    for key, cell in list(mod['cells'].items()):
        kind, c, p = cell['type'], cell['connections'], cell['parameters']
        if kind in known:
            continue
        if kind == '$adff':
            require(c['ARST'] in (rst, release) and not int(p['ARST_POLARITY'], 2), key)
            for q, d, v in zip(c['Q'], c['D'], p['ARST_VALUE'][::-1], strict=True):
                require(q not in flops and v in '01', key)
                flops[q] = (d, v, c['CLK'], int(p['CLK_POLARITY'], 2), c['ARST'])
        else:
            require(kind in (LATCH, GATE, RAM), key)
            if kind == LATCH:
                require(c['RESET_B'] == release, key)
                latches.extend(c['Q'])
                enables.extend(c['GATE'])
            elif kind == GATE:
                require(c['CLK'] == clk, key)
                gate.extend(c['GCLK'])
            else:
                memory.extend(c['A_DOUT'])
            for name, bits in c.items():
                if cell['port_directions'][name] == 'input':
                    inputs.extend(bits)
        del mod['cells'][key]
    require((len(latches), len(gate), len(memory)) == ((2963, 40, 16) if latch else (0, 0, 16)),
            'unexpected storage')
    falling = nets['u_core.u_mrx.n0']['bits']
    sync = release + nets['rst_meta']['bits']
    require(set(q for q, (_, _, _, _, ar) in flops.items() if ar == rst) == set(sync), 'reset domain')
    require([q for q, (_, _, _, edge, _) in flops.items() if not edge] == falling, 'falling sample')
    for _, _, clock, _, _ in flops.values():
        require(clock == clk or clock[0] in gate, 'unknown clock')
    # All unreachable mux don't-cares get independent shared symbolic inputs.
    fresh = max(b for w in nets.values() for b in w['bits'] if isinstance(b, int))
    choices = []
    for cell in mod['cells'].values():
        for pin, bits in cell['connections'].items():
            for j, bit in enumerate(bits):
                if bit == 'x':
                    require(cell['port_directions'][pin] == 'input', 'unknown driver')
                    fresh += 1
                    bits[j] = fresh
                    choices.append(fresh)

    def port(name, direction, bits):
        if bits:
            mod['ports'][name] = dict(direction=direction, bits=bits)
            nets[name] = dict(hide_name=0, bits=bits, attributes={})

    port('q', 'input', list(flops))
    port('d', 'output', [d for d, *_ in flops.values()])
    port('cfg', 'input', latches)
    port('external', 'input', memory + gate + choices)
    port('requests', 'output', inputs)
    port('gates', 'output', enables)
    print(len(flops), 'FFs,', len(latches), 'latches,', len(gate), 'clock gates,',
          len(inputs), 'macro input bits', flush=True)
    # The two external reset synchronizer FFs and the falling-edge sampler
    # need not still be at their reset values on the first active rise.
    return flops, sync + falling


def vector(bits):
    return '{' + ','.join(reversed(bits)) + '}'


def miter(mod, flops, free, edits):
    """Base at reset through first active rise, then the inductive relation."""
    qs = list(flops)
    where = {q: i for i, q in enumerate(qs)}
    # Every differing reset is on the main positive edge, including
    # each of the four copies of the retained writer.
    for group in edits.values():
        for q in group:
            require(q not in free and flops[q][2] == mod['ports']['clk']['bits']
                    and flops[q][3] == 1 and flops[q][1] == '0', 'unexpected reset')
    valid = {}
    for i in (321, 322, 323):
        for payload, flag in zip(RESET[i], RESET[320], strict=True):
            q, v = [mod['netnames']['u_core.' + w]['bits'][0] for w in (payload, flag)]
            require(q in edits[i] and v in edits[320], 'invalid pairing')
            valid[q] = where[v]
    affected = sorted(set.union(*edits.values()))
    pos = {q: i for i, q in enumerate(affected)}
    ports = mod['ports']
    declarations, shared, outputs = [], [], []
    for k, p in ports.items():
        width = len(p['bits'])
        if p['direction'] == 'input':
            if k != 'q':
                declarations.append(f'input [{width-1}:0] {k}')
                value = "(first ? '0 : cfg)" if k == 'cfg' else k
                shared.append(f'.{k}({value})')
        else:
            outputs.append(k)
    n = len(qs)
    declarations += [f'input [{n-1}:0] state', 'input [8:0] site', f'input [{len(pos)-1}:0] delta',
                     'output ok', 'output unmasked']
    lines = ['module check #(parameter first=0) (' + ',\n'.join(declarations) + ');']
    initial = [f'state[{j}]' if q in free else "1'b" + flops[q][1] for j, q in enumerate(qs)]
    lines.append(f'wire [{n-1}:0] a = first ? {vector(initial)} : state;')
    change, hide = ["1'b0"] * n, ["1'b0"] * n
    for q, idx in pos.items():
        site, = [i for i, bits in edits.items() if q in bits]
        # One source edit, including every machine it affects. Combining
        # unrelated edits (e.g. 76 with 320) is a different circuit.
        later = "1'b0"
        if q in valid:
            later = f'(delta[{idx}] & !a[{valid[q]}])'
            hide[where[q]] = f'!left_d[{valid[q]}]'
        change[where[q]] = f"(first ? (site == 9'd{site}) : {later})"
    lines.append(f'wire [{n-1}:0] b = a ^ {vector(change)};')
    for side, state in [('left', 'a'), ('right', 'b')]:
        conns = shared + [f'.q({state})']
        for k in outputs:
            lines.append(f"wire [{len(ports[k]['bits'])-1}:0] {side}_{k};")
            conns.append(f'.{k}({side}_{k})')
        lines.append(f"step {side}({','.join(conns)});")
    same = [f'(left_{k} == right_{k})' for k in outputs if k != 'd']
    if 'gates' in ports:
        same.append('(!first || !(|left_gates))')
    lines.append(f'wire [{n-1}:0] ignore_d = {vector(hide)};')
    lines.append('assign unmasked = (left_d == right_d);')
    lines.append('assign ok = ' + ' && '.join(same) + ' && !|((left_d ^ right_d) & ~ignore_d);')
    lines.append('endmodule')
    return '\n'.join(lines)


def proof(work, gold, changes, latch):
    flops, free = cut(gold, latch)
    (work / 'cut.json').write_text(json.dumps(dict(modules={'step': gold})))
    (work / 'check.sv').write_text(miter(gold, flops, free, changes))
    for first in (1, 0):
        control = '' if first else 'sat -prove unmasked 1 -falsify'
        log = yosys(work, f"""
            read_json cut.json
            read_verilog -sv check.sv
            chparam -set first {first} check
            hierarchy -check -top check
            proc
            flatten
            opt -full
            check -assert
            techmap
            opt
            opt_clean
            sat -prove ok 1 -verify
            {control}
        """)
        require('no model found: SUCCESS' in log, log[-1400:])
        if not first:
            require('model found: FAIL' in log, 'missing invalid-data counterexample')
    print('PASS startup, induction, and required invalid-data counterexample', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, default=2)
    args = parser.parse_args()
    edits = cases()
    for latch in (False, True):
        print('LATCH' if latch else 'FF', flush=True)
        with TemporaryDirectory() as tmp, ThreadPoolExecutor(args.jobs) as pool:
            work = Path(tmp)
            paths = pool.map(lambda i: compile_one(work, i, edits.get(i), latch), [0, *RESET])
            gold = load(next(paths))
            changes = {i: check_graph(gold, path, i) for i, path in zip(RESET, paths, strict=True)}
            proof(work, gold, changes, latch)


if __name__ == '__main__':
    main()
