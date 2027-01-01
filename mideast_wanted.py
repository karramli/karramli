# Permanent user additions from iptv-org mideast (2027-01-01).
# dedupe_channels.py installs this on every run (daily update + hourly
# verify), so neither rebuild can drop these channels. Stream URL,
# tvg-logo and tvg-id are kept exactly as in mideast.m3u; only the display
# name is cleaned of quality tags. All 56 remaining are currently placed under the
# single category CURRENT_GROUP; the MIDEAST_WANTED keys keep each
# channel's intended Arabic category so they can be moved there later
# (set CURRENT_GROUP to None and use the key as the group to do that).
# Alalam News Channel Syria is included on the user's explicit request,
# overriding its former permanent exclusion.
import re
import urllib.request

MIDEAST_URL = 'https://iptv-org.github.io/iptv/regions/mideast.m3u'
CURRENT_GROUP = 'جديد'
MIDEAST_WANTED = {
    'أعمال': ['Bloomberg TV +', 'Bloomberg TV EMEA Live Event', 'CNBC Europe'],
    'ثقافي': ['NHK World-Japan HD'],
    'وثائقي': ['CGTN Documentary', 'CNA Originals', 'Love The Planet', 'wedotv Big Stories (1080p)'],
    'عامة': ['Discovery Channel Middle East & Africa', 'MBC 1 Egypt (1080p)', 'MBC Masr 2 (1080p)', 'Mahabad TV (576p)', 'Now 14 (1080p)', 'Palestinetv (720p)', 'Radio Albalad TV (720p)', 'Superyacht TV (1080p)', 'Arutz HaTeva', 'Bric ve Satranc TV', 'Channel 16', 'Economy Channel', 'One Doco', 'One Edge'],
    'أخبار': ['Arirang TV (1080p)', 'A News (1080p)', 'Alalam News Channel Syria (1080p)', 'News of the World (720p)', 'NewsWorld (1080p)', 'WION (1080p)'],
    'أطفال': ['Disney Channel EMEA (576p)', 'FOMO', 'Junior (720p)', 'Logi', 'Nick Jr. Arabia (1080p)', 'Nickelodeon Arabia (1080i)', 'Nicktoons Arabia (1080i)', 'Pele'],

    'موسيقى': ['Med Muzik (1080p)', 'Music IL (720p)', 'Now 90s00s (1080p)', 'Qwest TV (1080p)', 'RJTV (1080p)', 'T2 TV'],
    'دراما': ['FreeTV Series Global', 'Persiana Series', 'Savri Maranan', 'Viva Telenovelas (1080p)'],
    'رياضي': ['5Max (1080p)', 'FIFA+ Women (720p)', 'Glory Kickboxing Poland (720p)', 'One 2 (1080p)', 'RACER International (1080p)', 'Racer Network (1080p)', 'Racer Select (1080p)', 'Tivibu Spor (1080p)', 'Varzesh TV ()', 'W-Sport'],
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
    group = CURRENT_GROUP or intended_group; clean = _display(clean, group)
    extinf = re.sub(r'\s*tvg-name="[^"]*"', '', cands[0][0])
    if 'group-title="' in extinf:
        extinf = re.sub(r'group-title="[^"]*"', 'group-title="' + group + '"', extinf, count=1)
        extinf = extinf.rpartition(',')[0] + ',' + clean
    else:
        extinf = extinf.rpartition(',')[0] + ' group-title="' + group + '",' + clean
    new_entry = [extinf] + list(cands[0][1:])
    src_tvg = attr(extinf, 'tvg-id')
    wanted_names = {clean.lower(), _unnumbered(clean).lower(), src_name.lower()}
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


# Display numbering while the remaining 56 channels sit under CURRENT_GROUP:
# _NEW_NUM keeps each channel's ORIGINAL number ('1. Bloomberg TV +'); deleted numbers stay vacant, no renumbering.
# The number is display-only; the intended Arabic category in
# MIDEAST_WANTED above is unchanged, and setting CURRENT_GROUP to None
# (moving each channel to its category) removes the number.
NEW_ORDER = [
    'Bloomberg TV +', 'Bloomberg TV EMEA Live Event', 'CNBC Europe',
    'NHK World-Japan HD', 'CGTN Documentary', 'CNA Originals',
    'Love The Planet', 'wedotv Big Stories', 
    'Discovery Channel Middle East & Africa', 'MBC 1 Egypt', 'MBC Masr 2',
    'Mahabad TV', 'Now 14', 'Palestinetv', 'Radio Albalad TV',
    'Arirang TV', 'Disney Channel EMEA', 'FOMO',
    'Junior', 'Logi', 
    'Nick Jr. Arabia', 'Nickelodeon Arabia', 'Nicktoons Arabia', 'Pele',
    
    'Superyacht TV', 'Med Muzik',
    'Music IL', 'Now 90s00s', 'Qwest TV', 'RJTV', 'T2 TV', 'A News',
    'Alalam News Channel Syria', 'News of the World', 'NewsWorld',
    'WION',
    'FreeTV Series Global', 'Persiana Series', 'Savri Maranan',
    'Viva Telenovelas', '5Max', 
    'FIFA+ Women', 'Glory Kickboxing Poland',
    'One 2', 'RACER International', 'Racer Network',
    'Racer Select', 'Tivibu Spor', 'Varzesh TV', 'W-Sport',
    'Arutz HaTeva', 'Bric ve Satranc TV', 'Channel 16',
    'Economy Channel', 'One Doco', 'One Edge',
]
_NEW_NUM = {'Bloomberg TV +': 1, 'Bloomberg TV EMEA Live Event': 2, 'CNBC Europe': 3, 'NHK World-Japan HD': 4, 'CGTN Documentary': 5, 'CNA Originals': 6, 'Love The Planet': 7, 'wedotv Big Stories': 8, 'Discovery Channel Middle East & Africa': 10, 'MBC 1 Egypt': 11, 'MBC Masr 2': 12, 'Mahabad TV': 13, 'Now 14': 14, 'Palestinetv': 15, 'Radio Albalad TV': 16, 'Arirang TV': 18, 'Disney Channel EMEA': 19, 'FOMO': 20, 'Junior': 22, 'Logi': 23, 'Nick Jr. Arabia': 26, 'Nickelodeon Arabia': 27, 'Nicktoons Arabia': 28, 'Pele': 29, 'Superyacht TV': 37, 'Med Muzik': 40, 'Music IL': 41, 'Now 90s00s': 42, 'Qwest TV': 43, 'RJTV': 44, 'T2 TV': 45, 'A News': 46, 'Alalam News Channel Syria': 47, 'News of the World': 48, 'NewsWorld': 49, 'WION': 52, 'FreeTV Series Global': 53, 'Persiana Series': 54, 'Savri Maranan': 55, 'Viva Telenovelas': 56, '5Max': 59, 'FIFA+ Women': 64, 'Glory Kickboxing Poland': 65, 'One 2': 66, 'RACER International': 68, 'Racer Network': 69, 'Racer Select': 70, 'Tivibu Spor': 71, 'Varzesh TV': 72, 'W-Sport': 73, 'Arutz HaTeva': 74, 'Bric ve Satranc TV': 75, 'Channel 16': 76, 'Economy Channel': 77, 'One Doco': 78, 'One Edge': 79}
_NUM_PREFIX = re.compile(r'^\d+\.\s+')


def _unnumbered(name):
    # Strip our display number, but only for the 56 remaining numbered channels, so
    # numbered and unnumbered copies are recognised as the same channel.
    stripped = _NUM_PREFIX.sub('', name.strip())
    return stripped if stripped in _NEW_NUM else name.strip()


def _display(clean, group):
    if group == CURRENT_GROUP and clean in _NEW_NUM:
        return f'{_NEW_NUM[clean]}. {clean}'
    return clean


def _renumber_existing(entries, name_of):
    # (Re)apply numbering to entries already under CURRENT_GROUP and sort
    # that category by number, keeping its slots in the overall list.
    # Also used when the upstream fetch fails, so numbering never lapses.
    if not CURRENT_GROUP:
        return
    def group_of(entry):
        m = re.search(r'group-title="([^"]*)"', entry[0])
        return m.group(1) if m else ''
    for e in entries:
        clean = _unnumbered(name_of(e))
        if group_of(e) == CURRENT_GROUP and clean in _NEW_NUM:
            e[0] = e[0].rpartition(',')[0] + ',' + _display(clean, CURRENT_GROUP)
    positions = [i for i, e in enumerate(entries) if group_of(e) == CURRENT_GROUP]
    ordered = sorted((entries[i] for i in positions),
                     key=lambda e: _NEW_NUM.get(_unnumbered(name_of(e)), len(NEW_ORDER) + 1))
    for i, e in zip(positions, ordered):
        entries[i] = e


def _norm_key(name):
    # Fallback matching: ignore quality tags, case, punctuation, accents
    # and '&'/'and' so e.g. 'MBC 1 Egypt (1080p)' finds 'MBC 1 Egypt'.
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
        # Strip display numbering before base normalize.
        
        
            
        return base_normalize(_unnumbered(name))

    def apply_permanent(entries):
        base_apply(entries)
        try:
            req = urllib.request.Request(MIDEAST_URL, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=30) as resp:
                text = resp.read().decode('utf-8', 'replace')
        except Exception as ex:
            print(f'MIDEAST_WANTED fetch failed, keeping existing: {type(ex).__name__}: {ex}'); _renumber_existing(entries, name_of)
            return entries
        _, src_entries = parse(text)
        by_name = {}
        for e in src_entries:
            by_name.setdefault(name_of(e), []).append(e)
        by_norm = {}; [by_norm.setdefault(_norm_key(name_of(e)), []).append(e) for e in src_entries]; added, already, missing = [], [], []
        for intended_group, names in MIDEAST_WANTED.items():
            for src_name in names:
                _add_one(entries, by_name, by_norm, name_of, attr, intended_group, src_name, added, already, missing)
        _renumber_existing(entries, name_of); print(f'MIDEAST_WANTED group={CURRENT_GROUP} added={len(added)} already={len(already)} missing={len(missing)}')
        print('MIDEAST_WANTED added: ' + ' | '.join(added))
        print('MIDEAST_WANTED already: ' + ' | '.join(already))
        print('MIDEAST_WANTED missing: ' + ' | '.join(missing))
        return entries

    ns['normalize'] = normalize
    ns['apply_permanent'] = apply_permanent
