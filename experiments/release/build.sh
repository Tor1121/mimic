#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Lay out an experiment's frozen Verilog with main's own flow and LibreLane
# 3.1.0, in two jobs because one job on GitHub ends after six hours:
#
#   build.sh prepare <main|e1|e2|two|fifth|double|e2fifth|e2double> <density> <work> <tt-support-tools>
#   build.sh route   <work>      placement, routing, repair, extraction, timing, IR drop
#   build.sh finish  <work>      the rest of the same flow, on the same run directory
#   build.sh second  <work>      repair and route a finished route once more, in runs/second
#
# Everything except the Verilog comes from main at BASIS. Two things differ
# from main's settings: the placement density, and the guide pass of
# ../design3/layout/guides before each detailed route. No check is switched off.
#
# LAYERS=metal1 also lets signals use Metal1. The fill step runs after routing,
# and a decap cell has Metal1 plates between its rails, so it would short the
# wires the router put there. That build therefore has no decap cells, only
# filler cells, whose Metal1 is on the rails alone.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
repo=$(git -C "$here" rev-parse --show-toplevel)
lab=$repo/experiments/design3/layout
basis=b28388b3b1e3d49fcabc32c83ba64a982abfddc4
kit=e73adb4045731ddec21634146d536380057f6a26
pdk=ihp-sg13cmos5l
image=ghcr.io/librelane/librelane@sha256:7ef59cbef9f3285e519f94ae394147614e0cdf10c65f0b9635d98be2860e0830
split=Mimic.OpenROAD.IRDropReport
next=Magic.StreamOut
export PYTHONDONTWRITEBYTECODE=1
RUN=${RUN:-wokwi}

stage() {
    case "$1" in
        e1)  rev=881dd3ad9399d93e8ec04030a3b3f2be54c75a4b; src=7239f6f45000627f9e97f9d0e987a4254d120329; run=(experiments/design3/stage.py "$2" --variant e1) ;;
        e2)  rev=fd697bf616e864fdb40d95562087c8bf887920e5; src=e57f70a0cd533becad3c9eda1d380e5ad992ac46; run=(experiments/e2/stage.py "$2") ;;
        two) rev=b9b26c6cba29337490f0312dfe09cc052fb8fd76; src=eaa793b2095f5c0273dabaca43a5a32078ac0ae8; run=(experiments/design3/stage.py "$2" --variant two) ;;
        main) rev=$basis; src=$(git -C "$repo" rev-parse "$basis:src")
              run=(-c 'import subprocess,sys; subprocess.run(["git","worktree","add","-q","--detach",sys.argv[1],"HEAD"],check=True)' "$2") ;;
        fifth) # main with a fifth machine
             rev=077adb7f9f84674426a4f2f0b4c3e09e6b8e39d7; src=12160bd2a66a9fa6d038f591f042f4ce87bb045d; run=("$here/patched.py" fifth "$2" "$basis") ;;
        double) # C2 with twice the memory: a 1,024 x 32 macro
             rev=ac5c69203048aa298e320c0e8f0c51568927feaf; src=3a6105aa4ca2ef223de93bb525fdba78f3944a97; run=("$here/patched.py" double "$2") ;;
        e2fifth) # E2 with a fifth machine
             rev=fd697bf616e864fdb40d95562087c8bf887920e5; src=dc61e71d0f6cb756ae9ee3b869bfb08f0e4417da; run=("$here/patched.py" e2 "$2" fifth) ;;
        e2double) # E2 with twice the memory
             rev=fd697bf616e864fdb40d95562087c8bf887920e5; src=2e501cb2c302deef1a09f2b22064e035fdafe2c2; run=("$here/patched.py" e2 "$2" double) ;;
        *) echo "Unknown circuit $1" >&2; exit 2 ;;
    esac
}

flow() {
    docker run --rm --network none ${MIMIC_SECOND:+-e MIMIC_SECOND="$MIMIC_SECOND"} \
        -v "$PDK_ROOT:$PDK_ROOT:ro" -v "$PWD:$PWD" -w "$PWD" \
        "$image" python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk "$pdk" \
        --run-tag "$RUN" --force-run-dir "runs/$RUN" --hide-progress-bar -j 4 "$@" src/config_merged.json
}

unchanged() {
    sha256sum -c ../evidence/source.sha256 --quiet
    test "$(docker run --rm --network none "$image" python3 -c 'import librelane; print(librelane.__version__)')" = 3.1.0
}

mode=${1:?prepare, route or finish}
case "$mode" in
prepare)
    variant=${2:?circuit}; density=${3:?density}; work=$(realpath -m "${4:?new directory}"); tools=$(realpath "${5:?tools}")
    export PDK_ROOT="$work/pdks/$kit"
    test "$(git -C "$tools" rev-parse HEAD)" = a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd
    mkdir "$work"; cd "$work"; mkdir evidence chip chip/tt
    stage "$variant" "$work/index"
    git -C "$repo" worktree add -q --detach "$work/lab" "$rev"
    (cd lab && python3 -B "${run[@]}") | tee evidence/stage.txt
    test "$(git -C index write-tree --prefix=src/)" = "$src"
    git -C "$repo" archive "$basis" | tar -x -C chip
    if [ "$variant" = double ] || [ "$variant" = e2double ]; then
        python3 -B "$here/patched.py" double-config index chip
    fi
    cmp index/info.yaml chip/info.yaml
    git -C index ls-files 'src/*.v' 'src/*.vh' | LC_ALL=C sort >evidence/files
    (cd chip && find src -name '*.v' -o -name '*.vh') | LC_ALL=C sort | cmp evidence/files -
    while read -r file; do cp "index/$file" "chip/$file"; done <evidence/files
    git -C "$tools" archive HEAD | tar -x -C chip/tt
    printf '%s %s %s %s\n' "$variant" "$density-${LAYERS:-original}-${FIXES:-released}" "$src" "$rev" | tee evidence/circuit.txt
    mkdir -p "$PDK_ROOT"
    while read -r hash asset; do
        curl -fsSL --retry 3 --retry-all-errors \
            "https://github.com/fossi-foundation/ciel-releases/releases/download/ihp-sg13-$kit/$asset" -o "pdks/$asset"
        echo "$hash  pdks/$asset" | sha256sum -c -
        tar xf "pdks/$asset" -C "$PDK_ROOT"; rm "pdks/$asset"
    done <"$lab/rc1/pdk.sha256"
    cd chip
    ./tt/tt_tool.py --create-user-config --pdk "$pdk"
    python3 -B "$here/settings.py" "$density" "$lab" "${LAYERS:-original}" "${FIXES:-released}"
    if [ "${LAYERS:-original}" = metal1 ]; then python3 -B "$here/test_bridge.py" verif/layout/obstacle.py; fi
    cp src/config_merged.json ../evidence/
    sha256sum src/*.v src/*.vh src/config*.json src/*.py src/*.tcl librelane_plugin_*.py \
        flow/{sram_check.tcl,check_power_grid.tcl,trim_macro_lef.py} verif/layout/*.{py,tcl} >../evidence/source.sha256
    for map in verif/layout/*.supply.json; do
        mem=$(basename "$map" .supply.json); dir="$PDK_ROOT/$pdk/libs.ref/sg13cmos5l_sram"
        python3 -B verif/layout/macro_supply.py map --verify "$dir/lef/$mem.lef" "$dir/gds/$mem.gds" "$map"
    done
    python3 -B -m pytest -q verif/layout
    mkdir -p runs/wokwi
    docker pull -q "$image"
    unchanged
    ;;
route|second|finish)
    work=$(realpath "${2:?directory}"); export PDK_ROOT="$work/pdks/$kit"; cd "$work/chip"
    docker pull -q "$image"; unchanged
    rc=0
    if [ "$mode" = route ]; then
        flow --to "$split" >flow.log 2>&1 || rc=$?
    elif [ "$mode" = second ]; then
        # Start from the route as measured: after its antenna repair.
        state=$(ls "$PWD"/runs/wokwi/*-openroad-repairantennaspostdrt/state_out.json)
        mkdir -p runs/second
        RUN=second MIMIC_SECOND="$PWD" flow --from Project.RepairRouting --with-initial-state "$state" \
            --to "$split" >second.log 2>&1 || rc=$?
    else
        test "$(cat "../evidence/$([ "$RUN" = second ] && echo second || echo route).exit")" = 0
        rm -rf "runs/$RUN/final"
        flow --from "$next" >finish.log 2>&1 || rc=$?
    fi
    sudo chown -R "$(id -u)" runs 2>/dev/null || true
    echo "$rc" | tee "../evidence/$mode.exit"
    [ "$mode" = route ] && tail -45 flow.log || tail -45 "$mode.log"
    unchanged
    exit "$rc"
    ;;
*) exit 2 ;;
esac
