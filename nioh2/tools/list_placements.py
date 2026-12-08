"""List what the item placements of a dumped mission hold, and flag hair Locks.

The mission is not stored in the dump; its key items name it (e.g. IT_KEY_CH1_1_SAKURA_* = The Village of
Cursed Blossoms). Record layout is only partly known (see dump_placements.py), so every u32 of a record is
tested: values that are drop tables (slot 10) are expanded, values that are named items are listed directly.

usage: python tools/dump_placements.py --out dumps/<name>   (in a mission)
       python tools/list_placements.py dumps/<name>
"""
import csv
import math
import os
from collections import Counter
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_items import load_idmap

REC = 0x18C


def main():
    folder = sys.argv[1]
    items = {int(r['id'], 16): r for r in csv.DictReader(open('data/items.csv', encoding='utf-8'))}
    t10 = open('dumps/table_10.bin', 'rb').read()
    m10 = load_idmap('dumps/idmap_1E96A98.bin')

    def table(tid):
        o = 8 + m10[tid] * 0x68
        out = []
        for k in range(5):
            w, _, _, iid = struct.unpack_from('<4I', t10, o + 0x18 + 16 * k)
            if iid:
                out.append((iid, w / 100))
        return out

    d = open(os.path.join(folder, 'placements.bin'), 'rb').read()
    n = struct.unpack_from('<I', d, 4)[0]
    keys, locks = [], []
    for r in range(n):
        rec = d[8 + r * REC: 8 + (r + 1) * REC]
        x, y, z = struct.unpack_from('<3f', rec, 0xC)
        found = []
        # content: list A = item/table ids at +0x80 every 0x10 bytes (up to +0xF0);
        #          list B = (u32 weight /10000, u32 ?, u32 id) from +0xF4 every 12 bytes
        ids = [(v, 'fixed') for v in (struct.unpack_from('<I', rec, o)[0] for o in range(0x80, 0xF4, 0x10))]
        ids += [(struct.unpack_from('<I', rec, o + 8)[0], f"{struct.unpack_from('<I', rec, o)[0] / 100:g}%")
                for o in range(0xF4, REC - 11, 12) if struct.unpack_from('<I', rec, o)[0]]
        for v, how in ids:
            if v in m10:  # a table with no item entries is a random generator (random gear etc.)
                found += [(iid, f'{pct:g}% of table') for iid, pct in table(v)] or [(v, 'generator')]
            elif v and v < 0x5E:
                found.append((v, 'generator'))
            elif v in items:
                found.append((v, how))
        names = [f'random generator {i:#x}' if how == 'generator' else
                 f"{items.get(i, {}).get('name') or hex(i)} ({how})" for i, how in found]
        print(f'row {r:3d}  xyz {x:8.0f} {y:8.0f} {z:8.0f}  ' + ', '.join(names))
        for i, _ in found:
            it = items.get(i, {})
            if it.get('category') == 'Key item':
                keys.append(f"{it['name']} [{it['icon']}]")
            if it.get('name', '').endswith('Locks'):
                locks.append((r, it['name']))
    # second clue: missions whose revenant graves lie within 300 units of these placements
    pts = [struct.unpack_from('<3f', d, 8 + r * REC + 0xC) for r in range(n)]
    near = Counter()
    for rv in csv.DictReader(open('data/revenant_list.csv', encoding='utf-8')):
        if rv['mission']:
            p = (float(rv['x']), float(rv['y']), float(rv['z']))
            if min(math.dist(p, q) for q in pts) < 300:
                near[rv['mission']] += 1
    print(f'\n{n} placements. Key items (they name the mission): {sorted(set(keys)) or "none"}')
    print('Missions with revenant graves nearby: ' + (', '.join(f'{m} ({c})' for m, c in near.most_common(3)) or 'none'))
    print('Locks: ' + (', '.join(f'row {r}: {nm}' for r, nm in locks) if locks else 'none in this mission'))
    # landmarks: the nearest revenant graves on the same map (a grave's red glow is easy to spot)
    graves = [(rv['grave_name'].strip(), rv['grave_type'], (float(rv['x']), float(rv['y']), float(rv['z'])))
              for rv in csv.DictReader(open('data/revenant_list.csv', encoding='utf-8'))
              if rv['mission'] in dict(near.most_common(3)) and rv['grave_name'].strip()]
    for r, nm in locks:
        p = pts[r]
        best = sorted({(round(math.dist(p, g)), n, t) for n, t, g in graves})[:3]
        print(f'  {nm}: nearest graves ' + ', '.join(f'{n} ({t}, {d} units away)' for d, n, t in best))


if __name__ == '__main__':
    main()
