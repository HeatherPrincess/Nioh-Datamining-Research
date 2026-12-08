"""Real file names for PC files, taken from the PS4 package (which keeps its folder tree).

  map layouts (archive_03 item placements): PS4 database/placement_item_database_<name>.bin, paired by identical
    content after descrambling (mapfiles/), the rest by position: PC archive_03 is in the same alphabetical order,
    so a PC file between two matched ones takes the PS4 name between them when the counts agree.
  mission scripts (archive_08): PS4 mission/<NAME>/<NAME>.bmud, paired by identical bytes, else by the share of
    function names and strings the two scripts have in common (>= 0.6; most changed scripts score 0.85-1.0).
PC files with no PS4 1.00 counterpart came later (DLC, the Abyss, Twilight, Dojo); the 1.23 update should name them.

usage: python tools/name_from_ps4.py <PS4 base folder> [PS4 update folder ...]   (an update replaces base files)
  e.g. ... D:/ClaudeAiResources/Nioh1_PS4_1.00_Game D:/ClaudeAiResources/Nioh1_PS4_1.23_Update
-> data/ps4_names.csv (kind, pc_file, ps4_name, how)
"""
import csv
import glob
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mudscript import Script

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sha(path, skip=0):
    return hashlib.sha1(open(path, 'rb').read()[skip:]).hexdigest()


def layered(folders, sub):
    """{relative path under sub: full path}; later folders (updates) replace earlier ones (base game)."""
    out = {}
    for root in folders:
        base = os.path.join(root, sub)
        for dp, _, fn in os.walk(base):
            for f in fn:
                out[os.path.relpath(os.path.join(dp, f), base).replace(os.sep, '/')] = os.path.join(dp, f)
    return out


def map_names(ps4):
    pc = {os.path.basename(f)[:5]: sha(f) for f in glob.glob(os.path.join(ROOT, 'mapfiles', '*.bin'))}
    inv = {}
    for k, h in sorted(pc.items()):
        inv.setdefault(h, k)
    db = layered(ps4, 'database')
    names = sorted(f for f in db if f.startswith('placement_item_database_'))
    maps = [r['file'] for r in csv.DictReader(open(os.path.join(ROOT, 'data', 'maps.csv'), encoding='utf-8'))]
    anchors = []
    for i, f in enumerate(names):
        k = inv.get(sha(db[f]))
        if k in maps:
            anchors.append((i, maps.index(k)))
    anchors.sort()
    out = {}
    short = lambda f: f[len('placement_item_database_'):-4]  # noqa: E731
    for (a, b), (c, d) in zip(anchors, anchors[1:] + [(len(names), len(maps))]):
        out[maps[b]] = (short(names[a]), 'same bytes')
        gap_n, gap_m = names[a + 1:c], maps[b + 1:d]
        if len(gap_n) == len(gap_m):
            for x, y in zip(gap_n, gap_m):
                out[y] = (short(x), 'by position (changed since 1.00)')
        else:
            for y in gap_m:
                out[y] = ('', f'not in the PS4 files (between {short(names[a])} and '
                              f'{short(names[c]) if c < len(names) else "the end"})')
    return out


def script_names(ps4):
    def sig(b):
        s = Script(b)
        return {n for n, _ in s.syms if '::' not in n} | set(s.strings)
    pc = {}
    for f in glob.glob(os.path.join(ROOT, 'extracted', 'archive_08', '*.bin')):
        b = open(f, 'rb').read()
        if b[:1] == b'\x18':
            pc[os.path.basename(f)[:5]] = (hashlib.sha1(b).hexdigest(), sig(b))
    ps = {}
    for rel, path in layered(ps4, 'mission').items():
        if rel.endswith('.bmud'):
            b = open(path, 'rb').read()
            ps[rel.split('/')[0]] = (hashlib.sha1(b).hexdigest(), sig(b))
    out, used = {}, set()
    by_hash = {h: d for d, (h, _) in ps.items()}
    for k, (h, _) in pc.items():
        if h in by_hash:
            out[k] = (by_hash[h], 'same bytes')
            used.add(by_hash[h])
    cands = sorted(((len(sv & pv) / max(1, len(sv | pv)), k, d) for k, (_, sv) in pc.items() if k not in out
                    for d, (_, pv) in ps.items() if d not in used), reverse=True)
    for j, k, d in cands:
        if k not in out and d not in used and j >= 0.6:
            out[k] = (d, f'similar ({j:.2f})')
            used.add(d)
    for k in pc:
        out.setdefault(k, ('', 'not in the PS4 files given'))
    return out


def main():
    ps4 = sys.argv[1:]   # base game first, then updates
    mapn = map_names(ps4)
    # The Abyss layouts (missions "The Abyss" / "The Endless Tower", the last 22 PC layouts) have no
    # placement_item_database file in PS4 1.00 / 1.23; PS4 1.23 has exactly 22 matching mission folders, MUGEN000..020
    # and HOUMOTSUDEN00, so they are named by order - a guess, marked as such
    left = sorted(k for k, (n, _) in mapn.items() if not n)
    abyss = sorted(d for d in {rel.split('/')[0] for rel in layered(ps4, 'mission')}
                   if d.startswith('MUGEN')) + ['HOUMOTSUDEN00']
    if len(left) == len(abyss):
        for k, d in zip(left, abyss):
            mapn[k] = (d.lower(), 'guess: by order of the PS4 Abyss mission folders')
    rows = [['map', k, n, how] for k, (n, how) in sorted(mapn.items())]
    rows += [['script', k, n, how] for k, (n, how) in sorted(script_names(ps4).items())]
    with open(os.path.join(ROOT, 'data', 'ps4_names.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['kind', 'pc_file', 'ps4_name', 'how'])
        w.writerows(rows)
    named = sum(1 for r in rows if r[2])
    print(f'ps4_names.csv: {len(rows)} rows, {named} named')


if __name__ == '__main__':
    main()
