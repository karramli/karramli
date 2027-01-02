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
# Exact display names deleted permanently (similar channels are kept).
DELETED_PERMANENT = {
    'البحرين الرياضية 2', 'إن آر تي سبورت', 'الشارقة الرياضية',
    'الكويت الرياضية', 'الكويت الرياضية بلص', 'رياضات تقليدية',
    'رياضات عامة', 'رياضات منوعة', 'رياضات نسائية', 'MUTV',
    'Eurosport 1', 'Eurosport 2', 'Premier Sports 1',
    'CBS Sports Golazo Network', 'الكويت الرياضية بلس', 'القناة 8', 'القناة الثانية المغربية','الاتحاد','الأولى',
    'مستقبل العراق', 'سامراء', 'Al Arabiya Programs', 'Wedotv Amor', 'JimJam MEA', 'Minika Cocuk', 'Minika Go', 'Pooya TV', 'Pooya TV Plus', 'Yalduti', 'Yalduti Songs', 'Yoyo', 'ZooMoo', 'Beautyz', 'SL 1', 'SL 2', 'Rudaw TV', 'Sky News Arabia Vertical', '5Gold', '5Live', '5Plus', '5Sport', '5Sport 4K', '5Stars', 'Persiana Fight',
    # «جديد» numbered channels deleted permanently (original numbers kept for the rest):
    'FOMO', 'Junior', 'Logi', 'Pele', 'Med Muzik', 'Music IL', 'RJTV', 'T2 TV',
    'News of the World', 'FreeTV Series Global', 'Persiana Series', 'Savri Maranan',
    'Viva Telenovelas', '5Max', 'One 2', 'Tivibu Spor', 'Varzesh TV', 'Arutz HaTeva',
    'Bric ve Satranc TV', 'Channel 16', 'Economy Channel', 'One Doco', 'One Edge', 'CNBC Europe', 'Mahabad TV', 'Now 14', 'A News', 'Alalam News Channel Syria', 'NewsWorld', 'Racer Network',
        'wedotv Big Stories','Palestinetv','Now 90s00s','Qwest TV','WION',
}
CHAR_MAP = str.maketrans({'أ':'ا','إ':'ا','آ':'ا','ة':'ه','ى':'ي','ؤ':'و','ئ':'ي','ـ':''})
DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹','01234567890123456789')

def normalize(name):
    name = re.sub(r'^\s*\d+\.\s+', '', name)  ; name = name.replace('عمّان','amman-tv').replace('عُمان','oman-tv'); name = 'amman-tv' if name.strip() == 'عمان' else name; n = unicodedata.normalize('NFKD', name)
    n = ''.join(c for c in n if not unicodedata.combining(c))  # strip diacritics (عمّان/عُمان)
    n = n.translate(CHAR_MAP).translate(DIGITS).lower()
    n = re.sub(r'\s*[\(\[][^\(\)\[\]]*[\)\]]\s*$','', n)  # quality/status suffix
    n = re.sub(r'\b(1080p|720p|576p|480p|360p|hd|sd|fhd|4k)\b',' ', n)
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
    headers = {'User-Agent': opts.get('http-user-agent','Mozilla/5.0')}
    if opts.get('http-referrer'): headers['Referer'] = opts['http-referrer']
    safe = urllib.parse.quote(url, safe=":/?&=#%+@!*'()+,;[]-._~")
    ctx = ssl._create_unverified_context()
    try:
        req = urllib.request.Request(safe, headers=headers)
        with urllib.request.urlopen(req, timeout=10, context=ctx) as r:
            ctype = (r.headers.get('Content-Type') or '').lower(); body = r.read(1024)
            if r.status == 200 and (b'#EXTM3U' in body[:512] or any(t in ctype for t in ('mpegurl','video','audio','dash','octet'))):
                return 100, 'working'
            return 20, f'http-{r.status}'
    except urllib.error.HTTPError as ex:
        return (40, 'forbidden/geo') if ex.code == 403 else (5, f'http-{ex.code}')
    except Exception as ex:
        return 0, type(ex).__name__

def score(entry, probe_score):
    head, url = entry[0], url_of(entry)
    res = max([int(x) for x in re.findall(r'(\d{3,4})p', head.lower())] or [0])
    return (probe_score, url.lower().startswith('https://'), 'tvg-logo="http' in head,
            bool(re.search(r'tvg-id="[^"]+"', head)),
            any(x.startswith('#EXTVLCOPT:http-referrer') for x in entry), res)

def main():
    header, entries = parse(PATH.read_text(encoding='utf-8', errors='replace'))
    apply_permanent(entries)
    _deleted_norm = {normalize(x) for x in DELETED_PERMANENT} | {normalize('الجزيرة مباشر 10')}; deleted = [e for e in entries if name_of(e) in DELETED_PERMANENT or normalize(name_of(e)) in _deleted_norm]
    if deleted: print('DELETED_PERMANENT:', len(deleted), [name_of(e) for e in deleted])
    deleted_ids = {id(e) for e in deleted}
    entries = [e for e in entries if id(e) not in deleted_ids]
    groups = defaultdict(list)
    for i, e in enumerate(entries): groups[normalize(name_of(e))].append(i)
    dup_groups = {k: v for k, v in groups.items() if len(v) > 1}
    print(f'{PATH}: {len(entries)} entries, {len(dup_groups)} duplicate names')
    probe_idx = [i for v in dup_groups.values() for i in v]
    results = {}
    if probe_idx:
        with ThreadPoolExecutor(max_workers=24) as ex:
            for i, res in zip(probe_idx, ex.map(lambda i: probe(entries[i]), probe_idx)):
                results[i] = res
    kept_idx, removed = set(), []
    for key, idxs in groups.items():
        if len(idxs) == 1:
            kept_idx.add(idxs[0]); continue
        best = max(idxs, key=lambda i: (score(entries[i], results[i][0]), -i))
        kept_idx.add(best)
        for i in idxs:
            if i != best:
                removed.append((name_of(entries[i]), url_of(entries[i]), results[i][1],
                                name_of(entries[best]), url_of(entries[best]), results[best][1]))
    for name, url, why, kname, kurl, kwhy in sorted(removed):
        print(f'REMOVED {name!r} [{why}] {url}  (kept {kname!r} [{kwhy}] {kurl})')
    kept_entries = [entries[i] for i in sorted(kept_idx)]
    # Sort every category alphabetically ascending; 'جديد' stays in its original numeric order.
    def group_of(e):
        m = re.search(r'group-title="([^"]*)"', e[0]); return m.group(1) if m else ''
    categories = []
    for e in kept_entries:
        if group_of(e) not in categories: categories.append(group_of(e))
    sorted_entries = []
    for cat in categories:
        items = [e for e in kept_entries if group_of(e) == cat]
        if cat == 'جديد':
            items.sort(key=lambda e: (int(m.group(1)) if (m := re.match(r' *([0-9]+)[.]', name_of(e))) else 9999, normalize(name_of(e))))
        else:
            items.sort(key=lambda e: (normalize(name_of(e)), name_of(e).casefold()))
        sorted_entries.extend(items)
    kept_entries = sorted_entries
    names = [normalize(name_of(e)) for e in kept_entries]
    dups = [n for n, c in Counter(names).items() if c > 1]
    assert not dups, f'duplicates remain: {dups}'
    assert not [name_of(e) for e in kept_entries if name_of(e) in DELETED_PERMANENT], 'deleted-permanent channel remains'
    out = (header or ['#EXTM3U']) + [line for e in kept_entries for line in e]
    PATH.write_text('\n'.join(out) + '\n', encoding='utf-8')
    print(f'wrote {len(kept_entries)} entries to {PATH} (removed {len(removed)} duplicates, {len(deleted)} deleted-permanent)')


    
DELETED_PERMANENT |= {'Zagros 24', 'Zagros24', 'zagros 24', 'zagros24', 'أخبار سي إن إن 18', 'أخبار سي ان ان 18', 'CNN News 18','الرسالة','الرساله','الشارقة 2','الشارقه 2','الشارقة ٢','قطر القرآن الكريم','قطر القران الكريم','القرآن','القران','القرءان'}
# Permanent display renames (exact names only; similar channels are kept).
display_renames = {'الأردن الرياضية': 'الرياضية الأردنية', 'البحرين الرياضية': 'الرياضية البحرينية', 'العراقية الرياضية': 'الرياضية العراقية', 'المغربية الرياضية': 'الرياضية المغربية', 'عمان الرياضية': 'الرياضية العمانية', 'عُمان الرياضية': 'الرياضية العمانية', 'إم بي سي أكشن': 'أم بي سي حركة', 'Golf Channel': 'الغولف الرياضية','سي جي تي إن عربي': 'عربي سي جي تي إن','مكة':'مكة المكرمة','مكه':'مكة المكرمة',
    'nbn': 'إن بي إن', 'NBN': 'إن بي إن',
    'الإخبارية': 'الإخبارية السعودية', 'الحدث': 'العربية الحدث',
    'العراقية الإخبارية': 'الإخبارية العراقية',
    'آر تي عربي': 'عربي آر تي', 'تي آر تي عربي': 'عربي تي آر تي',
    'دويتشة فيلا عربية': 'عربي دويتشة فيلا', 'بي بي سي عربي': 'عربي بي بي سي',
    'فرانس 24 عربي': 'عربي فرانس 24', 'آي 24 عربي': 'عربي آي 24', 'البحرين الرياضية 1': 'البحرين الرياضية', 'فوكس الرياضية 1': 'فوكس الرياضية', 'فوكس الرياضي 1': 'فوكس الرياضية', 'رياضات التنس': 'التنس الرياضية', 'رياضات القوة': 'القوة الرياضية',
}
# Permanent category moves (exact names only; e.g. إل بي سي الدولية stays in دراما).
GROUP_OVERRIDES = {'عربي سي جي تي إن': 'وثائقي', 'مكان 33': 'عامة','أو تي في': 'عامة', 'او تي في': 'عامة', 'إل بي سي': 'عامة', 'ال بي سي': 'عامة', 'كيو بي سي': 'أعمال'}
# Channels moved out of numbered 'جديد': old exact name (numbered or not) -> (new name, single category).
# 'أم بي سي مصر 1/2' are distinct from existing 'إم بي سي مصر' and 'إم بي سي مصر دراما'; keep all, never merge.
MOVED_RENAMED = {     '1. Bloomberg TV +': ('بلومبيرج أعمال', 'أعمال'), 'Bloomberg TV +': ('بلومبيرج أعمال', 'أعمال'),     '2. Bloomberg TV EMEA Live Event': ('بلومبيرج أحداث مباشرة', 'أعمال'), 'Bloomberg TV EMEA Live Event': ('بلومبيرج أحداث مباشرة', 'أعمال'),     '6. CNA Originals': ('سي إن إي الأصول', 'أعمال'), 'CNA Originals': ('سي إن إي الأصول', 'أعمال'),     '7. Love The Planet': ('أحب الكوكب', 'وثائقي'), 'Love The Planet': ('أحب الكوكب', 'وثائقي'),     '70. Racer Select': ('السباق المختار', 'رياضي'), 'Racer Select': ('السباق المختار', 'رياضي'),
    '11. MBC 1 Egypt': ('أم بي سي مصر 1', 'دراما'), 'MBC 1 Egypt': ('أم بي سي مصر 1', 'دراما'),
    '12. MBC Masr 2': ('أم بي سي مصر 2', 'دراما'), 'MBC Masr 2': ('أم بي سي مصر 2', 'دراما'),
    '26. Nick Jr. Arabia': ('عربي نك جونيور', 'أطفال'), 'Nick Jr. Arabia': ('عربي نك جونيور', 'أطفال'),
    '27. Nickelodeon Arabia': ('عربي نيكولوديان', 'أطفال'), 'Nickelodeon Arabia': ('عربي نيكولوديان', 'أطفال'),
    '28. Nicktoons Arabia': ('عربي نكتون', 'أطفال'), 'Nicktoons Arabia': ('عربي نكتون', 'أطفال'),
    '37. Superyacht TV': ('يخوت النخبة', 'رياضي'), 'Superyacht TV': ('يخوت النخبة', 'رياضي'),
    '64. FIFA+ Women': ('فيفا بلس نسائية', 'رياضي'), 'FIFA+ Women': ('فيفا بلس نسائية', 'رياضي'),
    '65. Glory Kickboxing Poland': ('كيك بوكسنج المجد', 'رياضي'), 'Glory Kickboxing Poland': ('كيك بوكسنج المجد', 'رياضي'),
    '68. RACER International': ('المسابق العالمي', 'رياضي'), 'RACER International': ('المسابق العالمي', 'رياضي'),
    '73. W-Sport': ('رياضة نسائية', 'رياضي'), 'W-Sport': ('رياضة نسائية', 'رياضي'),
    '5. CGTN Documentary': ('وثائقي الصين', 'وثائقي'), 'CGTN Documentary': ('وثائقي الصين', 'وثائقي'),
    '4. NHK World-Japan HD': ('اليابان عن قرب', 'وثائقي'), 'NHK World-Japan HD': ('اليابان عن قرب', 'وثائقي'), 'NHK World-Japan': ('اليابان عن قرب', 'وثائقي'),
    '18. Arirang TV': ('كوريا عن قرب', 'وثائقي'), 'Arirang TV': ('كوريا عن قرب', 'وثائقي'),
    '16. Radio Albalad TV': ('إذاعة البلد', 'راديو'), 'Radio Albalad TV': ('إذاعة البلد', 'راديو'),
    '10. Discovery Channel Middle East & Africa': ('إكتشف الشرق الأوسط وأفريقيا', 'وثائقي'), 'Discovery Channel Middle East & Africa': ('إكتشف الشرق الأوسط وأفريقيا', 'وثائقي'),
}
display_renames.update({old: new for old, (new, _cat) in MOVED_RENAMED.items()})
GROUP_OVERRIDES.update({new: cat for new, cat in MOVED_RENAMED.values()})
def apply_permanent(entries):
    for e in entries:
        name = name_of(e)
        if name in display_renames:
            e[0] = e[0].rpartition(',')[0].replace('"' + name + '"', '"' + display_renames[name] + '"') + ',' + display_renames[name]
            name = display_renames[name]
        if name in GROUP_OVERRIDES:
            e[0] = re.sub(r'group-title="[^"]*"', 'group-title="' + GROUP_OVERRIDES[name] + '"', e[0], count=1)

# Permanent naming rule: بلص -> بلس in every display name (user request).
# Permanent logo override: MBC Masr (tvg-id MBCMasr.eg) official MBC logo;
# the iptv-org/imgur logo did not render. Rotana stream overrides stay empty
# until a legitimate working replacement is verified live (see probe log).
LOGO_OVERRIDES = {'MBCMasr.eg': 'https://mbc-lite-strapi-s3-backup.s3.us-east-1.amazonaws.com/svg_mbc_egypt_9f7d59dcbe.svg'}
STREAM_OVERRIDES = {'الكويت الثقافية': 'https://kwtktvata.cdn.mangomolo.com/ktva/smil:tktva.stream.smil/chunklist_b3500000_t64MTA4MHA=.m3u8'}; GROUP_DRAMA = {'إم بي سي 1', 'إم بي سي 4', 'إم بي سي 5', 'إم بي سي العراق', 'إم بي سي مصر'}
_PROBED = False
def _probe_url(label, url, referer=None, depth=0):
    headers = {'User-Agent': 'Mozilla/5.0'}
    if referer: headers['Referer'] = referer
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=15, context=ssl._create_unverified_context()) as r:
            body = r.read(262144); text = body.decode('utf-8', 'replace')
            lines = [x.strip() for x in text.splitlines() if x.strip() and not x.startswith('#')]
            print(f'PROBE {label} status={r.status} type={r.headers.get("Content-Type")} bytes={len(body)} extm3u={"#EXTM3U" in text} media_lines={len(lines)} first={lines[0][:160] if lines else ""}')
            if depth < 2 and '#EXTM3U' in text and lines:
                _probe_url(label + '/next', urllib.parse.urljoin(url, lines[0]), referer, depth + 1)
    except Exception as ex:
        code = getattr(ex, 'code', None)
        print(f'PROBE {label} FAILED status={code} error={type(ex).__name__}: {ex}')
def _probe_channels(entries):
    global _PROBED
    if _PROBED: return
    _PROBED = True
    for e in entries:
        if name_of(e) in ('روتانا دراما', 'روتانا كوميدي', 'مستقبل العراق', 'سامراء', 'مكان 33', 'الفجيرة', 'الكويت الثقافية'):
            _probe_url(name_of(e) + ' no-referer', url_of(e))
            _probe_url(name_of(e) + ' referer-rotana.net', url_of(e), 'https://www.rotana.net/')
    _probe_url('MBCMasr old imgur logo', 'https://i.imgur.com/o2elx0u.png')
    _probe_url('MBCMasr official logo', LOGO_OVERRIDES['MBCMasr.eg'])
_apply_permanent_base = apply_permanent
def apply_permanent(entries):
    _apply_permanent_base(entries)
    for e in entries:
        head, sep, name = e[0].rpartition(',')
        if 'بلص' in name:
            e[0] = head + sep + name.replace('بلص', 'بلس')
            print(f'RENAMED بلص->بلس: {name.strip()} -> {name_of(e)}')
        e[0] = re.sub(r'group-title="[^"]*"', 'group-title="دراما"', e[0], count=1) if name_of(e) in GROUP_DRAMA else e[0]; print(f'GROUP دراما: {name_of(e)}') if name_of(e) in GROUP_DRAMA else None; m = re.search(r'tvg-id="([^"]*)"', e[0])
        logo = LOGO_OVERRIDES.get((m.group(1) if m else '').split('@')[0])
        if logo:
            if 'tvg-logo="' in e[0]:
                e[0] = re.sub(r'tvg-logo="[^"]*"', 'tvg-logo="' + logo + '"', e[0], count=1)
            else:
                e[0] = e[0].replace('#EXTINF:-1', '#EXTINF:-1 tvg-logo="' + logo + '"', 1)
            print(f'LOGO OVERRIDE {name_of(e)} -> {logo}')
        new_url = STREAM_OVERRIDES.get(name_of(e))
        if new_url:
            for i in range(len(e) - 1, 0, -1):
                if not e[i].startswith('#'):
                    print(f'STREAM OVERRIDE {name_of(e)}: {e[i]} -> {new_url}')
                    e[i] = new_url; break
    entries[:] = [e for e in entries if name_of(e) not in ('مكان 33', 'Makan 33') and 'Makan33' not in e[0]];     entries.append(['#EXTINF:-1 tvg-id="Makan33.il" tvg-logo="https://i.imgur.com/RVtQTed.png" group-title="عامة",مكان 33', 'https://kancdn.medonecdn.net/livehls/oil/kancdn-live/live/makan/live.livx/playlist.m3u8']); _probe_channels(entries)

from mideast_wanted import install as _install_mideast_wanted
_install_mideast_wanted(globals())

if __name__ == '__main__':
    main()
