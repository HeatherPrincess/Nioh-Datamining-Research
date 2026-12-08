"""Developer-placed revenants (red graves) of Nioh 2 from the runtime dumps.

slot 9 (627 rows x 0x1A4, id map RVA 1E96B78? not needed):
  +0x00 u32 id            +0x04 grave name text id   +0x08 killer text id   +0x0C cause of death text id
  +0x10 u32 mission id (slot 0 key; 0 = none)         +0x1C..+0x28 f32 x, y, z, facing (grave position)
  +0x30 u32 flags: bit 0 = benevolent (blue) grave (rows with it also have a Guardian Spirit; checked on
        Omi no Kata, Gosaku the Pilgrim)
  +0x34 i32 grave level offset, +0x38 i32 gear level offset: added to the mission's enemy / gear level base
        (missions.csv enemy_level / gear_level, per difficulty; RVA 96D360). +0x40..+0x5C stat weights.
  +0x60 + 0x14*k  equipment slot k: (u32 kind, u32 generator, u32 item id, u32 param, u32 rarity table); no fixed
                  effects. k = melee 1, melee 2, ranged, head, chest, hands, waist, feet. kind 1 = random item from
                  generator (slot 15; unused: all 3638 filled slots hold a fixed item). param goes to RVA C495F0
                  (not rarity). rarity table = slot 57 row (id map RVA 1E96E28): u32 weights for Common..Divine.
                  Rarity roll (RVA C3DFB0, C4AF20): see build_viewer.py rarity_dist().
  +0x100 Guardian Spirit id (slot 14, map 1E96B38, records 0x130: +0 id, +4 name text, +0xC icon name)
  +0x104, +0x10C, +0x114  Soul Cores (item ids, each followed by u32 2)
  +0x11C .. +0x134  up to 7 consumables (item ids; first is usually Elixir / Sacred Water)
Gear items do not change per difficulty; their level and quality come from the mission (see missions.csv).
slot 0 = missions (1156 x 0x294, id map RVA 1E96D28): +0x1E4 mission name text id.

Writes data/revenants.csv (one line per revenant item) and data/revenant_list.csv (one line per revenant).
"""
import csv
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_items import Text, load_idmap

SLOTS = ['melee 1', 'melee 2', 'ranged', 'head', 'chest', 'hands', 'waist', 'feet']


def main():
    text = Text()
    items = {int(r['id'], 16): r for r in csv.DictReader(open('data/items.csv', encoding='utf-8'))}
    mis_d = open('dumps/table_00.bin', 'rb').read()
    mis_row = load_idmap('dumps/idmap_1E96D28.bin')

    def mission_name(mid):
        if mid not in mis_row:
            return ''
        return text.get(struct.unpack_from('<I', mis_d, 8 + mis_row[mid] * 0x294 + 0x1E4)[0])

    sp = open('dumps/table_14.bin', 'rb').read()
    spirit_row = load_idmap('dumps/idmap_1E96B38.bin')
    spirit = lambda k: text.get(struct.unpack_from('<I', sp, 8 + spirit_row[k] * 0x130 + 4)[0]) if k in spirit_row else ''

    def spirit_icon(k):  # +0x0C: icon name, offset from the record start (e.g. icon_shugo_101)
        if k not in spirit_row:
            return ''
        o = 8 + spirit_row[k] * 0x130
        o += struct.unpack_from('<I', sp, o + 0xC)[0]
        return sp[o:sp.find(b'\x00', o)].decode('latin1')
    d = open('dumps/table_09.bin', 'rb').read()
    n = struct.unpack_from('<I', d, 4)[0]
    per_item, per_rev = [], []
    for r in range(n):
        rec = d[8 + r * 0x1A4: 8 + (r + 1) * 0x1A4]
        rid, name_t, killer_t, cause_t, mid = struct.unpack_from('<5I', rec, 0)
        x, y, z, facing = struct.unpack_from('<4f', rec, 0x1C)
        name, mission = text.get(name_t), mission_name(mid)
        gear = []
        for k, slot in enumerate(SLOTS):
            iid, a, b = struct.unpack_from('<3I', rec, 0x68 + 0x14 * k)  # item, param, rarity table
            if iid:
                gear.append((slot, iid, a, b))
        for off in (0x104, 0x10C, 0x114):
            iid = struct.unpack_from('<I', rec, off)[0]
            if iid:
                gear.append(('soul core', iid, '', ''))
        for off in range(0x11C, 0x138, 4):
            iid = struct.unpack_from('<I', rec, off)[0]
            if iid:
                gear.append(('consumable', iid, '', ''))
        flags, spirit_id = struct.unpack_from('<I', rec, 0x30)[0], struct.unpack_from('<I', rec, 0x100)[0]
        if not gear and not name:
            continue
        per_rev.append([r, f'{rid:#x}', name, 'benevolent' if flags & 1 else 'enemy', spirit(spirit_id),
                        spirit_icon(spirit_id),
                        text.get(killer_t), text.get(cause_t), f'{mid:#x}', mission,
                        f'{x:.1f}', f'{y:.1f}', f'{z:.1f}',
                        '; '.join(items.get(i, {}).get('name', f'{i:#x}') for _, i, _, _ in gear),
                        *struct.unpack_from('<2i', rec, 0x34)])
        for slot, iid, a, b in gear:
            it = items.get(iid, {})
            per_item.append([f'{iid:#06x}', it.get('name', '?'), it.get('category', '?'), slot, a, b,
                             name, r, mission, f'{mid:#x}'])
    os.makedirs('data', exist_ok=True)
    with open('data/revenant_list.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['row', 'revenant_id', 'grave_name', 'grave_type', 'guardian_spirit', 'spirit_icon', 'killed_by', 'cause_of_death', 'mission_id', 'mission',
                    'x', 'y', 'z', 'equipment', 'level_offset', 'gear_level_offset'])
        w.writerows(per_rev)
    with open('data/revenants.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['item_id', 'item', 'category', 'slot', 'param', 'rarity_table', 'revenant', 'revenant_row',
                    'mission', 'mission_id'])
        w.writerows(sorted(per_item, key=lambda r: (r[1], r[6])))
    print(f'{len(per_rev)} revenants, {len(per_item)} equipment entries; '
          f'{sum(1 for r in per_rev if r[9])} with a mission; {sum(r[3] == "benevolent" for r in per_rev)} benevolent')


if __name__ == '__main__':
    main()
