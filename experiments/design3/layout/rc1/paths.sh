#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Read the guide paths in a disposable database. Never start track assignment.
set -euo pipefail
mode=${1:?rc1 or release}
lab=$(realpath "$(dirname "$0")/..")
case "$mode" in
    rc1)
        image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
        version=3.1.0rc1
        ;;
    release)
        test -s receipt/rc1/projected.json
        grep -Fxq 'CONNECTED rc1' receipt/rc1/log
        image=ghcr.io/librelane/librelane@sha256:7ef59cbef9f3285e519f94ae394147614e0cdf10c65f0b9635d98be2860e0830
        version=3.1.0
        ;;
    *) exit 2 ;;
esac
out=$PWD/receipt/$mode
mkdir "$out"
docker pull "$image"
id=$(docker image inspect --format '{{.Id}}' "$image")
if [[ "$mode" == rc1 ]]; then
    test "$id" = "$(cat saved/reports/evidence/image.txt)"
fi
echo "$id" | tee "$out/image.txt"
docker run --rm --network none "$id" python3 -c '
from importlib.resources import files
from librelane import __version__
import yaml
kit = yaml.safe_load(files("librelane").joinpath("pdk_hashes.yaml").read_text())["ihp-sg13"]
print(__version__,kit)
' | tee "$out/selection.txt"
test "$(cat "$out/selection.txt")" = "$version e73adb4045731ddec21634146d536380057f6a26"
docker run --rm --network none "$id" openroad -version | tee "$out/version.txt"
grep -Eq '^lln-26\.4\.post5 *$' "$out/version.txt"
input=$(python3 -c 'import json,pathlib; print(pathlib.Path(json.load(open("saved/partial/views.json"))["odb"]["file"]).name)')
db=$PWD/saved/partial/odb/$input
test -f "$db"
hash=ca8773a3fb0799480705f87748bca92741fdbedbd142a02e528c633b1b28ee45
echo "$hash  $db" | sha256sum -c -
mounts=(--rm --network none --read-only --tmpfs /tmp -e PYTHONDONTWRITEBYTECODE=1
    -v "$lab:/lab:ro" -v "$db:/saved.odb:ro" -v "$PWD/preserved:/preserved:ro"
    -v "$PWD/obstacle.py:/obstacle.py:ro" -v "$out:/out" -w /out)
inspect_paths() {
    docker run "${mounts[@]}" "$id" openroad -exit -no_splash -threads 5 -python \
        /lab/rc1/projection.py "$1" "$2" /out
}
if [[ "$mode" == rc1 ]]; then
    inspect_paths /saved.odb rc1 2>&1 | tee "$out/log"
    grep -Fxq 'CONNECTED rc1' "$out/log"
else
    # Use the release's own command-line reader and output writer twice.
    # The second pass checks repeatability, not an incremental reroute.
    scratch=$PWD/temporary-views
    mkdir -p "$scratch/probe" "$scratch/final"
    mounts+=(-v "$scratch:/views")
    path=$(docker run --rm --network none "$id" python3 -c 'from librelane.common import get_script_dir; print(get_script_dir()+"/odbpy")')
    plan_copy() {
        docker run "${mounts[@]}" -e PYTHONPATH="$path" "$id" openroad -exit -no_splash -threads 5 -python \
            /preserved/obstacle.py --output-odb "/views/$1/planned.odb" "$2" 2>&1 | tee "$out/$1.log"
        cp "$scratch/$1/guide-audit.json" "$out/$1.json"
    }
    plan_copy probe /saved.odb
    grep -Fq 'Moved 2 short links' "$out/probe.log"
    cmp receipt/rc1/guide-audit.json "$out/probe.json"
    inspect_paths /views/probe/planned.odb probe 2>&1 | tee "$out/read-probe.log"
    grep -q '^PROJECTION INPUT probe ' "$out/read-probe.log"
    plan_copy final /views/probe/planned.odb
    grep -Fq 'Moved 0 short links' "$out/final.log"
    inspect_paths /views/final/planned.odb final 2>&1 | tee "$out/log"
    grep -Fxq 'CONNECTED final' "$out/log"
    cmp receipt/rc1/projected.json "$out/projected.json"
fi
echo "$hash  $db" | sha256sum -c -
for code in DRT-0157 DRT-0178 DRT-0179; do grep -F "$code" "$out/log"; done
grep -Eq 'DRT-0157.*Number of guides: +514836$' "$out/log"
if grep -Eq '\[ERROR |Traceback|DRT-0218|DRT-0245' "$out/log"; then exit 1; fi
