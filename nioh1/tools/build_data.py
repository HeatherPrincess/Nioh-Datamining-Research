"""Build the Nioh 1 data CSVs from the runtime dumps (dump_tables.py + dump_textmaps.py, game running).

Tables (slot = index in the table manager at RVA 0x1871720; records start at blob+8):
  slot 4  items       1369 x 0x130  +0 id, +4 type (low byte = category), +8 name text, +0xC description text,
                                    +0x10 icon name (offset from the record start into the blob's string pool)
  slot 2  characters   802 x 0x1F4  +0 id, +0x20 name text (group 1), +0x14C..+0x160 up to 6 drop-list ids
  slot 30 drop lists   331 x 0x13C  24 entries of 12 bytes from +0x1C: (u32 chance /10000, u32 flags, u32 table id)
  slot 10 drop tables  831 x 0x78   5 entries of 16 bytes from +0x28: (u32 weight /10000, u32 qty min, u32 qty max,
                                    u32 item). Ids < 0x100 are generators (random gear of a kind; +0x24 = sample item)
  slot 0  missions     848 x 0x23C  +0 id, +0x1BC name, +0x1C0 objective, +0x1CC client (group 1), 8 rewards of
                                    24 bytes from +0xAC: (u32 a, u32 b, u32 rarity, u32 kind, u32 id, u32 qty);
                                    kind 0 = item, 2 = gear item or generator id, 1 = preset gear (slot 15 key)
  slot 9  revenants    376 x 0x134  +0 id, +4 name text (group 1), 8 gear slots of 20 bytes from +0x58:
                                    (u32 item, u32 a, u32 b, u32 c, u32 d)
  slot 40 blacksmith   121 x 0x2C   +0 item
  slot 27 forge        604 x 0x54   +0x48 item
  slot 44 teahouse     118 x 0x3C   +0 kind (0 = item), +4 item
  slot 43 ?            156 x 0x24   +0x10 item, +0x14 qty (purpose not identified yet)

Writes data/items.csv, characters.csv, drop_sources.csv, mission_rewards.csv, missions.csv, revenants.csv,
revenant_list.csv, shop_items.csv, orphan_item_names.csv.
"""
import collections
import csv
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import n1lib

CATEGORY = {
    0x00: 'Misc', 0x01: 'Consumable', 0x02: 'Ninjutsu / tool', 0x03: 'Onmyo / key item', 0x04: 'Arrows',
    0x05: 'Rifle ammo', 0x06: 'Hand cannon ammo', 0x09: 'Sword', 0x0A: 'Dual Swords', 0x0B: 'Spear', 0x0C: 'Axe',
    0x0D: 'Kusarigama', 0x0E: 'Odachi', 0x0F: 'Tonfa', 0x12: 'Bow', 0x13: 'Rifle', 0x14: 'Hand Cannon',
    0x17: 'Head', 0x18: 'Chest', 0x19: 'Hands', 0x1A: 'Legs', 0x1B: 'Feet', 0x1C: 'Accessory / charm',
    0x1F: 'Secret technique scroll', 0x20: 'Forge manual', 0x21: 'Material',
}
GEAR_SLOTS = ['Melee 1', 'Melee 2', 'Ranged', 'Head', 'Chest', 'Hands', 'Legs', 'Feet']
OUT = os.path.join(n1lib.ROOT, 'data')


def rows(slot, size):
    n, d = n1lib.table(slot)
    for r in range(n):
        yield r, d, 8 + size * r


def write(name, header, data):
    with open(os.path.join(OUT, name), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(data)
    print(f'{name}: {len(data)} rows')


def clean(s):
    return (s or '').replace('^01~RED~', '').replace('\r\n', ' ').replace('\n', ' ')


def main():
    os.makedirs(OUT, exist_ok=True)
    T = n1lib.Text()

    items = {}
    item_rows = []
    for r, d, o in rows(4, 0x130):
        iid, ty, nm, ds, ic = struct.unpack_from('<5I', d, o)
        name = T(nm)
        items[iid] = name
        item_rows.append([r, f'{iid:#x}', iid, f'{ty:#x}', CATEGORY.get(ty & 0xFF, f'? {ty & 0xFF:#x}'), name,
                          clean(T(ds)), n1lib.cstr(d, o + ic) if ic else ''])

    def iname(i):
        return items.get(i) or f'{i:#x}'

    # drop tables and lists
    m10, m30 = n1lib.idmap(10), n1lib.idmap(30)
    n10, t10 = n1lib.table(10)
    n30, t30 = n1lib.table(30)

    def table_entries(tid):
        o = 8 + 0x78 * m10[tid]
        ents = [struct.unpack_from('<4I', t10, o + 0x28 + 16 * i) for i in range(5)]
        return [(w / 10000, lo, hi, it) for w, lo, hi, it in ents if it]

    def list_entries(lid):
        # entry = (u16 chance /10000, u16 chance type, u16 second chance /10000, u16 ?, u32 table); each entry is
        # rolled on its own per kill (rand(10000) < chance). The type says on which difficulties the second
        # chance is used (RULE below). List header +8..+0x18: rarity weights (Common..Divine) of dropped gear.
        o = 8 + 0x13C * m30[lid]
        out = []
        for i in range(24):
            base, typ, mx, cond, tid = struct.unpack_from('<4HI', t30, o + 0x1C + 12 * i)
            if tid:
                out.append((base / 10000, (typ, mx / 10000, cond), tid))
        return out

    # chance type (drop routines RVA D89360 / 87FD10): the second chance replaces the first on these
    # difficulties (2 Strong .. 5 Nioh); types 1-4 = from that difficulty on, 5-8 = on that difficulty only
    RULE = {0: '', 1: 'from Way of the Strong', 2: 'from Way of the Demon', 3: 'from Way of the Wise',
            4: 'on Way of the Nioh', 5: 'on Way of the Strong only', 6: 'on Way of the Demon only',
            7: 'on Way of the Wise only', 8: 'on Way of the Nioh only'}
    chars, drops = [], []
    for r, d, o in rows(2, 0x1F4):
        cid, = struct.unpack_from('<I', d, o)
        name = clean(T(struct.unpack_from('<I', d, o + 0x20)[0]))
        lists = [x for x in struct.unpack_from('<6I', d, o + 0x14C) if x in m30]
        chars.append([r, f'{cid:#x}', name, ' '.join(f'{x:#x}' for x in lists)])
        for lid in lists:
            for lc, (typ, mx, cond), tid in list_entries(lid):
                if tid not in m10:
                    continue
                if tid < 0x100:
                    drops.append([f'{tid:#x}', f'random gear (generator {tid:#x})', name, f'{cid:#x}', f'{lid:#x}',
                                  round(lc * 100, 2), f'{tid:#x}', '', '', round(lc * 100, 3),
                                  round(mx * 100, 3) if typ else '', RULE.get(typ, f'type {typ}')])
                    continue
                for w, lo, hi, it in table_entries(tid):
                    drops.append([f'{it:#x}', iname(it), name, f'{cid:#x}', f'{lid:#x}', round(lc * 100, 2),
                                  f'{tid:#x}', round(w * 100, 2), f'{lo}-{hi}' if lo != hi else lo,
                                  round(lc * w * 100, 3), round(mx * w * 100, 3) if typ else '',
                                  RULE.get(typ, f'type {typ}')])
    write('characters.csv', ['row', 'char_id', 'name', 'drop_lists'], chars)
    write('drop_sources.csv', ['item_id', 'item', 'character', 'char_id', 'drop_list', 'list_chance_pct',
                               'drop_table', 'table_weight_pct', 'qty', 'chance_pct', 'max_chance_pct',
                               'chance_rule'], drops)

    # missions and rewards
    missions, rewards = [], []
    preset = n1lib.preset_gear()
    for r, d, o in rows(0, 0x23C):
        mid, = struct.unpack_from('<I', d, o)
        name = clean(T(struct.unpack_from('<I', d, o + 0x1BC)[0]))
        missions.append([r, f'{mid:#x}', name, clean(T(struct.unpack_from('<I', d, o + 0x1C0)[0])),
                         clean(T(struct.unpack_from('<I', d, o + 0x1CC)[0]))])
        for k in range(8):
            a, b, rar, kind, rid, qty = struct.unpack_from('<6I', d, o + 0xAC + 24 * k)
            if not rid:
                continue
            if rid in preset:
                rid = preset[rid]
                what = iname(rid)
            elif rid in items:
                what = iname(rid)
            elif kind == 2 and rid < 0x100:
                what = f'random gear (generator {rid:#x})'
            elif kind == 2 and rid in m10:  # a drop table: list its items (e.g. Tower of London -> Mariner's gear)
                for w, lo, hi, it in table_entries(rid):
                    rewards.append([f'{it:#x}', iname(it), f'{mid:#x}', name or '(unnamed)', kind, rar, qty, a, b])
                continue
            else:
                what = f'other id {rid:#x}'
            rewards.append([f'{rid:#x}', what, f'{mid:#x}', name or '(unnamed)', kind, rar, qty, a, b])
    write('missions.csv', ['row', 'mission_id', 'name', 'objective', 'client'], missions)
    write('mission_rewards.csv', ['item_id', 'item', 'mission_id', 'mission', 'kind', 'rarity', 'qty', 'a', 'b'],
          rewards)

    # revenants
    revs, rev_gear = [], []
    for r, d, o in rows(9, 0x134):
        rid, nm = struct.unpack_from('<2I', d, o)
        raw = T(nm) or ''
        name = clean(raw) or '(no name)'
        gear = [struct.unpack_from('<5I', d, o + 0x58 + 20 * k) for k in range(8)]
        n_items = sum(1 for g in gear if g[0] in items and g[0])
        revs.append([r, f'{rid:#x}', name, 'red name (NPC)' if raw.startswith('^01~RED~') else '', n_items])
        for k, (it, a, b, c, dd) in enumerate(gear):
            if it:
                rev_gear.append([f'{it:#x}', iname(it), GEAR_SLOTS[k], a, b, name, f'{rid:#x}', r])
    write('revenant_list.csv', ['row', 'revenant_id', 'name', 'kind', 'gear_pieces'], revs)
    write('revenants.csv', ['item_id', 'item', 'slot', 'a', 'b', 'revenant', 'revenant_id', 'revenant_row'],
          rev_gear)

    # shops, forge, others
    shop = []
    for r, d, o in rows(40, 0x2C):
        it, = struct.unpack_from('<I', d, o)
        if it in items:
            shop.append([f'{it:#x}', iname(it), 'Blacksmith shop'])
    for r, d, o in rows(27, 0x54):
        it, = struct.unpack_from('<I', d, o + 0x48)
        if it in items and it:
            shop.append([f'{it:#x}', iname(it), 'Blacksmith forge'])
    for r, d, o in rows(44, 0x3C):
        kind, it = struct.unpack_from('<2I', d, o)
        if kind == 0 and it in items:
            shop.append([f'{it:#x}', iname(it), 'Hidden Teahouse'])
    for r, d, o in rows(43, 0x24):
        it, = struct.unpack_from('<I', d, o + 0x10)
        if it in items and it:
            shop.append([f'{it:#x}', iname(it), 'list slot 43 (purpose unknown)'])
    write('shop_items.csv', ['item_id', 'item', 'source'], shop)

    # sources per item
    src = collections.defaultdict(collections.Counter)
    for row in drops:
        src[row[0]]['drop'] += 1
    for row in rewards:
        src[row[0]]['mission reward'] += 1
    for row in rev_gear:
        src[row[0]]['revenant'] += 1
    for row in shop:
        src[row[0]][row[2]] += 1
    for row in item_rows:
        s = src.get(row[1], {})
        row.append('; '.join(f'{k} x{v}' for k, v in sorted(s.items())))
    write('items.csv', ['row', 'item_id', 'item_id_dec', 'type', 'category', 'name', 'description', 'icon',
                        'sources'], item_rows)

    # item-name strings (text group 2) that no loaded table references: cut / unused names
    import re
    used = set()
    summ = open(os.path.join(n1lib.ROOT, 'dumps', 'summary.txt')).read()
    for m in re.finditer(r'slot\s+(\d+) blob \S+ n\s+\d+ gap\s+(0x[0-9a-f]+)', summ):
        d = n1lib.table(int(m.group(1)))[1][:int(m.group(2), 16)]
        for (tid,) in struct.iter_unpack('<I', d[8:len(d) // 4 * 4]):
            if tid >> 22 == 2 and tid in T.maps[2]:
                used.add(T.maps[2][tid])
    strs = T.strings[2]
    orphans = [[i, 'name' if len(strs[i]) < 70 else 'description', clean(strs[i])]
               for i in range(1, len(strs))
               if i not in used and strs[i] and not re.fullmatch(r'[LMHX] \d{4} \w+|[-+%d.]*|Dummy', strs[i])]
    write('orphan_item_names.csv', ['string_index', 'kind', 'text'], orphans)


if __name__ == '__main__':
    main()
