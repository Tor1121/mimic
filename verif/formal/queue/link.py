"""Splice the stock four-machine decode, routing and FIFO input expressions."""
import pathlib
import re
import subprocess


def link(src, tmp, covers=False):
    rtl = (src / 'mimic_core.v').read_text().splitlines()

    def lines(first, last):
        return '\n'.join(rtl[first-1:last])

    decode = '\n'.join([lines(86, 89), lines(97, 97), lines(101, 104), lines(166, 167)])
    route = lines(181, 188) + '\n' + lines(192, 205)
    for port, net in [('tx_push', 'actual_put'), ('rx_pop', 'actual_get'),
                      ('tx_wdata', '[31:0] actual_data')]:
        expr = re.search(r'\.' + port + r'\(([^()]*)\)', lines(249, 260))[1]
        route += f'\nwire {net} = {expr};'
    shell = pathlib.Path(__file__).with_suffix('.sv').read_text()
    (tmp / 'check.sv').write_text(shell.replace('// DECODE', decode).replace('// ROUTE', route))
    script = f'read_verilog -sv -I{src} check.sv; prep -top link; sat -prove bad 0 -show-ports'
    if covers:
        for signal in ['concurrent', 'blocked', 'clear_bus', 'clear_move']:
            script += f'; sat -set {signal} 1 -show-ports'
    out = subprocess.run(['yosys', '-p', script], cwd=tmp, check=True, text=True,
                         capture_output=True, timeout=30).stdout
    if covers:
        assert out.count('SAT solving finished - model found:') == 4
        (tmp / 'witness.log').write_text(out)
    if 'SAT proof finished - model found: FAIL!' in out:
        return 'routing SAT counterexample'
    if 'SAT proof finished - no model found: SUCCESS!' not in out:
        raise RuntimeError(out[-300:])
    return 'clean'


if __name__ == '__main__':
    here = pathlib.Path(__file__).resolve().parent
    work = here / 'work'
    work.mkdir(exist_ok=True)
    assert link(here.parents[2] / 'src', work, True) == 'clean'
    print('Four-machine routing proved, four SAT witnesses in work/witness.log')
