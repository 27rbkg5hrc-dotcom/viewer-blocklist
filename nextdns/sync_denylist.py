#!/usr/bin/env python3
"""Add every site in viewers.txt to a NextDNS profile's denylist.

Runs on GitHub Actions (see .github/workflows/nextdns-sync.yml).
It only ADDS entries. It never removes or changes existing denylist entries.

Needs two repository secrets:
  NEXTDNS_API_KEY     - from the bottom of https://my.nextdns.io/account
  NEXTDNS_PROFILE_ID  - the phone profile's ID (6 characters, shown in the
                        profile's Setup tab and in its web address)

Run with --dry-run to print what would be added without calling NextDNS.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

LIST_FILE = os.path.join(os.path.dirname(__file__), "..", "viewers.txt")
API = "https://api.nextdns.io/profiles/{profile}/denylist"

# Never sent to NextDNS, even if they appear in viewers.txt (same list as the Mac script).
PROTECTED = re.compile(
    r"(^|\.)(apple\.com|icloud\.com|google\.com|googleapis\.com|gstatic\.com|youtube\.com|"
    r"microsoft\.com|live\.com|office\.com|outlook\.com|github\.com|githubusercontent\.com|"
    r"nextdns\.io|uw\.edu|washington\.edu|instructure\.com|amazon\.com|cloudflare\.com|"
    r"strava\.com)$"
)
LINE = re.compile(r"^0\.0\.0\.0 ([a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+)$")
MIN_DOMAINS = 10      # if fewer valid sites than this, assume the list is broken and stop
MAX_ADDS_PER_RUN = 2000
PAUSE = 0.35          # seconds between requests


def read_list():
    domains = set()
    with open(LIST_FILE, encoding="utf-8") as f:
        for raw in f:
            m = LINE.match(raw.strip().replace("\r", ""))
            if not m:
                continue
            d = m.group(1)
            if d.startswith("www."):
                d = d[4:]  # a NextDNS entry for example.com also blocks www.example.com
            if PROTECTED.search(d):
                print(f"Skipped (protected): {d}")
                continue
            domains.add(d)
    # Drop subdomains whose parent site is also listed (the parent entry already covers them).
    def covered(d, pool):
        parts = d.split(".")
        return any(".".join(parts[i:]) in pool for i in range(1, len(parts) - 1))
    return sorted(d for d in domains if not covered(d, domains))


def call(method, url, key, body=None):
    data = json.dumps(body).encode() if body is not None else None
    for attempt in range(6):
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("X-Api-Key", key)
        req.add_header("Accept", "application/json")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                text = r.read().decode() or "{}"
                return r.status, json.loads(text)
        except urllib.error.HTTPError as e:
            text = e.read().decode(errors="replace")
            if e.code == 429 or e.code >= 500:
                try:
                    wait = max(int(e.headers.get("Retry-After", "0")), 5 * (attempt + 1))
                except ValueError:
                    wait = 5 * (attempt + 1)
                print(f"  NextDNS said {e.code}, waiting {wait}s and retrying")
                time.sleep(wait)
                continue
            return e.code, {"raw": text}
        except urllib.error.URLError as e:
            wait = 5 * (attempt + 1)
            print(f"  Connection problem ({e.reason}), waiting {wait}s and retrying")
            time.sleep(wait)
    return 0, {"raw": "gave up after retries"}


def current_denylist(key, profile):
    have, cursor = set(), None
    while True:
        url = API.format(profile=profile) + (f"?cursor={cursor}" if cursor else "")
        status, body = call("GET", url, key)
        if status != 200:
            sys.exit(f"Could not read the NextDNS denylist (HTTP {status}): {body}. "
                     "Check the NEXTDNS_API_KEY and NEXTDNS_PROFILE_ID secrets.")
        for item in body.get("data", []):
            if item.get("id"):
                have.add(item["id"].lower())
        cursor = (body.get("meta") or {}).get("pagination", {}).get("cursor")
        if not cursor:
            return have


def main():
    dry = "--dry-run" in sys.argv
    wanted = read_list()
    print(f"viewers.txt: {len(wanted)} sites to block")
    if len(wanted) < MIN_DOMAINS:
        sys.exit(f"Only {len(wanted)} valid sites in viewers.txt - list looks broken, changing nothing.")

    if dry:
        print("Dry run: would make sure these are in the denylist:")
        print("\n".join(wanted))
        return

    key = os.environ.get("NEXTDNS_API_KEY", "").strip()
    profile = os.environ.get("NEXTDNS_PROFILE_ID", "").strip()
    if not key or not profile:
        sys.exit("Missing NEXTDNS_API_KEY or NEXTDNS_PROFILE_ID. Add them under the repository's "
                 "Settings > Secrets and variables > Actions.")

    have = current_denylist(key, profile)
    print(f"NextDNS denylist already has {len(have)} entries")
    missing = [d for d in wanted if d not in have]
    if not missing:
        print("Nothing new to add.")
        return
    if len(missing) > MAX_ADDS_PER_RUN:
        print(f"{len(missing)} to add; adding the first {MAX_ADDS_PER_RUN} this run.")
        missing = missing[:MAX_ADDS_PER_RUN]

    added, failed = [], []
    start = time.time()
    for n, d in enumerate(missing, 1):
        if time.time() - start > 20 * 60:
            print(f"Stopping after 20 minutes to stay under GitHub's time limit; "
                  f"{len(missing) - n + 1} sites are left for the next run.")
            break
        status, body = call("POST", API.format(profile=profile), key, {"id": d, "active": True})
        if 200 <= status < 300 and not body.get("errors"):
            added.append(d)
            print(f"[{n}/{len(missing)}] added {d}")
        else:
            failed.append(f"{d} (HTTP {status}: {body})")
            print(f"[{n}/{len(missing)}] FAILED {d} (HTTP {status})")
            if status == 0:
                print("NextDNS keeps refusing requests; stopping. The next run continues from here.")
                break
        time.sleep(PAUSE)

    print(f"\nAdded {len(added)} sites to the NextDNS denylist:")
    for d in added:
        print(f"  {d}")
    if failed:
        print(f"\n{len(failed)} could not be added:")
        for f in failed:
            print(f"  {f}")
        sys.exit(1)


if __name__ == "__main__":
    main()
