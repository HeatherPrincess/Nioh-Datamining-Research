"""Every item placement (corpse, chest, pickup) of every Nioh 2 map, from the decoded map files.

needs: mapfiles/ (extract_mapfiles.py), data/map_files.csv (map_keys.py), dumps/table_10.bin + idmap (drop tables)
writes data/placements.csv: one line per placement with its fixed items / drop-table items / generators,
       and data/placement_locks.csv: the placements that can give a hair Lock (or other collectible).

Record (0x18C): +0 flags (bit 0 enabled), +4 mode flags, +8 bitmask per game mode (see RVA 8D3B20),
  +0xC xyz, +0x24 placement type (slot 19), +0x28 unique id,
  list A: ids at +0x80 every 0x10 bytes (fixed item or drop table), list B: (weight, ?, id) from +0xF4 every 12.
Drop tables without item entries are random generators.
"""
import csv
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_items import load_idmap

REC = 0x18C
COLLECTIBLE = lambda name: name.endswith('Locks') or name == 'Tortoiseshell Hairpin'


def main():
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

    def name(i):
        return items.get(i, {}).get('name') or f'{i:#x}'

    rows, locks = [], []
    for mf in csv.DictReader(open('data/map_files.csv', encoding='utf-8')):
        if not int(mf['placements']):
            continue
        d = open(f"mapfiles/{mf['file']}.bin", 'rb').read()
        off = struct.unpack_from('<I', d, 0xC)[0]
        n = struct.unpack_from('<I', d, off + 4)[0]
        for r in range(n):
            rec = d[off + 8 + r * REC: off + 8 + (r + 1) * REC]
            f0, f4, f8 = struct.unpack_from('<3I', rec, 0)
            x, y, z = struct.unpack_from('<3f', rec, 0xC)
            ptype, uid = struct.unpack_from('<2I', rec, 0x24)
            fixed, tables, gens, got, used = [], [], [], [], []
            ids = [(struct.unpack_from('<I', rec, o)[0], None) for o in range(0x80, 0xF4, 0x10)]
            ids += [(struct.unpack_from('<I', rec, o + 8)[0], struct.unpack_from('<I', rec, o)[0] / 100)
                    for o in range(0xF4, REC - 11, 12) if struct.unpack_from('<I', rec, o)[0]]
            for v, w in ids:
                if v in m10:
                    t = table(v)
                    if t:
                        used.append(f'{v:#x}')
                        got += [f'{i:#06x}' for i, _ in t]
                        tables.append(' / '.join(f'{name(i)} {p:g}%' for i, p in t) + (f' (roll {w:g}%)' if w else ''))
                        for i, p in t:
                            if COLLECTIBLE(name(i)):
                                locks.append([mf['missions'], mf['map_key'], r, f'{uid:#x}', name(i), f'{i:#06x}',
                                              f'drop table {p:g}%', f'{x:.0f}', f'{y:.0f}', f'{z:.0f}', f'{f8:#x}'])
                    else:
                        gens.append(f'{v:#x}')
                elif v and v < 0x5E:
                    gens.append(f'{v:#x}')
                elif v in items:
                    fixed.append(name(v))
                    got.append(f'{v:#06x}')
                    if COLLECTIBLE(name(v)):
                        locks.append([mf['missions'], mf['map_key'], r, f'{uid:#x}', name(v), f'{v:#06x}', 'fixed',
                                      f'{x:.0f}', f'{y:.0f}', f'{z:.0f}', f'{f8:#x}'])
            rows.append([mf['missions'], mf['map_key'], mf['file'], r, f'{uid:#x}', f'{ptype:#x}', f'{f0:#x}', f'{f4:#x}',
                         f'{f8:#x}', f'{x:.0f}', f'{y:.0f}', f'{z:.0f}', '; '.join(fixed), ' | '.join(tables),
                         ' '.join(gens), ' '.join(dict.fromkeys(got)), ' '.join(used)])
    with open('data/placements.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['missions', 'map_key', 'map_file', 'row', 'unique_id', 'type', 'flags0', 'flags4', 'mode_mask',
                    'x', 'y', 'z', 'fixed_items', 'drop_tables', 'generators', 'item_ids', 'table_ids'])
        w.writerows(rows)
    with open('data/placement_locks.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['missions', 'map_key', 'row', 'unique_id', 'item', 'item_id', 'how', 'x', 'y', 'z', 'mode_mask'])
        w.writerows(locks)
    print(f'{len(rows)} placements on {len({r[1] for r in rows})} maps; {len(locks)} collectible placements')


if __name__ == '__main__':
    main()
