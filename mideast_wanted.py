# Permanent user additions from iptv-org mideast (2027-01-01).
# dedupe_channels.py installs this on every run (daily update + hourly
# verify), so neither rebuild can drop these channels. Stream URL,
# tvg-logo and tvg-id are kept exactly as in mideast.m3u; only the display
# name is cleaned of quality tags. All 79 are currently placed under the
# single category CURRENT_GROUP; the MIDEAST_WANTED keys keep each
# channel's intended Arabic category so they can be moved there later
# (set CURRENT_GROUP to None and use the key as the group to do that).
# Rudaw TV and Alalam News Channel Syria are included on the user's
# explicit request, overriding their former permanent exclusion.
import re
import urllib.request

MIDEAST_URL = 'https://iptv-org.github.io/iptv/regions/mideast.m3u'
CURRENT_GROUP = 'جديد'
MIDEAST_WANTED = {
    'أعمال': ['Bloomberg TV +', 'Bloomberg TV EMEA Live Event', 'CNBC Europe'],
    'ثقافي': ['NHK World-Japan HD'],
    'وثائقي': ['CGTN Documentary', 'CNA Originals', 'Love The Planet', 'wedotv Big Stories (1080p)', 'Al Arabiya Programs (1280p)'],
    'عامة': ['Discovery Channel Middle East & Africa', 'MBC 1 Egypt (1080p)', 'MBC Masr 2 (1080p)', 'Mahabad TV (576p)', 'Now 14 (1080p)', 'Palestinetv (720p)', 'Radio Albalad TV (720p)', 'Wedotv Amor (1080p)', 'Beautyz', 'Superyacht TV (1080p)', 'Arutz HaTeva', 'Bric ve Satranc TV', 'Channel 16', 'Economy Channel', 'One Doco', 'One Edge'],
    'أخبار': ['Arirang TV (1080p)', 'A News (1080p)', 'Alalam News Channel Syria (1080p)', 'News of the World (720p)', 'NewsWorld (1080p)', 'Rudaw TV (1080p)', 'Sky News Arabia Vertical (1080p)', 'WION (1080p)'],
    'أطفال': ['Disney Channel EMEA (576p)', 'FOMO', 'JimJam MEA', 'Junior (720p)', 'Logi', 'Minika Cocuk (720p)', 'Minika Go (720p)', 'Nick Jr. Arabia (1080p)', 'Nickelodeon Arabia (1080i)', 'Nicktoons Arabia (1080i)', 'Pele', 'Pooya TV (1080p)', 'Pooya TV Plus (576p)', 'Yalduti', 'Yalduti Songs', 'Yoyo', 'ZooMoo (1080p)'],
    'أفلام': ['SL 1', 'SL 2'],
    'موسيقى': ['Med Muzik (1080p)', 'Music IL (720p)', 'Now 90s00s (1080p)', 'Qwest TV (1080p)', 'RJTV (1080p)', 'T2 TV'],
    'دراما': ['FreeTV Series Global', 'Persiana Series', 'Savri Maranan', 'Viva Telenovelas (1080p)'],
    'رياضي': ['5Gold (1080p)', '5Live (1080p)', '5Max (1080p)', '5Plus (1080p)', '5Sport', '5Sport 4K (1080p)', '5Stars (1080p)', 'FIFA+ Women (720p)', 'Glory Kickboxing Poland (720p)', 'One 2 (1080p)', 'Persiana Fight', 'RACER International (1080p)', 'Racer Network (1080p)', 'Racer Select (1080p)', 'Tivibu Spor (1080p)', 'Varzesh TV ()', 'W-Sport'],
}


def _clean(name):
    return re.sub(r'(?:\s*(?:\([^)]*\)|\[[^\]]*\]))+\s*$', '', name).strip()


def _add_one(entries, by_name, by_norm, name_of, attr, intended_group, src_name, added, already, missing):
    cands = by_name.get(src_name) or by_norm.get(_norm_key(src_name)) or []
    if not cands or len(cands[0]) < 2:
        missing.append(src_name)
        return
    if len(cands) > 1:
        print(f'MIDEAST_WANTED duplicate source name x{len(cands)}, using first: {src_name}')
    clean = _clean(src_name)
    group = CURRENT_GROUP or intended_group
    extinf = re.sub(r'\s*tvg-name="[^"]*"', '', cands[0][0])
    if 'group-title="' in extinf:
        extinf = re.sub(r'group-title="[^"]*"', 'group-title="' + group + '"', extinf, count=1)
        extinf = extinf.rpartition(',')[0] + ',' + clean
    else:
        extinf = extinf.rpartition(',')[0] + ' group-title="' + group + '",' + clean
    new_entry = [extinf] + list(cands[0][1:])
    src_tvg = attr(extinf, 'tvg-id')
    wanted_names = {clean.lower(), src_name.lower()}
    match = [i for i, e in enumerate(entries)
             if (src_tvg and attr(e[0], 'tvg-id') == src_tvg)
             or name_of(e).strip().lower() in wanted_names]
    if match:
        already.append(clean + ' (existing: ' + name_of(entries[match[0]]) + ')')
        entries[match[0]] = new_entry
        for i in reversed(match[1:]):
            del entries[i]
    else:
        entries.append(new_entry)
        added.append(clean)


def _norm_key(name):
    # Fallback matching: ignore quality tags, case, punctuation, accents
    # and '&'/'and' so e.g. 'Wedotv Amor (1080p)' finds 'wedotv Amor'.
    import unicodedata
    s = unicodedata.normalize('NFKD', _clean(name).lower().replace('&', ' and '))
    s = s.encode('ascii', 'ignore').decode('ascii')
    s = re.sub(r'\b(?:hd|sd|fhd|uhd|and)\b', '', s)
    return re.sub(r'[^0-9a-z]+', '', s)


def _attr(extinf, key):
    m = re.search(key + r'="([^"]*)"', extinf)
    return m.group(1) if m else ''


def install(ns):
    base_apply = ns['apply_permanent']
    base_normalize = ns['normalize']
    parse = ns['parse']
    name_of = ns['name_of']
    attr = _attr

    def normalize(name):
        # Keep 5Sport and 5Sport 4K distinct: base normalize strips the
        # 4K token and would merge these two wanted channels into one.
        if name.strip().lower() == '5sport 4k':
            return '5sport 4k'
        return base_normalize(name)

    def apply_permanent(entries):
        base_apply(entries)
        try:
            req = urllib.request.Request(MIDEAST_URL, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=30) as resp:
                text = resp.read().decode('utf-8', 'replace')
        except Exception as ex:
            print(f'MIDEAST_WANTED fetch failed, keeping existing: {type(ex).__name__}: {ex}')
            return entries
        _, src_entries = parse(text)
        by_name = {}
        for e in src_entries:
            by_name.setdefault(name_of(e), []).append(e)
        by_norm = {}; [by_norm.setdefault(_norm_key(name_of(e)), []).append(e) for e in src_entries]; added, already, missing = [], [], []
        for intended_group, names in MIDEAST_WANTED.items():
            for src_name in names:
                _add_one(entries, by_name, by_norm, name_of, attr, intended_group, src_name, added, already, missing)
        print(f'MIDEAST_WANTED group={CURRENT_GROUP} added={len(added)} already={len(already)} missing={len(missing)}')
        print('MIDEAST_WANTED added: ' + ' | '.join(added))
        print('MIDEAST_WANTED already: ' + ' | '.join(already))
        print('MIDEAST_WANTED missing: ' + ' | '.join(missing))
        return entries

    ns['normalize'] = normalize
    ns['apply_permanent'] = apply_permanent
