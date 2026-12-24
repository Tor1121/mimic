#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# The single rc1 comparison has its own build directory, image and kit.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
lab=$(dirname "$(dirname "$here")")
repo=$(git -C "$lab" rev-parse --show-toplevel)
basis=b28388b3b1e3d49fcabc32c83ba64a982abfddc4
source_id=7239f6f45000627f9e97f9d0e987a4254d120329
kit=e73adb4045731ddec21634146d536380057f6a26
pdk=ihp-sg13cmos5l
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
image_id=sha256:262e41929dc9146ea00a05c6131d33195e2e52416b29c0867fd1114bbc926190
work=$(realpath -m "${2:?trial directory}")
export PDK_ROOT="$work/pdks/$kit" PYTHONDONTWRITEBYTECODE=1
install_kit() {
    mkdir -p "$work/pdks"
    mkdir "$PDK_ROOT"
    while read -r hash asset; do
        curl -fsSL --retry 3 --retry-all-errors \
            "https://github.com/fossi-foundation/ciel-releases/releases/download/ihp-sg13-$kit/$asset" -o "$work/pdks/$asset"
        echo "$hash  $work/pdks/$asset" | sha256sum -c -
        tar xf "$work/pdks/$asset" -C "$PDK_ROOT"
    done < "$here/pdk.sha256"
    test -s "$PDK_ROOT/$pdk/libs.tech/librelane/config.tcl"
}
case "${1:?prepare, build or restore}" in
  prepare|restore)
    tools=$(realpath "${3:?support tools checkout}")
    test "$(git -C "$tools" rev-parse HEAD)" = a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd
    test -z "$(git -C "$tools" status --porcelain --untracked-files=no)"
    mkdir "$work"
    cd "$work"
    mkdir evidence chip chip/tt
    git -C "$repo" cat-file -e "$basis^{commit}"
    python3 -B "$lab/stage.py" "$work/index" --variant e1 | tee evidence/stage.txt
    test "$(git -C index write-tree --prefix=src/)" = "$source_id"
    # The layout and checks come from one exact revision of main. Copy only
    # frozen Verilog and its generated header over those inputs.
    git -C "$repo" archive "$basis" | tar -x -C chip
    cmp index/info.yaml chip/info.yaml
    git -C index ls-files 'src/*.v' 'src/*.vh' | LC_ALL=C sort >evidence/files
    git -C "$repo" ls-tree -r --name-only "$basis" src | grep -E '\.vh?$' | LC_ALL=C sort | cmp evidence/files -
    test -s evidence/files
    while read -r file; do cp "index/$file" "chip/$file"; done <evidence/files
    (cd index && xargs sha256sum <../evidence/files) >evidence/frozen.sha256
    git -C "$tools" archive HEAD | tar -x -C chip/tt
    printf '%s\n' "$basis" >evidence/flow-revision
    printf '%s\n' e1 >evidence/variant.txt
    install_kit
    cd chip
    sha256sum -c ../evidence/frozen.sha256
    test ! -e verif/layout/strength_setup.py
    test ! -e librelane_plugin_groups.py
    ./tt/tt_tool.py --create-user-config --pdk "$pdk"
    python3 -B "$here/inputs.py" .
    cp src/config_merged.json ../evidence/
    sha256sum src/*.v src/*.vh src/config*.json src/*.py src/*.tcl librelane_plugin_*.py \
        flow/{sram_check.tcl,check_power_grid.tcl,trim_macro_lef.py} verif/layout/*.{py,tcl} >../evidence/source.sha256
    for map in verif/layout/*.supply.json; do
        mem=$(basename "$map" .supply.json)
        dir="$PDK_ROOT/$pdk/libs.ref/sg13cmos5l_sram"
        python3 -B verif/layout/macro_supply.py map --verify "$dir/lef/$mem.lef" "$dir/gds/$mem.gds" "$map" | tee -a ../evidence/map.log
    done
    if [[ "$1" == restore ]]; then exit 0; fi
    python3 -B -m pytest -q verif/layout
    if ! docker image inspect "$image_id" >/dev/null 2>&1; then docker pull "$image"; fi
    docker image inspect --format '{{.Id}}' "$image_id" | tee ../evidence/image.txt
    test "$(cat ../evidence/image.txt)" = "$image_id"
    docker run --rm --network none "$image_id" python3 -c '
from importlib.resources import files
from librelane import __version__
import yaml
kit = yaml.safe_load(files("librelane").joinpath("pdk_hashes.yaml").read_text())["ihp-sg13"]
print(__version__, kit)
' | tee ../evidence/selection.txt
    test "$(cat ../evidence/selection.txt)" = "3.1.0rc1 $kit"
    ;;
  build)
    cd "$work/chip"
    test "$(cat ../evidence/selection.txt)" = "3.1.0rc1 $kit"
    test "$(cat ../evidence/image.txt)" = "$image_id"
    test "$(cat ../evidence/flow-revision)" = "$basis"
    test ! -e verif/layout/strength_setup.py
    sha256sum -c ../evidence/source.sha256 --quiet
    sha256sum -c ../evidence/frozen.sha256 --quiet
    mkdir -p runs
    mkdir runs/wokwi
    date -u +%FT%TZ >../evidence/start
    rc=0
    docker run --rm --network none -v "$PDK_ROOT:$PDK_ROOT:ro" -v "$PWD:$PWD" -w "$PWD" \
        "$image_id" python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk "$pdk" \
        --run-tag wokwi --force-run-dir runs/wokwi --hide-progress-bar -j 4 src/config_merged.json \
        >flow.log 2>&1 || rc=$?
    date -u +%FT%TZ >../evidence/end
    echo "$rc" >../evidence/exit.code
    tail -50 flow.log
    exit "$rc"
    ;;
  *) echo 'Unknown comparison operation' >&2; exit 2 ;;
esac
