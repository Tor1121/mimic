#!/usr/bin/env bash
# Build the unmodified decoder library and a matching CLI in a private
# prefix. libsigrokdecode 0.5.3 lacks OUTPUT_LOGIC, used by two expanders.
# Debian/Ubuntu build dependencies in the replay job of verify.yaml.
set -eu
source "$(dirname "${BASH_SOURCE[0]}")/retry_download.sh"
dest=${1:?give a new directory for the decoder build}
mkdir "$dest"
cd "$dest"
prefix=$PWD
export PKG_CONFIG_PATH="$prefix/lib/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"
export LD_LIBRARY_PATH="$prefix/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

build() (
    git init -q "$1"
    cd "$1"
    retry_download git fetch -q --depth=1 "https://github.com/sigrokproject/$1.git" "$2"
    git checkout -q --detach FETCH_HEAD
    test "$(git rev-parse HEAD)" = "$2"
    ./autogen.sh
    ./configure --prefix="$prefix" --libdir="$prefix/lib"
    make -j2
    make install
)

build libsigrokdecode 71f451443029322d57376214c330b518efd84f88
build sigrok-cli f44dd91347e7ac797cefc23162b9fcf0b7329f1f
"$prefix/bin/sigrok-cli" --version
