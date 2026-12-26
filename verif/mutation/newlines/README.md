**0 caught, 0 unnoticed, 0 undecided faults, 524 not reached.** The unchanged
control timed out. There is no fault detection rate to report.

At `49fe66de15e1633b7c4ee00e29d21606865d1d35`, the local command
`python3 verif/mutation/mutate.py one none --chip` exited 1. Yosys
elaboration, compilation and all three pin benches passed. Lockstep took
1500.068 seconds and the harness reported `timeout (lockstep, limit 1500s)`.
This gives no verdict on the unchanged design. The run stopped before latch,
formal and whole-chip cocotb stages. The separate unchanged SRAM model
check was interrupted without a verdict. The environment used Icarus 14.0
(devel) and cocotb 2.1.0.dev0+41564633, with the default 20 seeds and
5000 cycles. No hardware was used.

From the repository root run `python3 verif/mutation/newlines/lines.py`.
It selects candidates by their reported line in the target-side hunks
of a zero-context diff against main at
`979dd1c1e25d47f4ab773df44b66ebef22424628`. Of 2264 edits across core
and shell, 95 store, 20 CRC, 118 core, 103 MRX and 188 SM edits match.
Distinct edits at the same position count separately. No earlier verdicts
were reused. Core, register definitions, CRC and store changed since
`be39ef4f3f77c989f6b6f3e4b2cd29f290e234b6`, so matching whole-design
dependencies could not be assumed.

`results.tsv` lists every edit. The script accepts `--places store` (or
crc, core, mrx, sm) to print exact edits for the harness and `--table DIR`
to tabulate block JSON checkpoints named store.json, crc.json and so on.
Absent results count as not reached. Timeouts, errors and invalid edits
count as undecided.
