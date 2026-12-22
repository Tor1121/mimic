#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Expand the technology assets used by the original layout in an empty directory.
set -euo pipefail
lab=$(realpath "$(dirname "$0")")
pdk_ref=e73adb4045731ddec21634146d536380057f6a26
mkdir "${1:?new PDK directory}"
cd "$1"
while read -r sha asset; do
    curl -fsSL --retry 3 --retry-all-errors \
        "https://github.com/fossi-foundation/ciel-releases/releases/download/ihp-sg13-$pdk_ref/$asset" -o "$asset"
    echo "$sha  $asset" | sha256sum -c -
    tar xf "$asset"
done < "$lab/pdk.sha256"
test -s ihp-sg13cmos5l/libs.tech/librelane/config.tcl
