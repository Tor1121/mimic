#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Apply to an already built private copy only.
set -euo pipefail
src="$(dirname "$(realpath "$0")")"
dir="$(realpath "$1")/vpi"
dest="$(realpath -m "$2")"
test ! -e "$dest"
test -s "$dir/system.vpi"
test ! -e "$dir/sys_sdf.original"
python3 -B "$src/prepare.py" "$dir/sys_sdf.c" "$dir/sys_sdf.indexed" --stride 4096
before=$(sha256sum "$dir/system.vpi" | cut -d" " -f1)
mv "$dir/sys_sdf.c" "$dir/sys_sdf.original"
mv "$dir/sys_sdf.indexed" "$dir/sys_sdf.c"
make -C "$dir" -j1 system.vpi
test "$before" != "$(sha256sum "$dir/system.vpi" | cut -d" " -f1)"
cp "$dir/system.vpi" "$dest"
