#!/usr/bin/env python3
"""Hourly stream verification.

master.m3u is the permanent full channel list (never deleted from here).
arabtv.m3u (published) is rewritten each run with only channels that are
currently broadcasting; hidden channels stay in master.m3u and reappear
automatically on a later run once their stream works again.
Broadcasting = stream returns a valid playlist/media (200) or 403
(geo/forbidden: server is broadcasting, just region-locked).
Failures are retried once before hiding. Safety: if fewer than half the
channels pass, the previous published list is kept (network outage guard).
"""
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from dedupe_channels import parse, probe, name_of

MASTER, PUBLISHED = Path('master.m3u'), Path('arabtv.m3u')

def check(entry):
    score, status = probe(entry)
    if score < 40:  # retry once before hiding (transient failures)
        score2, status2 = probe(entry)
        if score2 > score:
            score, status = score2, status2
    return score >= 40, status

def main():
    if not MASTER.exists():
        shutil.copyfile(PUBLISHED, MASTER)
        print('BOOTSTRAP master.m3u created from arabtv.m3u')
    header, entries = parse(MASTER.read_text(encoding='utf-8'))
    with ThreadPoolExecutor(max_workers=50) as pool:
        results = list(pool.map(check, entries))
    visible = [e for e, (ok, _) in zip(entries, results) if ok]
    hidden = [(name_of(e), s) for e, (ok, s) in zip(entries, results) if not ok]
    for name, status in hidden:
        print(f'HIDDEN {name} [{status}]')
    print(f'VERIFY master={len(entries)} published={len(visible)} hidden={len(hidden)}')
    if len(visible) < len(entries) / 2:
        print('ABORT fewer than half broadcasting; keeping previous arabtv.m3u')
        return
    PUBLISHED.write_text('\n'.join(header + [l for e in visible for l in e]) + '\n', encoding='utf-8')

if __name__ == '__main__':
    main()
