# Replace dead omxx (401) URLs for beIN/OSN/Alkass/AlMamlaka entries in
# arabtv.m3u with public, credential-free alternatives ONLY after live
# verification (HTTP 200 + valid HLS master/variant). The EXTINF line is
# kept verbatim, so name, group-title (category) and tvg-logo are preserved.
# Paid beIN/OSN channels have no legitimate free public stream, so no
# pirated/credential source is used for them; they are reported STILL_DEAD.
import os, re, urllib.parse, urllib.request

UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36'}

def fetch(url, referer=None):
    h = dict(UA)
    if referer: h['Referer'] = referer
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status, r.read(65536).decode('utf-8', 'ignore')

def verified(url, referer=None):
    try:
        st, body = fetch(url, referer)
        if st != 200 or '#EXTM3U' not in body[:200]: return False
        if '#EXT-X-STREAM-INF' in body:  # master: check first variant too
            nxt = [l.strip() for l in body.splitlines() if l.strip() and not l.startswith('#')]
            if not nxt: return False
            st2, b2 = fetch(urllib.parse.urljoin(url, nxt[0]), referer)
            return st2 == 200 and '#EXTM3U' in b2[:200]
        return '#EXTINF' in body or '#EXT-X-TARGETDURATION' in body
    except Exception as e:
        print(f'  candidate failed: {url} ({e})'); return False

def iptv_org_qa():
    out = {}
    try:
        _, txt = fetch('https://raw.githubusercontent.com/iptv-org/iptv/master/streams/qa.m3u')
        lines = txt.splitlines()
        for i, l in enumerate(lines):
            m = re.search(r'tvg-id="([^"]+)"', l)
            if m and i + 1 < len(lines) and lines[i+1].startswith('http'):
                out.setdefault(m.group(1).lower(), []).append(lines[i+1].strip())
    except Exception as e:
        print('iptv-org qa fetch failed:', e)
    return out

def almamlaka_official():
    urls = []
    for page in ('https://almamlakatv.com/ar/live', 'https://almamlakatv.com/'):
        try:
            _, html = fetch(page, 'https://almamlakatv.com/')
            urls += re.findall(r'https?://[^"\'\\ ]+\.m3u8[^"\'\\ ]*', html.replace('\\/', '/'))
        except Exception as e:
            print('almamlakatv fetch failed:', e)
    return list(dict.fromkeys(urls))

QA = iptv_org_qa()
ALK = 'https://www.alkassdigital.net/'
def alk(n, extra=()):
    return ([f'https://liveeu-gcp.alkassdigital.net/alkass{n}-p/main.m3u8']
            + [f'https://liveakgr.alkassdigital.net/hls/live/2097037/{x}/master.m3u8' for x in extra], ALK)
# key: token found in tvg-id / old omxx path -> (candidate urls, referer)
CANDIDATES = {
    'alkassone': alk(1, ('Alkass1mhu',)), 'alkass1': alk(1, ('Alkass1mhu',)),
    'alkasstwo': alk(2, ('Alkass2hef',)), 'alkass2': alk(2, ('Alkass2hef',)),
    'alkassthree': alk(3, ('Alkass3vak',)), 'alkass3': alk(3, ('Alkass3vak',)),
    'alkassfour': alk(4, ('Alkass4cn',)), 'alkass4': alk(4, ('Alkass4cn',)),
    'alkassfive': alk(5, ('Alkass5nnha',)), 'alkass5': alk(5, ('Alkass5nnha',)),
    'alkasssix': alk(6, ('Alkass6Shoof1',)), 'alkass6': alk(6, ('Alkass6Shoof1',)),
    'shoof': (['https://liveeu-gcp.alkassdigital.net/shoof-p/main.m3u8'], ALK),
    'alkassseven': alk(7), 'alkass7': alk(7),
    'alkasseight': alk(8), 'alkass8': alk(8),
    'almamlaka': (almamlaka_official() + [
        'https://bcovlive-a.akamaihd.net/4109c7ba30fd4a44ad9afe917c67a8c8/eu-central-1/6415809151001/playlist.m3u8',
        'https://almamlka-live.ercdn.net/almamlka/almamlka.m3u8'], 'https://almamlakatv.com/'),
    'beinsportsnews': (QA.get('beinsportsnews.qa', []) + [
        'https://bein-mena-xumo.amagi.tv/playlistR1080p.m3u8'], None),
}
# iptv-org (public FTA list) Alkass One as an extra candidate
for k in ('alkassone', 'alkass1'):
    CANDIDATES[k] = (QA.get('alkassone.qa', []) + CANDIDATES[k][0], ALK)

SCOPE = re.compile(r'bein|osn|alkass|almamlaka|shoof', re.I)
lines = open('arabtv.m3u', encoding='utf-8', errors='ignore').read().splitlines()
out, replaced, dead, cache = [], [], [], {}
i = 0
while i < len(lines):
    line = lines[i]
    if line.startswith('#EXTINF'):
        j = i + 1
        while j < len(lines) and lines[j].startswith('#'): j += 1
        url = lines[j].strip() if j < len(lines) else ''
        name = line.rsplit(',', 1)[-1].strip()
        if ('omxx' in url or ('brightcove' in url and 'almamlaka' in line.lower())) and SCOPE.search(line + ' ' + url):  # also refresh AlMamlaka Brightcove token
            hay = re.sub(r'[^a-z0-9]', '', (line + url).lower())
            hit = None
            for key, (urls, ref) in CANDIDATES.items():
                if key in hay:
                    for u in urls:
                        if u not in cache: cache[u] = verified(u, ref)
                        if cache[u]: hit = (u, ref); break
                    if hit: break
            if hit:
                out.append(line)  # EXTINF verbatim: name/category/logo kept
                if hit[1]: out.append(f'#EXTVLCOPT:http-referrer={hit[1]}')
                out.append(hit[0]); replaced.append((name, hit[0]))
                i = j + 1; continue
            dead.append(name)
    out.append(line); i += 1
open('arabtv.m3u', 'w', encoding='utf-8').write('\n'.join(out) + '\n')
report = ['## omxx replacement (verified public streams only)', '', '### REPLACED']
report += [f'- {n} -> {u}' for n, u in replaced] or ['- (none)']
report += ['', '### STILL_DEAD (no verified public alternative; left unchanged)']
report += [f'- {n}' for n in dead] or ['- (none)']
print('\n'.join(report))
if os.environ.get('GITHUB_STEP_SUMMARY'):
    open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8').write('\n'.join(report) + '\n')
