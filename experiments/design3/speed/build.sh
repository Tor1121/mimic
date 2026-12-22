#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Build a second SDF lookup module in a disposable private tree. No installation.
set -euo pipefail
src="$(dirname "$(realpath "$0")")"
work="$(realpath -m "$1")"
mkdir "$work"
cd "$work"
id=c7530dbcc186de2f21eacde14fd28061b885924c
if test "$#" -eq 2; then
    archive="$2"  # An absolute path to the cached source archive
else
    archive=source.tgz
    curl -fSL --retry 3 "https://codeload.github.com/steveicarus/iverilog/tar.gz/$id" -o "$archive"
fi
echo "323acb25d721492c9be6b945d863dfd925bfc29c0f2ba218ac09b09bd629925b  $archive" |sha256sum -c -
mkdir build
tar -xf "$archive" --strip-components=1 -C build
(
    cd build
    autoconf -f
    ./configure --prefix="$work/prefix" CFLAGS=-O2 CXXFLAGS=-O2
    make -C vpi -j1 system.vpi
)
cp build/vpi/system.vpi control.vpi
bash "$src/index.sh" "$work/build" "$work/indexed.vpi"
sha256sum control.vpi indexed.vpi
