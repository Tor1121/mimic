#!/usr/bin/env bash
# Publish a report from a running `explore` job to the ci/explore-status
# branch, where it can be read while the job is still going:
#
#   flow/explore_publish.sh <case name> <report file>
#
# Needs GITHUB_TOKEN with contents: write. Pushes made with that token do not
# start workflows. Parallel jobs race on the branch, hence the retry loop.
set -u
NAME="$1"; REPORT="$2"
BRANCH=ci/explore-status
URL="https://x-access-token:${GITHUB_TOKEN}@github.com/${GITHUB_REPOSITORY}.git"
DIR="$(mktemp -d)"
for attempt in 1 2 3 4 5 6; do
    rm -rf "$DIR"
    if ! git clone -q --depth 1 --branch "$BRANCH" "$URL" "$DIR" 2>/dev/null; then
        git init -q "$DIR"
        git -C "$DIR" checkout -q --orphan "$BRANCH"
        git -C "$DIR" remote add origin "$URL"
    fi
    mkdir -p "$DIR/$GITHUB_RUN_ID"
    cp "$REPORT" "$DIR/$GITHUB_RUN_ID/$NAME.txt"
    git -C "$DIR" add -A
    git -C "$DIR" -c user.name="explore" -c user.email="explore@users.noreply.github.com" \
        commit -q -m "$GITHUB_RUN_ID $NAME" || exit 0
    if git -C "$DIR" push -q origin "$BRANCH" 2>/dev/null; then
        exit 0
    fi
    sleep $((RANDOM % 7 + 2))
done
echo "could not publish the report" >&2
exit 0
