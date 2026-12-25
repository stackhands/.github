#!/usr/bin/env bash
# Waits until a public address serves the manual of a commit.
#
#   live.sh ADDRESS COMMIT [SECONDS]
#
# The build writes the commit into source-revision.txt of the site. A host needs some time after
# an upload, so the file is asked for again, for five minutes unless SECONDS says otherwise.
set -euo pipefail

address=${1%/}
commit=$2
end=$((SECONDS + ${3:-300}))

while :; do
  served=$(curl --silent --location --max-time 20 \
    --user-agent "stackhands-docs (https://github.com/stackhands/.github)" \
    "$address/source-revision.txt" | tr -d '[:space:]' || true)
  if [ "$served" = "$commit" ]; then
    echo "$address serves the manual of $commit."
    exit 0
  fi
  if [ "$SECONDS" -ge "$end" ]; then
    break
  fi
  sleep 10
done
echo "::error::$address does not serve the manual of $commit. Its source-revision.txt says: ${served:0:80}"
exit 1
