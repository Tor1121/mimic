#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Run in a staged tree in a new GitHub runner. Same pins as its software job.
set -eo pipefail
source tools/retry_download.sh
checkout_pico() {
    git clone --depth 1 --branch "$1" --filter=blob:none --sparse "https://github.com/raspberrypi/$2" . &&
        git sparse-checkout set "$3"
}
retry_download checkout_once "$HOME/pico-sdk" checkout_pico 2.3.1 pico-sdk tools/pioasm
retry_download checkout_once "$HOME/pico-examples" checkout_pico sdk-2.3.1 pico-examples pio
cmake -S "$HOME/pico-sdk/tools/pioasm" -B "$HOME/pioasm" -DPIOASM_VERSION_STRING=ref
cmake --build "$HOME/pioasm" -j4
tools/fetch_third_party.sh "$HOME/third"
{
    echo "PIOASM=$HOME/pioasm/pioasm"
    echo "PIO_EXAMPLES=$HOME/pico-examples/pio"
    echo "PIO_THIRD_PARTY=$HOME/third"
} >>"${GITHUB_ENV:?}"
