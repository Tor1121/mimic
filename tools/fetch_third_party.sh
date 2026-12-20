#!/usr/bin/env bash
# Fetch PIO programs written by other people, at pinned commits, into one flat
# directory: tools/fetch_third_party.sh <dir>
#
# They are a second corpus beside pico-examples: the assembler must agree
# with pioasm on them (PIO_EXAMPLES=<dir> pytest sw/tests/test_asm_vs_pioasm.py)
# and the model with rp2040js (verif/oracle/differential.py --examples <dir>).
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/retry_download.sh"
OUT="${1:?usage: fetch_third_party.sh <dir>}"
TMP="$(mktemp -d)"
mkdir -p "$OUT"
fetch() {   # <owner/repo> <commit>
    local name; name="$(basename "$1")"
    git init -q "$TMP/$name"
    retry_download git -C "$TMP/$name" fetch -q --depth 1 "https://github.com/$1.git" "$2"
    git -C "$TMP/$name" checkout -q FETCH_HEAD
    while IFS= read -r f; do
        cp "$f" "$OUT/${name}__$(basename "$f")"
    done < <(find "$TMP/$name" -name '*.pio')
}
fetch raspberrypi/debugprobe      262f9625d75a2bad8d76cc228ee5e21ca3a64d3a   # SWD probe, baud detection
fetch sekigon-gonnoc/Pico-PIO-USB c55e698a5c2ebd8265668bf8ea9561a087ae9935   # USB transmit and receive
fetch raspberrypi/pico-extras     52fd7a786ce47c989afeaee67e0c6aebee56ed2d   # I2S, PWM audio, S/PDIF, SD card, video
# pico_scanvideo_dbi/control.pio is rejected by pioasm itself
rm -f "$OUT/pico-extras__control.pio"
rm -rf "$TMP"
ls "$OUT"
