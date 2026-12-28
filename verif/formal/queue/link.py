"""Splice the stock four-machine decode, routing and FIFO input expressions."""
import pathlib
import re
import subprocess


def link(src, tmp, covers=False):
    rtl = (src / 'mimic_core.v').read_text()

    def cut(first, last):
        """The text from the line that starts with `first` through the one that starts with `last`."""
        start = re.search(r'^ *' + first, rtl, re.M).start()
        return rtl[start:re.compile(r'^ *' + last + r'[^;]*;', re.M).search(rtl, start).end()]

    decode = '\n'.join([cut(r'wire \[6:0\]  sm_rel ', r'wire        sel_sm'), cut('wire        wr ', 'wire        wr '),
                        cut(r'wire \[6:0\]  sw_rel ', 'wire        sw_sel_sm'),
                        cut(r'wire \[N_SM\*32-1:0\] rx_head', r'wire \[N_SM-1:0\] rx_miss')])
    route = '\n'.join([cut('wire        mine ', 'wire        flush '),
                       cut('localparam integer PREV', r'assign link_move\[g\]')])
    ports = cut(r'mimic_fifo #', r'\.rx_level')
    for port, net in [('tx_push', 'actual_put'), ('rx_pop', 'actual_get'),
                      ('tx_wdata', '[31:0] actual_data')]:
        expr = re.search(r'\.' + port + r'\(([^()]*)\)', ports)[1]
        route += f'\nwire {net} = {expr};'
    shell = pathlib.Path(__file__).with_suffix('.sv').read_text()
    (tmp / 'check.sv').write_text(shell.replace('// DECODE', decode).replace('// ROUTE', route))
    script = f'read_verilog -sv -I{src} check.sv; prep -top link; sat -prove bad 0 -show-ports'
    if covers:
        for signal in ['concurrent', 'blocked', 'clear_bus', 'clear_move', 'waits', 'nothing']:
            script += f'; sat -set {signal} 1 -show-ports'
    out = subprocess.run(['yosys', '-p', script], cwd=tmp, check=True, text=True,
                         capture_output=True, timeout=30).stdout
    if covers:
        assert out.count('SAT solving finished - model found:') == 6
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
    print('Four-machine routing proved, six SAT witnesses in work/witness.log')
