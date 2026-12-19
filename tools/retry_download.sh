# Source this file from Bash. Retry only the transfer, never a build or check.
retry_download() {
    local retry
    for retry in 1 2 3; do
        "$@" && return 0
        echo "Download failed. Retrying in 5 seconds ($retry/3)." >&2
        sleep 5
    done
    "$@"
}

# A partial clone can fail while fetching blobs during sparse checkout.
# Run the whole checkout in a fresh directory on each attempt.
checkout_once() (
    local dest=$1 tmp
    shift
    tmp=$(mktemp -d "$dest.XXXXXX") || exit 1
    trap 'rm -rf -- "$tmp"' EXIT
    (cd "$tmp" && "$@") && mv -T "$tmp" "$dest"
)
