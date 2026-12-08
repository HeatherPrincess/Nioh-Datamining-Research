"""Hidden Teahouse offers beyond plain items: smithing texts and random gear by equipment type (2026-12-06).

Table slot 44 (Hidden Teahouse, 118 x 0x3C): +0 kind, +0x24 price (Glory).
  kind 0: an item (+4 item id; already in shop_items.csv)
  kind 1: a smithing text, +8 = index into the exe's master list of all 218 smithing texts (RVA 11DE6AC,
          u32 item ids in unlock order). 31 rows; two indices (219, 243) fall outside the list and are skipped.
  kind 2 / 3: random gear of one equipment type, +0x1C = type 0..14 (Sword, Dual Swords, Spear, Axe, Kusarigama,
          Odachi, Tonfa, Bow, Rifle, Hand Cannon, Head, Chest, Hands, Legs, Feet). RVA 8D0550 (via RVA 8D2EF0,
          called from RVA B99377, which looks the offer up in slot 44 via table manager +0x160) picks a drop list
          from .rdata RVA 11FBEA0 (kind 2) or 11FBEE0 (kind 3), 15 drop-list ids each. These 30 drop lists are
          used by nothing else. (First taken to be Abyss rewards; the slot-44 lookup shows it is the Teahouse.)
  kind 4 / 5: other offers (kind 5 +0xC holds ids that are not items or preset gear); not decoded.

usage: python tools/build_teahouse.py   -> data/teahouse_smithing_texts.csv, data/teahouse_random_gear.csv
"""
import csv
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import n1lib

EXE = 'D:/ClaudeAiResources/GhidraProjects/Nioh1/input/nioh_dump.exe'
MASTER = 0x11DE6AC  # 218 u32 smithing-text item ids
SETS = {2: 0x11FBEA0, 3: 0x11FBEE0}
TYPES = ['Sword', 'Dual Swords', 'Spear', 'Axe', 'Kusarigama', 'Odachi', 'Tonfa', 'Bow', 'Rifle', 'Hand Cannon',
         'Head', 'Chest', 'Hands', 'Legs', 'Feet']


def write(name, header, rows):
    with open(os.path.join(n1lib.ROOT, 'data', name), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print(f'{name}: {len(rows)} rows')


def main():
    B = open(EXE, 'rb').read()
    T = n1lib.Text()
    n4, d4 = n1lib.table(4)
    names = {}
    for r in range(n4):
        o = 8 + 0x130 * r
        names[struct.unpack_from('<I', d4, o)[0]] = T(struct.unpack_from('<I', d4, o + 8)[0]) or ''
    master = list(struct.unpack_from('<218I', B, MASTER))
    n44, t44 = n1lib.table(44)
    texts, price_of_kind = [], {}
    for r in range(n44):
        o = 8 + 0x3C * r
        kind, _, idx = struct.unpack_from('<3I', t44, o)
        price = struct.unpack_from('<I', t44, o + 0x24)[0]
        typ = struct.unpack_from('<I', t44, o + 0x1C)[0]
        if kind == 1 and idx < len(master):
            texts.append([f'{master[idx]:#x}', names.get(master[idx], ''), idx, price, r])
        if kind in (2, 3):
            price_of_kind[(kind, typ)] = price
    write('teahouse_smithing_texts.csv', ['item_id', 'item', 'master_index', 'price_glory', 'row'], texts)

    m30, (n30, t30) = n1lib.idmap(30), n1lib.table(30)
    m10, (n10, t10) = n1lib.idmap(10), n1lib.table(10)
    rows = []
    for kind, base in SETS.items():
        for t, typ in enumerate(TYPES):
            lid = struct.unpack_from('<I', B, base + 4 * t)[0]
            o = 8 + 0x13C * m30[lid]
            for c, _, _, _, tid in [struct.unpack_from('<4HI', t30, o + 0x1C + 12 * i) for i in range(24)]:
                if not tid or tid not in m10:
                    continue
                to = 8 + 0x78 * m10[tid]
                for w, lo, hi, it in [struct.unpack_from('<4I', t10, to + 0x28 + 16 * i) for i in range(5)]:
                    if it:
                        rows.append([kind - 1, typ, price_of_kind.get((kind, t), ''), f'{lid:#x}', f'{tid:#x}',
                                     c / 100, w / 100, f'{it:#x}', names.get(it, f'{it:#x}')])
    write('teahouse_random_gear.csv', ['offer_set', 'equipment_type', 'price_glory', 'drop_list', 'drop_table',
                                       'list_chance_pct', 'table_weight_pct', 'item_id', 'item'], rows)


if __name__ == '__main__':
    main()
