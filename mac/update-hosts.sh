#!/bin/bash
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== Update started: $(date) ==="
cd /usr/local/hosts-blocklist || exit 1
git checkout -q -- . && git pull -q

# --- Instagram/TikTok viewer-site list from GitHub ---
VIEWERS_URL="https://raw.githubusercontent.com/27rbkg5hrc-dotcom/viewer-blocklist/main/viewers.txt"
PROTECTED='(^|\.)(apple\.com|icloud\.com|google\.com|googleapis\.com|gstatic\.com|youtube\.com|microsoft\.com|live\.com|office\.com|outlook\.com|github\.com|githubusercontent\.com|nextdns\.io|uw\.edu|washington\.edu|instructure\.com|amazon\.com|cloudflare\.com|strava\.com)$'

# First run only: keep a copy of your own list as myhosts.mine
[ -f myhosts.mine ] || cp myhosts myhosts.mine

if curl -fsSL --max-time 60 "$VIEWERS_URL" -o viewers.download; then
  tr -d '\r' < viewers.download \
    | grep -E '^0\.0\.0\.0 [a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$' \
    | awk '{print $2}' | grep -vE "$PROTECTED" | sort -u | head -n 5000 \
    | sed 's/^/0.0.0.0 /' > viewers.filtered.new
  COUNT=$(wc -l < viewers.filtered.new | tr -d ' ')
  if [ "$COUNT" -ge 10 ]; then
    mv viewers.filtered.new viewers.filtered
    echo "Viewer list: $COUNT domains accepted"
  else
    rm -f viewers.filtered.new
    echo "Viewer list: only $COUNT valid lines, kept previous list"
  fi
else
  echo "Viewer list: download failed, kept previous list"
fi
touch viewers.filtered
cat myhosts.mine viewers.filtered > myhosts

.venv/bin/python updateHostsFile.py --auto --replace --backup --extensions porn --flush-dns-cache
echo "=== Update finished: $(date) ==="
