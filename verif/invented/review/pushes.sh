#!/bin/sh
# Repository activity, projected onto the relevant ref, without actor data.
set -eu
gh api 'repos/Tor1121/mimic/activity?ref=invented%2Fdeliveries&per_page=100' \
  --jq '.[] | select(.timestamp <= "2026-12-30T21:11:15Z") | [.id,.timestamp,.ref,.activity_type,.before,.after] | @tsv'
