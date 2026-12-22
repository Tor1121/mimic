#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -eu
here=$(cd "$(dirname "$0")" && pwd)
lab=$here/../design2
export WIDE=${2:?0 for C2 or 1 for wide}
cd "$1/sw"
export PYTHONPATH="$lab/paired:$lab/paced48:$lab/ethernet48:.:tests:../verif/replay"
python3 -B -m pytest -qs -p recorder "$here/check_capture.py"
