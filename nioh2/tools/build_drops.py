"""Enemy drop sources for Nioh 2 from the runtime dumps: character -> drop list -> drop table -> item.

Tables (see docs/research-notes.md):
  slot 2  characters, 0x32C: +0x40 name text id; +0x240..+0x254 up to 6 drop-list ids (slot 29)
  slot 29 drop lists, 0x13C: entries of 12 bytes from +0x24: (u32 drop table or generator id, u16 chance, u16 flag 0-2 (meaning unknown)
          out of 10000, u32 extra). Ids below 0x5E are built-in generators (random gear etc.), not tables.
  slot 10 drop tables, 0x68: 5 entries of 16 bytes from +0x18: (u32 weight out of 10000, u32 qty min?,
          u32 qty max?, u32 item id). One roll 0-10000 picks an entry by cumulative weight; if it lands past
          all entries the first non-empty entry is used (RVA C45170).

Writes data/drop_sources.csv (one line per character/list/table/item path) and
data/unreferenced_drop_tables.csv (drop tables no character's drop list uses: scripts, chests, rewards...).
"""
import csv
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_items import Text, load_idmap

GENERATOR_MAX = 0x5E


def rows(slot, rec):
    d = open(f'dumps/table_{slot:02d}.bin', 'rb').read()
    n = struct.unpack_from('<I', d, 4)[0]
    return [d[8 + i * rec: 8 + (i + 1) * rec] for i in range(n)]


def main():
    text = Text()
    items = {int(r['id'], 16): r for r in csv.DictReader(open('data/items.csv', encoding='utf-8'))}
    chars = rows(2, 0x32C)
    char_ids = {r: k for k, r in load_idmap('dumps/idmap_1E96A68.bin').items()}
    lists = rows(29, 0x13C)
    list_row = load_idmap('dumps/idmap_1E96AC8.bin')
    tables = rows(10, 0x68)
    table_row = load_idmap('dumps/idmap_1E96A98.bin')

    def table_entries(tid):
        rec = tables[table_row[tid]]
        out = []
        for e in range(5):
            w, qmin, qmax, iid = struct.unpack_from('<4I', rec, 0x18 + 16 * e)
            if iid:
                out.append((w, qmin, qmax, iid))
        return out

    used_tables = set()
    out = []
    for ci, c in enumerate(chars):
        cname = text.get(struct.unpack_from('<I', c, 0x40)[0])
        for li in range(6):
            lid = struct.unpack_from('<I', c, 0x240 + 4 * li)[0]
            if lid not in list_row:
                continue
            lrec = lists[list_row[lid]]
            for off in range(0x24, 0x13C - 11, 12):
                tid, chance, extra = struct.unpack_from('<3I', lrec, off)
                if not tid or tid < GENERATOR_MAX or tid not in table_row:
                    continue
                used_tables.add(tid)
                for w, qmin, qmax, iid in table_entries(tid):
                    it = items.get(iid, {})
                    out.append([f'{iid:#06x}', it.get('name', '?'), it.get('category', '?'), cname,
                                f'{char_ids.get(ci, 0):#x}', ci, f'{lid:#x}', (chance & 0xFFFF) / 100, chance >> 16,
                                f'{tid:#x}', w / 100, qmin, qmax])
    os.makedirs('data', exist_ok=True)
    with open('data/drop_sources.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['item_id', 'item', 'category', 'character', 'character_id', 'character_row',
                    'drop_list', 'list_chance_pct', 'list_flag', 'drop_table', 'item_weight_pct', 'qty_a', 'qty_b'])
        w.writerows(sorted(out, key=lambda r: (r[1], r[3])))
    with open('data/unreferenced_drop_tables.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['drop_table', 'item_id', 'item', 'category', 'item_weight_pct', 'qty_a', 'qty_b'])
        for tid in sorted(set(table_row) - used_tables):
            for wt, qmin, qmax, iid in table_entries(tid):
                it = items.get(iid, {})
                w.writerow([f'{tid:#x}', f'{iid:#06x}', it.get('name', '?'), it.get('category', '?'),
                            wt / 100, qmin, qmax])
    print(f'{len(out)} drop paths; {len(used_tables)} drop tables used by characters, '
          f'{len(set(table_row) - used_tables)} not')


if __name__ == '__main__':
    main()
