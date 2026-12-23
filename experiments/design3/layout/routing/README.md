# E1 clock spacing at 49%

The [routing procedure](../README.md#global-routing-at-49) uses
the frozen E1 source, clock period 20.833333 ns, LibreLane
3.1.0.dev4 and its selected PDK `89d42ee6`. Only the 49% start
is under test. These local measurements cannot qualify a placement.

## First global route

| Clock rule | Iterations per sequence | Router | Whole step | CPU | Metal3 overflow | Total overflow |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [none](e1-49-ndr-none.json) | 50 | 6 min 38 s | 402.432 s | 456.918 s | 31,341 | 32,291 |

The [router log](e1-49-ndr-none.log.gz) shows one sequence with
no spacing relaxations. It routed 43,889 nets over 5,231,692 µm.
Metal3 demand was 246,180 against 242,921 units of capacity.
Local excess demand can be much larger than the difference of
those two numbers because spare tracks elsewhere do not help
the overflowing regions. Metal2 and Metal4 contributed 311
and 639 respectively.

These figures describe the first pass. The timing repair runs
global routing twice more. Clock skew, setup and hold comparisons
require detailed routing and RC extraction.

## Input to both clock trees

The [synthesis report](e1-49-synthesis.rpt.gz) contains 31,553
instances including the SRAM. Standard cells occupy 482,798.61 µm²
before placement. The mapped state uses 2,779 flip-flops, 2,963
latches and 40 clock gates. The synthesis report and netlist both
matched an interrupted run on a previous machine byte for byte.
The fresh placement completed all 36 enabled steps before clock
synthesis, from 05:48:12 to 05:53:48 UTC on December 23.

| Boundary | VPWR | VGND | Result |
| --- | ---: | ---: | --- |
| [Initial grid](e1-49-generate-pdn.log.gz) before modifying the stripes | 524,247 | 514,798 | PSM-0069 on both rails |
| [ExtendPowerStripes](e1-49-stripes.txt) | 11 new stripes | 11 new stripes | Six original stripes replaced per rail |
| [Mimic.CheckPowerGrid](e1-49-grid.txt) immediately after the changes | 0 | 0 | Both connected, empty error reports |
| Checker.PowerGridViolations after global placement | 0 | 0 | Passed |

Numbers in the grid rows are tool counts at each step. The
initial grid is missing the macro connections. The checker
reads the database after the stripe extension and runs a new
analysis on the unmodified SRAM LEF. The final extraction must
still pass the checks on the feedback from that same route.

The inputs to clock synthesis were as follows.

| Input | SHA-256 |
| --- | --- |
| Staged netlist after synthesis | `8eb6d66f7e3e765f9fe63b8c039b4e67414367eec6b87338d8e0c76f71f1e1c0` |
| Database after detailed placement | `81a7244d6dd2d0bee93e124d7af68e6450fdf7217262f591575c651dc1b6d53a` |
| Netlist after detailed placement | `6aeffa10c24de661d84a3bcf49f853e68b0dfb9c33d2b05f5c94ca02595b06b8` |
| Timing constraints | `781bcc6bba3dfb6f4fc1051bdbfe08c7b087d30885a89bd06229ff56e3ae5af6` |
