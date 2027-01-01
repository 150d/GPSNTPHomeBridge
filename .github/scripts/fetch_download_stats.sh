#!/usr/bin/env bash
# Append this week's release download total (all releases combined) to the stats CSV.
# Columns: week,date,downloads,weekly_new
#   downloads  = cumulative total of all assets attached to all releases
#   weekly_new = downloads minus the previous row
# Re-running in the same ISO week replaces that week's row instead of duplicating it.
set -euo pipefail

REPO="${GITHUB_REPOSITORY:-ToledoEM/GPSNTPHomeBridge}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT="${1:-$REPO_ROOT/.github/stats/downloads.csv}"
WEEK="${WEEK:-$(date -u +%G-W%V)}"
DATE="${DATE:-$(date -u +%Y-%m-%d)}"
HEADER="week,date,downloads,weekly_new"

mkdir -p "$(dirname "$OUT")"

counts="$(gh api --paginate "repos/$REPO/releases" \
    --jq '.[].assets[].download_count')"

if [ -z "$counts" ]; then
    echo "no release download counts collected, refusing to write" >&2
    exit 1
fi

total="$(printf '%s\n' "$counts" | awk '{ s += $1 } END { print s }')"

# Previous rows, minus any already written for this week.
previous=""
if [ -f "$OUT" ]; then
    previous="$(tail -n +2 "$OUT" | awk -F, -v w="$WEEK" '$1 != w')"
fi

last="$(printf '%s\n' "$previous" | awk -F, 'NF { n = $3 } END { print n + 0 }')"
new_row="$WEEK,$DATE,$total,$((total - last))"

{
    echo "$HEADER"
    printf '%s\n%s\n' "$previous" "$new_row" | awk 'NF' | sort -t, -k1,1
} > "$OUT"

echo "wrote $new_row to $OUT"
