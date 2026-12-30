#!/bin/bash
# Publish a release to everyone who subscribes to the calendar.
#
#   1. scripts/build.py 2027-State-QSO-Parties.ics     (then commit and push it)
#   2. gh release create 2027-2 2027-State-QSO-Parties.ics --title "2027 Calendar (2027-2)" --notes "What changed"
#   3. scripts/publish.sh 2027-2
#
# Steps 1 and 2 don't affect subscribers. Step 3 does: it shows what will change and asks first.
# To undo a bad release, publish the previous one again.
set -euo pipefail

tag=${1:?usage: scripts/publish.sh RELEASE, for example 2027-1}
cd "$(dirname "$0")/.."
feed=docs/qso-parties.ics
page=docs/index.html

[ "$(git branch --show-current)" = main ] || { echo "Switch to the main branch first."; exit 1; }
[ -z "$(git status --porcelain -- docs)" ] || { echo "docs/ has uncommitted changes. Commit or undo them first."; exit 1; }
git pull -q --ff-only

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
gh release download "$tag" --pattern '*.ics' --output "$tmp/release.ics"

# Same events as the release. Only the calendar's name (no year) and a daily refresh hint differ.
perl -pe 's/^X-WR-CALNAME:.*?(\r?\n)/X-WR-CALNAME:State QSO Parties$1REFRESH-INTERVAL;VALUE=DURATION:P1D$1X-PUBLISHED-TTL:P1D$1/' \
  "$tmp/release.ics" > "$tmp/feed.ics"

# One line per session, for comparing.
list() {
  [ -f "$1" ] || return 0
  perl -0777 -ne 's/\r?\n[ \t]//g; while (/BEGIN:VEVENT(.*?)END:VEVENT/sg) { my $e = $1; my %f = $e =~ /^(DTSTART|DTEND|SUMMARY|URL):(.*?)\r?$/mg;
    print join("  ", map { $_ // "" } @f{qw(DTSTART DTEND SUMMARY URL)}), "\n" }' "$1" | sort
}
list "$feed" > "$tmp/old"
list "$tmp/feed.ics" > "$tmp/new"
count=$(wc -l < "$tmp/new" | tr -d ' ')
[ "$count" -gt 0 ] && tail -1 "$tmp/feed.ics" | grep -q '^END:VCALENDAR' || { echo "Release $tag doesn't hold a complete calendar."; exit 1; }

echo "Release $tag has $count sessions. Changes for subscribers (- removed, + added):"
{ diff "$tmp/old" "$tmp/new" || true; } | sed -n 's/^</  -/p; s/^>/  +/p'
read -r -p "Publish $tag to all subscribers? [y/N] " answer || true
[ "$answer" = y ] || { echo "Nothing published."; exit 1; }

cp "$tmp/feed.ics" "$feed"
perl -pi -e "s|(<span id=\"version\">)[^<]*|\${1}$tag|" "$page"
git add "$feed" "$page"
if git diff --cached --quiet -- docs; then echo "$tag is already published."; exit 0; fi
git commit -q -m "Publish $tag" -- docs
git push -q
echo "Published $tag. The web address updates within a few minutes, and phones pick it up on their own schedule."
