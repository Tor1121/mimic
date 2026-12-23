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
router=$(python3 -B "$here/grt_profile.py" reports "$base-reports")
PREPARE_ONLY=1 bash "$here/build.sh" trial "$tools" "$density" "$variant" original "$router"
readarray -t profiles < <(find "$base-reports" -type f -name toolchain.json)
test "${#profiles[@]}" = 1
cmp trial/evidence/toolchain.json "${profiles[0]}"
args=()
if [[ -d "$base-paths" ]]; then args+=(--paths "$base-paths"); fi
if [[ -d "$base-capture" ]]; then args+=(--capture "$base-capture"); fi
if [[ "$suite" == reserve || "$suite" == physical || ( "$suite" == timed-* && ! -d "$base-delays" ) ]]; then
    source "$here/toolchain.sh"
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
