# Viewer blocklist

A hosts-format list of websites that let people view Instagram and TikTok profiles and stories anonymously.

- `viewers.txt` holds the list, one `0.0.0.0 domain` per line.
- `CHANGELOG.md` records every change, with the date and the reason.
- A daily scheduled task searches for new viewer sites and adds them. It does not remove domains unless asked.

Raw link for computers that download the list:

`https://raw.githubusercontent.com/27rbkg5hrc-dotcom/viewer-blocklist/main/viewers.txt`

## NextDNS (phone)

`.github/workflows/nextdns-sync.yml` runs `nextdns/sync_denylist.py` on GitHub every morning (about 3:37 AM Pacific), whenever `viewers.txt` changes, and on demand from the Actions tab. It adds every site in `viewers.txt` (without the `www.` copies, since a NextDNS entry covers subdomains) to the phone profile's NextDNS denylist. It only adds entries; it never removes or changes any. It needs two repository secrets: `NEXTDNS_API_KEY` and `NEXTDNS_PROFILE_ID`.
