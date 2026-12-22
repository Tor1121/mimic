#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Run in a new workspace following one download of the originating workflow's files.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
variant=${1:?circuit}
density=${2:?requested density}
suite=${3:?suite}
tools=${4:?support checkout}
base=${5:?path prefix of unpacked archives}
PREPARE_ONLY=1 bash "$here/build.sh" trial "$tools" "$density" "$variant"
args=()
if [[ -d "$base-paths" ]]; then args+=(--paths "$base-paths"); fi
if [[ -d "$base-capture" ]]; then args+=(--capture "$base-capture"); fi
if [[ "$suite" == reserve || "$suite" == physical ]]; then
    id=sha256:262e41929dc9146ea00a05c6131d33195e2e52416b29c0867fd1114bbc926190
    image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
    if [[ $variant == two-dev4 ]]; then source "$here/../../two_crc/dev4/toolchain.sh"; verify_dev4_pdk; fi
    if ! docker image inspect "$id" >/dev/null 2>&1; then docker pull "$image"; fi
    test "$(docker image inspect --format '{{.Id}}' "$id")" = "$id"
fi
if [[ "$suite" == reserve ]]; then
    if [[ "$variant" == b1 && ! -d "$base-paths" ]]; then
        # The first trial retained the six paths inside its report ZIP.
        args+=(--paths "$base-reports")
    else
        test -d "$base-paths"
    fi
    if [[ "$variant" == c2 || "$variant" == fair || "$variant" == b1 ]]; then
        bash "$here/headers.sh" trial "$base-reports" "$base-database" "$base-physical"
    fi
fi
python3 -B "$here/restore.py" trial "$base-reports" "$base-physical" \
    --database "$base-database" "${args[@]}"
