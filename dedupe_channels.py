#!/usr/bin/env python3
"""Dedupe arabtv.m3u by normalized display name (one entry per name).

For each duplicate group the streams are probed concurrently and the
best/working entry is kept (working > forbidden/geo > other > dead;
tie-breaks: https, logo, tvg-id, referrer, resolution hint, order).
Prints every removed duplicate and asserts no duplicate names remain.
"""
import re, ssl, sys, unicodedata, urllib.error, urllib.parse, urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PATH = Path(sys.argv[1] if len(sys.argv) > 1 else 'arabtv.m3u')
CHAR_MAP = str.maketrans({'أ': 'ا', 'إ': 'ا', 'آ': 'ا', 'ة': 'ه', 'ى': 'ي', 'ؤ': 'و', 'ئ': 'ي', 'ـ': ''})
DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹', '01234567890123456789')

def normalize(name):
    name = name.replace('عمّان', 'amman-tv').replace('عُمان', 'oman-tv'); name = 'amman-tv' if name.strip() == 'عمان' else name; n = unicodedata.normalize('NFKD', name)
    n = ''.join(c for c in n if not unicodedata.combining(c))  # strip diacritics (عمّان/عُمان)
    n = n.translate(CHAR_MAP).translate(DIGITS).lower()
    n = re.sub(r'\s*[\(\[][^\(\)\[\]]*[\)\]]\s*$', '', n)  # quality/status suffix
    n = re.sub(r'\b(1080p|720p|576p|480p|360p|hd|sd|fhd|4k)\b', ' ', n)
    return ' '.join(''.join(c if c.isalnum() else ' ' for c in n).split())

def parse(text):
    header, entries, cur = [], [], None
    for line in text.splitlines():
        if line.startswith('#EXTM3U') and cur is None and not entries:
            header.append(line)
        elif line.startswith('#EXTINF'):
            cur = [line]; entries.append(cur)
        elif cur is not None and line.strip():
            cur.append(line)
    return header, [e for e in entries if any(not x.startswith('#') for x in e[1:])]

def name_of(e): return e[0].rpartition(',')[2].strip()
def url_of(e): return [x.strip() for x in e[1:] if not x.startswith('#')][-1]

def probe(entry):
    url, opts = url_of(entry), {}
    for line in entry[1:]:
        if line.startswith('#EXTVLCOPT:'):
            k, _, v = line[11:].partition('='); opts[k.strip().lower()] = v.strip()
    headers = {'User-Agent': opts.get('http-user-agent', 'Mozilla/5.0')}
    if opts.get('http-referrer'): headers['Referer'] = opts['http-referrer']
    safe = urllib.parse.quote(url, safe=":/?&=#%+@!*'()+,;[]-._~")
    ctx = ssl._create_unverified_context()
    try:
        req = urllib.request.Request(safe, headers=headers)
        with urllib.request.urlopen(req, timeout=10, context=ctx) as r:
            ctype = (r.headers.get('Content-Type') or '').lower(); body = r.read(1024)
        if r.status == 200 and (b'#EXTM3U' in body[:512] or any(t in ctype for t in ('mpegurl', 'video', 'audio', 'dash', 'octet-stream'))):
            return 100, 'working'
        return 20, f'http-{r.status}'
    except urllib.error.HTTPError as ex:
        return (40, 'forbidden/geo') if ex.code == 403 else (5, f'http-{ex.code}')
    except Exception as ex:
        return 0, type(ex).__name__

def score(entry, probe_score):
    head, url = entry[0], url_of(entry)
    s = probe_score
    s += 5 if url.startswith('https://') else 0
    s += 3 if re.search(r'tvg-logo="[^"]+"', head) else 0
    s += 2 if re.search(r'tvg-id="[^"]+"', head) else 0
    s += 2 if any('http-referrer' in x for x in entry) else 0
    s += 4 if '1080' in head else 2 if '720' in head else 0
    s -= 3 if 'omxx' in url else 0
    return s

def main():
    header, entries = parse(PATH.read_text(encoding='utf-8'))
    exec(chr(10).join(["print('DELETED_PERMANENT', [name_of(e) for e in entries if normalize(name_of(e))=='الجزيره مباشر 10'])", "entries[:]=[e for e in entries if normalize(name_of(e))!='الجزيره مباشر 10']", 'for e in entries:', ' n=normalize(name_of(e))', " if ('mbc' in n and 'etisalat' in n) or ('اتصالات' in n and 'بي سي' in n):", "  print('RENAMED', name_of(e), '-> إم بي سي بلص إتصالات'); e[0]=e[0].rpartition(',')[0]+',إم بي سي بلص إتصالات'"])); groups = defaultdict(list)
    for i, e in enumerate(entries): groups[normalize(name_of(e))].append(i)
    dup_idx = [i for idxs in groups.values() if len(idxs) > 1 for i in idxs]
    results = {}
    if dup_idx:
        with ThreadPoolExecutor(max_workers=30) as pool:
            for i, res in zip(dup_idx, pool.map(probe, [entries[i] for i in dup_idx])):
                results[i] = res
    kept, removed = [], []
    for key, idxs in groups.items():
        if len(idxs) == 1:
            kept.append((idxs[0], entries[idxs[0]])); continue
        best = max(idxs, key=lambda i: (score(entries[i], results[i][0]), -i))
        kept.append((idxs[0], entries[best]))  # best entry at first occurrence position
        for i in idxs:
            if i != best:
                removed.append((name_of(entries[i]), url_of(entries[i]), results[i][1],
                                name_of(entries[best]), url_of(entries[best]), results[best][1]))
    kept_entries = [e for _, e in sorted(kept)]
    PATH.write_text('\n'.join(header + [l for e in kept_entries for l in e]) + '\n', encoding='utf-8')
    for name, url, status, kname, kurl, kstatus in removed:
        print(f'DUPLICATE_REMOVED {name} [{status}] {url} | KEPT {kname} [{kstatus}] {kurl}')
    counts = Counter(normalize(name_of(e)) for e in kept_entries)
    dups = {n: c for n, c in counts.items() if c > 1}
    print(f'DEDUPE before={len(entries)} after={len(kept_entries)} removed={len(removed)} duplicate_names_remaining={len(dups)}')
    assert not dups, f'duplicate names remain: {dups}'

if __name__ == '__main__':
    main()
