#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Resolve the full config and construct the two DRT objects without executing them.
# Expects a prepared copy in the named directory and the original kit.
set -euo pipefail
lab=$(realpath "$(dirname "$0")")
source "$lab/toolchain.sh"
target=$(realpath "$1")
cd "$target/chip"
export PDK_ROOT="$target/pdks/$pdk_ref"
if [[ ! -e "$PDK_ROOT" ]]; then
    mkdir -p "$(dirname "$PDK_ROOT")"
    bash "$lab/install_pdk.sh" "$PDK_ROOT"
fi
check_dev4 ../evidence
test ! -e runs
docker run --rm --network none -v "$PDK_ROOT:$PDK_ROOT:ro" -v "$PWD:$PWD" -w "$PWD" \
    -v "$lab:/reader:ro" "$image_id" python3 -B /reader/resolve_probe.py "$PDK_ROOT"
test ! -e runs
sha256sum -c ../evidence/source.sha256 --quiet
python3 -B -m pytest -q verif/layout
