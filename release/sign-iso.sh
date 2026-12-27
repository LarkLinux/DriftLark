#!/bin/bash
set -euo pipefail
if [[ $# != 2 ]]; then
    echo "Usage: $0 BUILD_DIRECTORY SIGNING_FINGERPRINT" >&2
    exit 2
fi
directory=$1
signer=$2
[[ $signer =~ ^[[:xdigit:]]{40}$ || $signer =~ ^[[:xdigit:]]{64}$ ]]
cd -- "$directory"
sha256sum --check --strict SHA256SUMS
gpg --local-user "$signer" --armor --detach-sign --output SHA256SUMS.asc SHA256SUMS
