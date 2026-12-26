#!/bin/sh
# Run in a fresh directory outside Mimic. No external files go into the tree.
set -eu
fetch() {
    git init -q "$1"
    git -C "$1" fetch --depth=1 "https://github.com/merbanan/$1.git" "$2"
    git -C "$1" checkout -q --detach FETCH_HEAD
    test "$(git -C "$1" rev-parse HEAD)" = "$2"
    test -z "$(git -C "$1" status --porcelain)"
}
fetch rtl_433 1b6212f572062397ee0ee0f64eec0309db594db3
fetch rtl_433_tests b10ed32dc7453d1e5b433d57ddda144a541901d5
cmake -S rtl_433 -B build -DENABLE_RTLSDR=OFF -DENABLE_SOAPYSDR=OFF -DENABLE_OPENSSL=OFF
cmake --build build --target rtl_433 -j4
