#!/bin/sh
set -eu
cd "$(dirname "$0")/../../.."
work=$(mktemp -d)
python3 verif/formal/e1/prove_outputs.py .
python3 verif/formal/e1/progress.py . "$work/pages"
python3 verif/formal/e1/properties.py . "$work/issue"
python3 verif/formal/e1/schedule.py "$work/schedule"
