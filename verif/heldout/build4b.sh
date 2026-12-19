#!/bin/sh
# In a fresh scratch directory with capture4.c. No system package changes.
set -eu
revision=2e9e2c8e726df4ef5687d39b83d4f797cc44b574
git init -q dsview
git -C dsview fetch -q --depth=1 https://github.com/DreamSourceLab/DSView.git "$revision"
git -C dsview checkout -q --detach "$revision"
test "$(git -C dsview rev-parse HEAD)" = "$revision"
test -z "$(git -C dsview status --porcelain)"
d="$PWD/dsview/libsigrokdecode4DSL"

# The Debian 13 worker has the GLib runtime, but may lack the headers.
if pkg-config --exists glib-2.0; then
    includes=$(pkg-config --cflags glib-2.0)
else
    curl -fsSL 'https://deb.debian.org/debian/pool/main/g/glib2.0/libgio-2.0-dev_2.84.4-3~deb13u5_amd64.deb' -o headers.deb
    echo 'a9bbd748ddd40a08b336e8d6b1755e698957ac640d081ddc4c330b716c6b89c3  headers.deb' | sha256sum -c -
    dpkg-deb -x headers.deb headers
    includes="-Iheaders/usr/include/glib-2.0 -Iheaders/usr/lib/x86_64-linux-gnu/glib-2.0/include"
fi
cc -std=gnu11 $includes -I"$d" -I"$d/../common" $(python3-config --includes) \
    "$d"/*.c "$d/../common/log/xlog.c" capture4.c -o capture4 \
    -l:libglib-2.0.so.0 $(python3-config --embed --ldflags) \
    -Wl,-rpath,"$(python3-config --prefix)/lib"
