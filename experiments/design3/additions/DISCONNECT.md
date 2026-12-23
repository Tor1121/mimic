# After the last SPI transaction

E1 in its default mode matches **425,765 of 425,765 recorded
clocks** from the two 40 MHz programs. Neither program writes the
new option registers. This separate test replays the older pin
captures at 25 ns per clock. The [USB and Ethernet
handoff](../bridge) has its own 48 MHz clock and workload.

| Program | Clocks | SPI writes | Reads | First quiet clock | Clocks after cutoff | Chip activity in that interval |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Ethernet address reply | 197,579 | 421 | 0 | 133,136 | 64,443 | Drives the transmit pair for 9,280 clocks |
| I²C watch and replace | 228,186 | 546 | 26 | 194,087 | 34,099 | Pulls SDA low for 4,344 clocks |

[Saved run](after.json) · [pin monitor](disconnect.cpp) ·
[reader and negative controls](disconnect.py)

The harness includes the SPI target and all four machines. It
drives the serial pins from each current row and presents the prior
sample of SDA, SCL and receive data at the next rising edge. The
bench records the GPIO inputs after sampling the outputs. Clock
zero is the first snapshot, already inside the first transaction.
The reader checks the complete source manifest, both compressed
file hashes and the exact number of clocks. At every sample it
compares MISO, all output enables, both transmit values and
open-drain SDA. It checks every internal SPI access, including the
last access 12 clocks before each cutoff. There must be none after
cutoff and CS must stay high with SCK low. Each example must show
actual activity in the quiet interval.

A wrong MISO value at clock 8 in either capture, a changed TD+
at 148,007 and a missing SDA claim at 195,157 all failed at that
sample. This is a fixed-input replay. In particular, the resolved
SDA input is recorded. The external controller does not react to a
different SDA value during this check.

## With responding devices

The [E1 package run](peers-e1.json) and [C2 run](peers-c2.json)
closed that gap for these two programs. The peer models saw
the live outputs and supplied new inputs at the next sample.
Both passed the two package tests and all seven software
checks. The 48,203 Ethernet and 46,485 I²C change
records matched the original traces byte for byte after
decompression. There were 296 store writes while preparing
Ethernet and 256 for I²C. Neither trace has a later SPI access.
These were simulations with digital peers. Cable delays and
electrical behaviour at the pads remain unmeasured.

## Reproduce

Use a full clone containing commit `6034bc5c`. Run in
`experiments/design3`. Choose a new absolute directory `work` on a
system with Python 3.11 or later, Verilator, a C++ compiler and
pytest. The staging command verifies the E1 hashes before the build.

```bash
set -euo pipefail
mkdir "$work"
python3 -B stage.py --variant e1 "$work/e1"
bash bridge/build_switch.sh "$work/e1" "$work/model"
bash additions/disconnect.sh "$work/model" "$work/replay"
cmp "$work/replay/proof.json" additions/after.json
python3 -B -m pytest -q additions/check_disconnect.py
```

The [whole-chip run](no_host.sh) uses cocotb to recompute peer
behaviour at each clock. It takes the
seven software checks, two whole-chip tests, peer models, audit
and original traces directly from the same commit into a fresh
copy of the staged hardware tree. It runs the tests unchanged and
compares both updated CSV files after decompression. Set `SIM`
to `icarus` or `verilator` and use a fresh path for each run.

```bash
SIM=verilator bash additions/no_host.sh e1 "$work/package"
python3 -B additions/peer_receipt.py e1 "$work/package" | cmp - additions/peers-e1.json
SIM=icarus bash additions/no_host.sh c2 "$work/fallback"
python3 -B additions/peer_receipt.py c2 "$work/fallback" | cmp - additions/peers-c2.json
```

Each receipt command reopens the two test reports and measured CSVs,
checks the original staged and peer files, and reads the reference
traces from Git. The commands use the simulator of each recorded run.
The measured times, SPI cutoffs, number of writes and both data
hashes agree between the simulators.
