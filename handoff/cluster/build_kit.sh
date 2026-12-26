#!/usr/bin/env bash
# Run on the Mac:  bash handoff/cluster/build_kit.sh <commit or branch> <output.zip>
# Uses git, shasum and zip only (no Python). Packs COMMITTED code; uncommitted files are left out.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(git -C "$HERE" rev-parse --show-toplevel)"
REF="${1:?give a commit or branch}"
OUT="${2:?give the output zip path}"
[ ! -e "$OUT" ] || { echo "STOPPED: $OUT exists already" >&2; exit 1; }
COMMIT="$(git -C "$REPO" rev-parse --verify "$REF^{commit}")"
TMP="$(mktemp -d)"
KIT="$TMP/skin-triage-cluster-kit"
mkdir "$KIT"
cp "$HERE"/{start.sh,env_job.sh,tests_job.sh,collect.sh,README.md} "$KIT/"
# A throwaway clone gives the bundle one named branch at exactly this commit, and leaves this repository unchanged.
git clone -q --no-checkout "$REPO" "$TMP/clone"
git -C "$TMP/clone" fetch -q "$REPO" "$COMMIT"
git -C "$TMP/clone" checkout -q -B handoff "$COMMIT"
git -C "$TMP/clone" bundle create -q "$KIT/repo.bundle" HEAD handoff
echo "$COMMIT" > "$KIT/COMMIT"
(cd "$KIT" && shasum -a 256 start.sh env_job.sh tests_job.sh collect.sh README.md repo.bundle COMMIT > SHA256SUMS)
(cd "$TMP" && zip -qr kit.zip skin-triage-cluster-kit)
mv "$TMP/kit.zip" "$OUT"
echo "Built $OUT for commit $COMMIT"
