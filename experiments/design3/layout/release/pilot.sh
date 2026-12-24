#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# One 3.1.0 build from the same main revision and the exact frozen E1 circuit.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
lab=$(dirname "$here")
work=$(realpath -m "${2:?work directory}")
kit=e73adb4045731ddec21634146d536380057f6a26
image=ghcr.io/librelane/librelane@sha256:7ef59cbef9f3285e519f94ae394147614e0cdf10c65f0b9635d98be2860e0830
export PDK_ROOT="$work/pdks/$kit" PYTHONDONTWRITEBYTECODE=1
case "${1:?prepare, build or restore}" in
    prepare|restore)
        # Restore only. This prepares the same files as before the first
        # layout, with the shared kit. It runs neither tool image.
        bash "$lab/rc1/pilot.sh" restore "$work" "${3:?tools checkout}"
        if [[ "$1" == restore ]]; then
            python3 -B "$here/prepare.py" "$work"
            exit 0
        fi
        saved=$(realpath "${4:?original reports and partial views}")
        python3 -B "$here/prepare.py" "$work" "$saved/reports/evidence"
        cd "$work/chip"
        sha256sum -c ../evidence/source.sha256 --quiet
        sha256sum -c ../evidence/frozen.sha256 --quiet
        python3 -B -m pytest -q verif/layout
        docker pull "$image"
        id=$(docker image inspect --format '{{.Id}}' "$image")
        echo "$id" | tee ../evidence/image.txt
        docker run --rm --network none "$id" python3 -c '
from importlib.resources import files
from librelane import __version__
import yaml
kit = yaml.safe_load(files("librelane").joinpath("pdk_hashes.yaml").read_text())["ihp-sg13"]
print(__version__,kit)
' | tee ../evidence/selection.txt
        test "$(cat ../evidence/selection.txt)" = "3.1.0 $kit"
        docker run --rm --network none "$id" openroad -version | tee ../evidence/openroad.txt
        grep -Eq '^lln-26\.4\.post5 *$' ../evidence/openroad.txt
        mkdir "$work/rehearsal"
        db=$(realpath "$saved"/partial/odb/*.odb)
        test ! -e runs
        docker run --rm --network none -v "$PDK_ROOT:$PDK_ROOT:ro" -v "$PWD:$PWD" -w "$PWD" \
            -v "$lab:/lab:ro" -v "$db:/saved.odb:ro" -v "$work/rehearsal:/rehearsal" \
            "$id" python3 -B /lab/release/resolve.py "$PDK_ROOT" /saved.odb /rehearsal \
            2>&1 | tee ../evidence/rehearsal.log
        grep -q '^RELEASE SETTINGS ' ../evidence/rehearsal.log
        grep -q '^RELEASE GUIDE guides-final ' ../evidence/rehearsal.log
        grep -Fq 'Moved 2 short links' ../rehearsal/guides-probe/*.log
        grep -Fq 'Moved 0 short links' ../rehearsal/guides-final/*.log
        test ! -e runs
        sha256sum -c ../evidence/source.sha256 --quiet
        sha256sum -c ../evidence/frozen.sha256 --quiet
        ;;
    build)
        cd "$work/chip"
        test "$(cat ../evidence/selection.txt)" = "3.1.0 $kit"
        test "$(cat ../evidence/image.txt)" = "$(docker image inspect --format '{{.Id}}' "$image")"
        test "$(cat ../evidence/flow-revision)" = b28388b3b1e3d49fcabc32c83ba64a982abfddc4
        test ! -e verif/layout/strength_setup.py
        sha256sum -c ../evidence/source.sha256 --quiet
        sha256sum -c ../evidence/frozen.sha256 --quiet
        grep -q '^RELEASE GUIDE guides-final ' ../evidence/rehearsal.log
        mkdir -p runs
        mkdir runs/wokwi
        date -u +%FT%TZ >../evidence/start
        rc=0
        docker run --rm --network none -v "$PDK_ROOT:$PDK_ROOT:ro" -v "$PWD:$PWD" -w "$PWD" \
            "$image" python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
            --run-tag wokwi --force-run-dir runs/wokwi --hide-progress-bar -j 4 src/config_merged.json \
            >flow.log 2>&1 || rc=$?
        date -u +%FT%TZ >../evidence/end
        echo "$rc" >../evidence/exit.code
        tail -55 flow.log
        exit "$rc"
        ;;
    *) exit 2 ;;
esac
