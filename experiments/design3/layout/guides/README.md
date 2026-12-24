# Inspecting the SRAM routing guides

The [generator](stage.py) checks the original `verif/layout/obstacle.py`
against a pinned SHA-256 digest. It copies the planner definitions byte for
byte into one standalone script, then adds [a new entry point](runtime.py).
The original chip archive, configuration and global routing settings stay
unchanged. This is an optional routing experiment. Its overlay digest
belongs alongside the design tree and tool image in any comparison.

The inventory uses the planner's grid lines and one-pitch inset. A guide
can be inside the lower left rectangle without reaching the deep inset.
The report lists both cases separately on each net. Coordinates are in
database units. The geometry records the conversion to micrometres.

| Case | Action |
| --- | --- |
| Deep special or supply net | Record the complete inventory and stop before editing |
| Other special or supply net | Keep the whole net intact |
| Ordinary net with any terminal or jumper guide in the rectangle, including the rim | Keep the whole net intact, including short links elsewhere |
| Other ordinary nets | Run the original detour and short-link passes |

The original bridge function checks every proposed deep crossing before
the first deletion. The two original passes see only the eligible nets.
The audit checks the multiset of guide rectangles, layer pairs and flags
on each protected net again before returning to the ODB writer. A failed
preflight or postcheck raises and prevents the callback from writing an
output ODB. A malformed or incomplete inventory cannot authorize an edit.

Leaving a protected net intact can leave an unhelpful deep guide. The
detailed router still sees the physical SRAM routing obstructions. A
successful audit alone says nothing about electrical connectivity or
timing. Check the final routed geometry, marker locations, antenna, pin
connectivity, supplies, extraction, LVS, electrical limits and all timing
corners. In particular the timing repair can trigger incremental global
routing after this step.

## Reproduce the overlay

Use a clean, staged chip archive and a fresh directory next to it.
The paths below are absolute. Use the same source and generator when
reconstructing an archived overlay.

```sh
g="$PWD/experiments/design3/layout/guides"
chip="$PWD/trial/chip"
src="$chip/verif/layout/obstacle.py"
overlay="$PWD/trial/guide-overlay"
python3 -B "$g/stage.py" "$src" "$overlay"
python3 -B "$g/stage.py" "$src" "$overlay" --check
chmod 0444 "$overlay/obstacle.py"
```

Opt in by adding this single read-only bind to the layout container
after binding the chip directory. Both paths refer to the same chip
location on host and in container, as in `layout/build.sh`.

```sh
--mount "type=bind,src=$overlay/obstacle.py,dst=$src,readonly"
```

The existing `AvoidSRAM.get_script_path()` resolves that filename.
`OdbpyStep` supplies `reader.click_odb`, the input ODB and `--output-odb`.
The callback writes `guide-audit.json` in the same directory as its
output. Only this opt-in invocation should carry an applied guide audit.
Save both overlay files, the original repair input ODB named by
`*-project-repairrouting/state_in.json`, `evidence/repair.json`,
`*-project-repairrouting/guides/guide-audit.json` and the adjacent log.
Retain these on a failed run too. An ODB digest cannot reconstruct guides.

## Check the evidence

After collecting the repair input digests, set `audit` to the applied
report and `repair` to the corresponding `evidence/repair.json`.

```sh
python3 -B "$g/verify.py" "$src" "$overlay" "$audit" "$repair"
```

The [receipt checker](verify.py) regenerates the overlay in memory, checks
both files, matches the input digest and recomputes each recorded decision.
This first receipt has `checked_capture=false`. Restoring a guided route
for verification also requires the independent inspection below.

Use a copy of the repair input database at `$db`. The inspection
imports OpenROAD's own `Tech` and `Design`, then calls `readDb`. No
LEF list, design configuration, PDK mount or LibreLane reader is needed.
Use a fresh results directory writable by the container. There is no
extra `--` separator before `--inspect-only`. On a Docker VFS host,
prefer the existing pinned container if it already has the scratch
directory mounted. Run only the final OpenROAD invocation there, with
paths adjusted for that mount. Creating a fresh container on VFS used
roughly 12 GB of temporary storage in the local trial.

```sh
image=sha256:262e41929dc9146ea00a05c6131d33195e2e52416b29c0867fd1114bbc926190
expected=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["state_in"]["odb"])' "$repair")
scratch=$(mktemp -d)
results="$scratch/results"
mkdir -m 1777 "$results"
install -m 0444 "$db" "$scratch/input.odb"
inspection="$results/inspection.json"
docker run --rm --network none -w /results -e PYTHONDONTWRITEBYTECODE=1 \
    --mount "type=bind,src=$overlay/obstacle.py,dst=/obstacle.py,readonly" \
    --mount "type=bind,src=$scratch/input.odb,dst=/input.odb,readonly" \
    --mount "type=bind,src=$results,dst=/results" "$image" \
    openroad -exit -no_splash -threads 1 -python /obstacle.py \
    --inspect-only /input.odb "$expected" /results/inspection.json
```

This runs the classification and bridge preflight without calling the
editor or writing an ODB. An absent GCell grid, empty guide set or
wrong digest fails the inspection. Match an applied report to the
inspection with the following command.

```sh
python3 -B "$g/verify.py" "$src" "$overlay" "$audit" "$repair" \
    --capture "$db" --inspection "$inspection"
```

## Restore archived reports

The workflow saves `before.odb` in a separate capture archive. The first
receipt, `evidence/guide-result.json`, is recorded before the independent
inspection. [Reinspection](../reinspect.sh) adds `inspection/audit.json`
and `inspection/verified.json` under the same evidence directory. A new
[restore](../restore.py) reads the downloaded database, compares the two
inventories and requires both receipts to match. Only the second receipt,
with `checked_capture=true`, can become the verified guide plan. The
inspection runs in the original workflow. Restore checks the saved
evidence without rerunning OpenROAD.

Start with separate unpacked archives named by a common `$prefix` and a
fresh `$work` prepared with `PREPARE_ONLY=1` as in [unpack.sh](../unpack.sh).
Use the first command for a guided route. For a failed run use the second
command in its own fresh work directory. It checks the staged inputs and
copies available step reports, even when final views are missing. It
writes `diagnostic.json` only and cannot authorize any post-route suite.

```sh
python3 -B "$g/../restore.py" "$work" "$prefix-reports" "$prefix-physical" \
    --database "$prefix-database" --capture "$prefix-capture"

python3 -B "$g/../restore.py" "$work" "$prefix-reports" --diagnostic
```

## Synthetic checks

The [tests](check.py) use synthetic database objects. Supplying the path
to LibreLane's `reader.py` also exercises its real Click callback with
synthetic OpenROAD objects. This last check needs Click. The other checks
use only the Python standard library.

```sh
python3 -B "$g/check.py" "$src" "$PWD/trial/guide-tests" --reader "$reader"
```

## Attempts

1. D1 at 49% stopped before the detailed route. The archived ODB digest
   is `e97549f1f5b8de2b05029d8e8dbac177ef5b3613fafcc87df215253153170112`.
   Only the digest survives in the report. The exception covers a special
   net, a terminal or an antenna jumper anywhere in the blocked rectangle.
   The six jumpers in the antenna log cannot identify the cause.
2. First routing option from the experiment log. Keep entire sensitive
   signal nets intact through both edits. Inspect the classification in
   the same database used for repair. Refuse any deep special or supply
   net. Use the inherited planner on the remaining nets. Test the Python
   logic in isolation before considering a fresh physical build.
3. The first host import check found Click and no Rich. The callback
   test substitutes the unused table renderer and the C++ database API.
   All eight synthetic checks passed, including the real reader callback.
   On eligible nets both planners performed the same ordered operations,
   replacing six boxes with fourteen and moving one short link. Four
   sensitive nets received no edits. A second pass made no edits.
4. Added the offline receipt, database units and explicit file permissions
   for collecting a container's report. Nine checks passed. Repeated
   after adding terminal-shape and exact JSON type checks, nine passed
   again. Negative cases include a missing flag, a lost coincident guide,
   changes to either overlay file, a wrong ODB, a late malformed crossing,
   a deep special or supply, partial evidence and a false net decision.
5. An argument probe in the pinned layout image confirmed
   `openroad -exit -no_splash -threads 1 -python SCRIPT --inspect-only DB HASH REPORT`.
   The interpreter receives these last five arguments starting with
   the script name. Its executable is
   `/nix/store/5ksvpjf6v893xnylrr4z127qxwbl6mg9-openroad-26.4.post5-python3-3.14.10-env/bin/openroad`.
6. Inspected a scratch copy of B1 at 48%, step 39, using the pinned
   image without any PDK or project mount. Ordinary Python could not
   find `odb`. OpenROAD read the database and reached the grid lookup.
   That input precedes global routing. Its missing grid raised
   `AttributeError` at `getGridX` and produced no audit. The input
   SHA-256 remained
   `8cc709e911ab63415064e39b1c63241c19b34265230422a39ebd983d10c7027e`.
7. Added explicit failures for absent and incomplete grids. Ten synthetic
   checks passed, including the real callback. The final generated
   overlay SHA-256 is
   `c20a00686ac31f416b3fc328b65fe8664f3e133f8a7a28584819546c2fc3ddbb`.
   This trial did not inspect a complete routed database, alter an
   existing route or start a build.
8. The original restore path accepted a collection receipt without
   checking whether the independent inspection succeeded. Required
   the capture archive and both receipts, and added a separate mode to
   open stopped runs. The host Python lacked pytest. With the CAD
   environment's Python 3.11.6 and pytest 9.0.0 the command below passed
   27 selected cases, including 11 new cases. It reconstructs the pinned
   planner from the two archived patches using `patch` in scratch and
   exercises the real verifier with synthetic data. Rejections include
   a missing or duplicate capture, different database bytes, incomplete
   or altered inspection evidence and failed collection. The stopped
   run produced no verification receipt.

```sh
python3 -B -m pytest -q "$g/../check_restore.py" \
    -k 'guide or stopped or test_complete or early_database or changed_after_timing or wrong_file'
```
