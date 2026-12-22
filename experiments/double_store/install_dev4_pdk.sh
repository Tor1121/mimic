#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
here=$(realpath "$(dirname "$0")")
ref=89d42ee6d2fd9b50b86a1aada6fee6673c3e6008
dest="${1:?parent directory}/$ref"
mkdir "$dest"
cd "$dest"
while read -r sha file; do
    curl -fsSL --retry 3 "https://github.com/fossi-foundation/ciel-releases/releases/download/ihp-sg13-$ref/$file" -o "$file"
    echo "$sha  $file" | sha256sum -c -
    tar xf "$file"
done < "$here/dev4-pdk.sha256"
test -s ihp-sg13cmos5l/libs.tech/librelane/config.tcl
