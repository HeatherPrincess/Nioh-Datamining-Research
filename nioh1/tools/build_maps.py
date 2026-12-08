"""Every map layout in the game files, for the viewer's Maps tab.

A "map" here is an item-placement layout in archive_03 (0x144-byte records; 223 files, the same set the exe's
placement-id arrays cover, see placement_ids.py). Missions point at one with +0x1B4 (items) and at their enemy
layout with +0x1AC; several missions (main, sub, Twilight, difficulty rows) can share one. Layouts no mission row
points at are listed as unused. The terrain itself is not decoded; the placement area (x / z range) helps tell
layouts apart.

usage: python tools/build_maps.py   (after build_placements.py)   -> data/maps.csv
"""
import collections
import csv
import glob
import importlib.util
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import n1lib

ROOT = n1lib.ROOT
_spec = importlib.util.spec_from_file_location('n1_build_placements', os.path.join(ROOT, 'tools', 'build_placements.py'))
bp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bp)


def main():
    T = n1lib.Text()
    keys = bp.key_files()                       # map key -> file name (sha) in archive_03
    files = {}
    for f in glob.glob(os.path.join(ROOT, 'mapfiles', '*.bin')):
        files[os.path.basename(f)[6:46]] = f
    key_of = {v: k for k, v in keys.items() if v in files}
    nm, tm = n1lib.table(0)
    by_items = collections.defaultdict(list)    # item layout sha -> [(mission id, name, difficulty, enemy sha)]
    for r in range(nm):
        o = 8 + 0x23C * r
        mid, diff = struct.unpack_from('<I', tm, o)[0], struct.unpack_from('<I', tm, o + 0x10)[0]
        name = (T(struct.unpack_from('<I', tm, o + 0x1BC)[0]) or '').strip()
        ek, ik = struct.unpack_from('<I', tm, o + 0x1AC)[0], struct.unpack_from('<I', tm, o + 0x1B4)[0]
        if ik in keys:
            by_items[keys[ik]].append((mid, name, diff, keys.get(ek)))

    def count(path, rec):
        d = open(path, 'rb').read()
        n = struct.unpack_from('<I', d, 4)[0]
        return n if n and (len(d) - 8) // rec == n and len(d) - 8 - rec * n < rec else None

    rows = []
    for sha, path in sorted(files.items(), key=lambda x: os.path.basename(x[1])):
        n = count(path, 0x144)
        if n is None:
            continue
        d = open(path, 'rb').read()
        xs = [struct.unpack_from('<3f', d, 8 + 0x144 * r) for r in range(n)]
        ms = by_items.get(sha, [])
        named = list(dict.fromkeys(m[1] for m in ms if m[1]))
        unnamed = sorted({m[0] for m in ms if not m[1]})
        enemies = 0
        for esha in {m[3] for m in ms if m[3] in files}:
            enemies = max(enemies, count(files[esha], 0x8C) or 0)
        status = 'used' if named else ('unnamed missions only' if unnamed else 'used by no mission')
        rows.append([os.path.basename(path)[:5], f'{key_of[sha]:#x}' if sha in key_of else '', n, enemies, status,
                     ' / '.join(named), ' '.join(f'{m:#x}' for m in unnamed),
                     f'{min(p[0] for p in xs):.0f}..{max(p[0] for p in xs):.0f}' if xs else '',
                     f'{min(p[2] for p in xs):.0f}..{max(p[2] for p in xs):.0f}' if xs else ''])
    # real names from the PS4 package (tools/name_from_ps4.py), e.g. ch02_1, sub013, kiktest
    pn = os.path.join(ROOT, 'data', 'ps4_names.csv')
    names = {r['pc_file']: r for r in csv.DictReader(open(pn, encoding='utf-8')) if r['kind'] == 'map'} \
        if os.path.exists(pn) else {}
    for r in rows:
        n = names.get(r[0], {})
        r += [n.get('ps4_name', ''), n.get('how', '')]
    with open(os.path.join(ROOT, 'data', 'maps.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['file', 'map_key', 'item_placements', 'enemies', 'status', 'missions', 'unnamed_mission_ids',
                    'x_range', 'z_range', 'ps4_name', 'ps4_name_how'])
        w.writerows(rows)
    print(f'maps.csv: {len(rows)} layouts;', collections.Counter(r[4] for r in rows))


if __name__ == '__main__':
    main()
