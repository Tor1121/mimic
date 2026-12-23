#!/usr/bin/env bash
set -euo pipefail
sudo apt-get update
sudo apt-get install -y micropython sigrok-cli tcl autoconf automake libtool pkg-config \
    libglib2.0-dev libsigrok-dev python3-dev
pip install pytest==8.4.2
tools/setup_device_decoders.sh "$RUNNER_TEMP/judge"
tools/fetch_third_party.sh "$RUNNER_TEMP/third"
source tools/retry_download.sh
checkout_pico() {
    git clone --depth 1 --branch "$1" --filter=blob:none --sparse "https://github.com/raspberrypi/$2" . &&
        git sparse-checkout set "$3"
}
retry_download checkout_once "$RUNNER_TEMP/sdk" checkout_pico 2.3.1 pico-sdk tools/pioasm
retry_download checkout_once "$RUNNER_TEMP/examples" checkout_pico sdk-2.3.1 pico-examples pio
cmake -S "$RUNNER_TEMP/sdk/tools/pioasm" -B "$RUNNER_TEMP/asm" -DPIOASM_VERSION_STRING=ref
cmake --build "$RUNNER_TEMP/asm" -j4
{
    echo "PIOASM=$RUNNER_TEMP/asm/pioasm"
    echo "PIO_EXAMPLES=$RUNNER_TEMP/examples/pio"
    echo "PIO_THIRD_PARTY=$RUNNER_TEMP/third"
} >> "$GITHUB_ENV"
