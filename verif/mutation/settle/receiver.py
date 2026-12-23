# SPDX-License-Identifier: Apache-2.0
"""Unbounded two-copy receiver proofs, including the actual rate-write rule."""
import subprocess
from tempfile import TemporaryDirectory

from sites import HERE, SRC, Path, cases, require


def expose(text):
    start = '    output wire frame'
    require(text.count(start) == text.count('endmodule') == 1, 'unexpected receiver')
    return text.replace(start, '    output wire frame, output wire [15:0] probe').replace(
        'endmodule', 'assign probe = {phase_hi,prev,st,q,seen,alt,last,n0,n1};\nendmodule')


def prove(tmp, i, other, expect):
    folder = tmp / str(i)
    folder.mkdir()
    (folder / 'mimic_regs.vh').write_bytes((SRC / 'mimic_regs.vh').read_bytes())
    (folder / 'mimic_mrx.v').write_text(expose((SRC / 'mimic_mrx.v').read_text()))
    (folder / 'variant.v').write_text(expose(other).replace('module mimic_mrx', 'module changed'))
    core = (SRC / 'mimic_core.v').read_text()
    start = core.index('    reg [1:0] mrx_clock;')
    mode = core[start:core.index('    mimic_mrx #', start)]
    require(mode.count('always') == 1, mode)
    top = (HERE / 'receiver.sv').read_text().replace('// CLOCK_REGISTER', mode)
    (folder / 'compare.sv').write_text(top)
    (folder / 'check.sby').write_text(f"""[options]
mode prove
depth 5
multiclock on
expect {expect}
[engines]
smtbmc bitwuzla
[script]
read_verilog mimic_mrx.v variant.v
read_verilog -formal -sv compare.sv
prep -top compare -flatten
[files]
mimic_regs.vh
mimic_mrx.v
variant.v
compare.sv
""")
    result = subprocess.run(['sby', '-f', 'check.sby'], cwd=folder, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, timeout=180)
    status = (folder / 'check/status').read_text().split()[0]
    require(result.returncode == 0 and status == expect, result.stdout[-2500:])
    print(i, status, flush=True)


if __name__ == '__main__':
    edits = cases()
    with TemporaryDirectory() as work:
        # A stuck got flag really changes a receiver output.
        prove(Path(work), 94, edits[94][1], 'FAIL')
        for site in (92, 134, 143, 157, 194):
            prove(Path(work), site, edits[site][1], 'PASS')
