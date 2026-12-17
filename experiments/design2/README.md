# Trying a single change

The [notebook](../../docs/codex-experiment-2.md) has the measurements and
decisions. Every patch starts from the same frozen source. The checkout
keeps the build of record and its tests intact. The GitHub GDS job on
this branch therefore builds the control. The variant results are local.

## Scope

See the “Needs hardware” rows of
the program survey (`docs/program-limits.md`) on branch
`programs/lift-limits`, revision `4dafa92`. The file is on that branch.

## Source and tests

Run these commands at the top of this branch in a full checkout. Choose
a new directory outside it. The last line shows the exact changes ready
to review. No branch moves.

```sh
python3 experiments/design2/prepare.py crc ../trial
git -C ../trial diff --cached
```

The printed tree ID is the **staged** source used for this trial.
`HEAD:src` still names the complete build of the reference chip. The
unchanged build-of-record test checks that fact. It cannot certify a
variant. A selected variant will need its own build of record before
adoption. The patches contain their own new tests. No old test or
protocol program is replaced.

Use the project's [tool environment](../../docs/check-it-yourself.md).
With that environment active, run the following in the new directory.

```sh
make lint
make lockstep
make lockstep STORAGE=latch
make formal
make chip
make -C verif/replay
(cd sw && PYTHONPATH=../verif/replay:. REPLAY_LOG=../replay.tsv python3 -m pytest -q -rs -p recorder tests)
make -C verif/replay heldout heldout3
```

Also run the new lockstep module given for that trial. For example, for
the CRC trial use both storage choices.

```sh
make -C verif/lockstep COCOTB_TEST_MODULES=dual_crc MODULE=dual_crc
make -C verif/lockstep COCOTB_TEST_MODULES=dual_crc MODULE=dual_crc STORAGE=latch
```

## Layout

The starting point is Tiny Tapeout support tools `a329b99`, the
`ihp-sg13cmos5l` PDK at `e73adb4`, and LibreLane 3.1.0rc1 from image
`sha256:262e41929dc9146ea00a05c6131d33195e2e52416b29c0867fd1114bbc926190`.
I used the programs from that verified image in an isolated local
filesystem. The flow discovers the three project plugins in the checkout.
Use a fresh directory for each density, with the support tools in
`tt` and the PDK root in `PDK_ROOT`. Generate the user configuration
before changing the one number in the merged copy.

```sh
./tt/tt_tool.py --create-user-config --pdk ihp-sg13cmos5l
# Use 40, 47 or 48. Keep the checked-in configuration unchanged.
python3 - 47 <<'PY'
from pathlib import Path
import sys
density = int(sys.argv[1])
cfg = Path("src/config_merged.json")
text = cfg.read_text()
key = '"PL_TARGET_DENSITY_PCT": 40,'
assert text.count(key) == 1
cfg.write_text(text.replace(key, f'"PL_TARGET_DENSITY_PCT": {density},'))
PY
mkdir -p runs/wokwi
python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
  --run-tag wokwi --force-run-dir runs/wokwi --hide-progress-bar -j 4 src/config_merged.json
python3 experiments/design2/measure.py runs/wokwi
```

The smaller timing and power sweeps stop at
`--to Mimic.OpenROAD.IRDropReport`. A complete run continues to GDS,
Magic, LVS and the final checkers. The tables use **OpenROAD.STAPostPNR**
after the final route. The temporary route used by the repair is excluded.
The extractor takes the count and area of standard cells, routed wire
length, worst slack at each named corner, violation counts and the IR
metrics. It records the hashes of the final netlist and DEF when present.
