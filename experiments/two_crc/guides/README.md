# Replaying the SRAM guide repair

[The patch](rim.patch) applies to the staged placement script with SHA-256
`9da3023ce52425440c76007128e79e48a0826af9dc2309d220415d3052b40065`.
The `two-rim` index adds just this change to `two`. It leaves RTL,
antenna and timing repair, physical obstructions, and signoff intact.

## Check the recorded crossings

From the experiment checkout with a fresh work directory, run

```sh
set -eu
work=$(mktemp -d)
lab="$PWD/experiments/two_crc"
python3 -B experiments/design3/stage.py --variant two "$work/original"
python3 -B experiments/design3/stage.py --variant two-rim "$work/fixed"
old="$work/original/verif/layout/obstacle.py"
new="$work/fixed/verif/layout/obstacle.py"
case50="$lab/evidence/50-guides.json"
python3 -B "$lab/guides/check_pins.py" "$new" "$case50"
python3 -B -m unittest discover -s "$work/fixed/verif/layout"
```

For the negative control substitute `"$old"` for `"$new"` and add
`-f`. Require the old detour exception on the first address net. The
test uses the recorded guide order and grid. It checks both pin
guides by object identity, all exterior and rim cells, connected paths
on each layer, and the actual replacement boxes from the database.
It also exercises 32 bend positions and the skip path with a short
link elsewhere on the same net.

## Inspect the database

Use the image and PDK from [the build](../../design3/layout/build.sh).
The original reports have no database. To regenerate the original
failure run `build.sh` at 50 with variant `two`, leaving the failed
work directory intact. The ODB path is the `odb` field of
`chip/runs/wokwi/47-project-repairrouting/state_in.json`. The retry
archives this input separately. Use only the matching digest below.

Run inside the pinned image with the experiment scripts, original and
revised planners and database mounted. Assign the paths above and
`db` in the container. Use a fresh writable directory for output.

```sh
expected=1e8f89f5a211826585e2876cc8dd7e5e53182e3356432af3c0dbccf4dcb8c011
openroad -exit -no_splash -threads 1 -python "$lab/guides/reproduce.py" \
    "$db" "$expected" "$old" crossing.json "$new"
```

The [result](../evidence/50-guides.json) includes the original inventory
counts and the guides before and after the edit. The original planner
must raise on the same net identified by the inventory. Every instance
and block terminal is compared with its net. The check also compares
the complete multiset of pin and jumper guides, including flags.

For the independent [readback](../evidence/50-readback.json) run the
saved step's `guides/COMMANDS` with the new script and a fresh output
ODB path. Keep the three original LEFs and include the flow's
`scripts/odbpy` directory in PYTHONPATH. Set `edited` to that output.

```sh
openroad -exit -no_splash -threads 1 -python "$lab/guides/readback.py" \
    "$db" "$edited" readback.json
```

This check uses the actual grid lines and die edge to expand guide
boxes. Same-layer cells connect at common edges and only explicit
vias connect different layers. It verifies every edited net, including
ordinary through traffic. This is a guide-level connectivity test.
Detailed routing, antenna, physical rules, extracted connectivity,
supplies and corner timing still require separate results.
