"""Fixed effects (passives), set bonuses and forge manual links for the Nioh 1 viewer.

Fixed effects: item record (slot 4) +0x54, +0x58, +0x5C = up to 3 effect-variant keys (slot 13, id map 13).
  slot 13 record (0xB8): +0 u16 key, +2 u16 effect id (slot 12), +4 u16 a, +6 u16 b, +8 u16 c, +0xA u16 d.
  a..b = roll at level 1, c..d = growth up to max level; max-level value = a+c .. b+d (Kame-wari: Damage Reduction
  3.8%, Strong Attack Damage up to +4.0%; a maxed-familiarity copy in game shows 4.6% / 4.9%, i.e. about x1.22).
  slot 12 record (0x3C): +0 effect id, +0x2C name, +0x30 description, +0x34 value format (e.g. "%d.%d%%").
Set bonuses: slot 29 (59 x 0x9C): +0 set id, +4 piece count, +8 up to 7 item ids, then from +0x24 entries of
  0x14 bytes: (u32 pieces needed, u32 effect id (slot 12), u32 ?, u32 value, u32 ?). Values UNVERIFIED.
Drop-level window: item +0x7C, +0x80, +0x84 (0 for unique / dev items, set for gear in the random drop pools;
  meaning inferred from the data, not traced in code).
Forge manuals (category 0x20): +0x128 = forge recipe id (slot 27 +0); recipe +0x48 = the item it forges.
Script-given items: tools/build_scripts.py (disassembles the scripts; replaced the raw constant scan here).

usage: python tools/build_extras.py   (after build_data.py / build_placements.py)
writes data/item_effects.csv, data/set_bonuses.csv, data/forge_manuals.csv, data/forge_recipes.csv,
  data/weapon_scaling.csv
"""
import csv
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import n1lib

ROOT = n1lib.ROOT

FAMILIARITY = 1.22  # fit to one in-game screenshot (see variant()); the exact rule is not known


def u(b, o, f='<I'):
    return struct.unpack_from(f, b, o)[0]


def write(name, header, rows):
    with open(os.path.join(ROOT, 'data', name), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print(f'{name}: {len(rows)} rows')


def main():
    T = n1lib.Text()
    n4, d4 = n1lib.table(4)
    n12, t12 = n1lib.table(12)
    m12 = n1lib.idmap(12)
    n13, t13 = n1lib.table(13)
    m13 = n1lib.idmap(13)
    items, cat = {}, {}
    for r in range(n4):
        o = 8 + 0x130 * r
        iid = u(d4, o)
        items[iid] = T(u(d4, o + 8)) or ''
        cat[iid] = d4[o + 4]

    def eff_name(e):
        if e not in m12:
            return f'effect {e:#x}', ''
        o = 8 + 0x3C * m12[e]
        name = (T(u(t12, o + 0x2C)) or f'effect {e:#x}').replace('~~', '').replace('%ls', '…')
        name = name.strip()
        if name.isupper():  # Nioh 1 stores effect names in capitals: show them like the Nioh 2 viewer
            name = re.sub(r"(?<=[A-Za-z])'S", "'s", name.title())
        return name, T(u(t12, o + 0x34)) or ''

    def fmt(f, v):
        if '%d.%d' in f:
            return f.replace('%d.%d', f'{v // 10}.{v % 10}', 1).replace('%%', '%')
        if '%d' in f:
            return f.replace('%d', str(v), 1).replace('%%', '%')
        return f

    def span(f, lo, hi):
        if lo == hi:
            return fmt(f, hi)
        if lo == 0:
            return 'up to ' + fmt(f, hi)
        return fmt(f, lo) + ' to ' + fmt(f, hi)

    def variant(key):
        """(card text, detail text). Roll at level 1 = a..b; growth to max level = c..d, so at max level the
        value is a+c .. b+d. Checked against one in-game Kame-wari (Divine, lv 250, familiarity 999/999):
        3.8% / 4.0% here, 4.6% / 4.9% in game, i.e. x1.21-1.22, taken to be the familiarity bonus."""
        o = 8 + 0xB8 * m13[key]
        _, e, a, b, c, d = struct.unpack_from('<6H', t13, o)
        name, f = eff_name(e)
        if not f or not (b or d):
            return name, name
        top = span(f, a + c, b + d)
        # no per-effect familiarity estimate any more: the x1.22 came from one Divine Kame-wari and blew up
        # large effects (Nullify Weakening 75% -> 91%); shown values stay what the table gives
        detail = f'{name}: {top} at max level (level 1: {span(f, a, b)})' if (c or d) else f'{name}: {top}'
        return f'{name} {top}', detail

    # fixed effects and drop-level window
    eff_rows = []
    for r in range(n4):
        o = 8 + 0x130 * r
        iid = u(d4, o)
        fxv = [variant(k) for k in struct.unpack_from('<3I', d4, o + 0x54) if k > 0x100 and k in m13]
        fx = [x[0] for x in fxv]
        lv = struct.unpack_from('<3I', d4, o + 0x7C)
        lvs = ''
        if any(lv):
            lvs = f'{lv[0] & 0xFFFF}-{lv[0] >> 16} / {lv[1]} / {lv[2] & 0xFFFF}-{lv[2] >> 16}'
        if fx or lvs:
            eff_rows.append([f'{iid:#x}', items[iid], ' | '.join(fx), lvs, ' | '.join(x[1] for x in fxv)])
    write('item_effects.csv', ['item_id', 'item', 'fixed_effects', 'drop_level_window', 'fixed_effects_detail'],
          eff_rows)

    # set bonuses
    n29, t29 = n1lib.table(29)
    set_rows = []
    for r in range(n29):
        o = 8 + 0x9C * r
        sid, cnt = u(t29, o), u(t29, o + 4)
        members = [x for x in struct.unpack_from("<7I", t29, o + 8) if x and x in items]
        if not members:
            continue
        bonus = []
        for k in range(6):
            p = o + 0x24 + 0x14 * k
            if p + 0x14 > o + 0x9C:
                break
            pieces, e, _, v, _ = struct.unpack_from('<5I', t29, p)
            if not e:
                continue
            name, f = eff_name(e)
            bonus.append(f'{pieces}: {name} {fmt(f, v) if f else ""}'.strip())
        set_rows.append([f'{sid:#x}', ' | '.join(f'{m:#x}' for m in members),
                         ' | '.join(items[m] for m in members), ' | '.join(bonus)])
    write('set_bonuses.csv', ['set_id', 'item_ids', 'items', 'bonuses'], set_rows)

    # forge manuals -> item
    n27, t27 = n1lib.table(27)
    recipe_item = {u(t27, 8 + 0x54 * r): u(t27, 8 + 0x54 * r + 0x48) for r in range(n27)}
    man_rows = []
    for r in range(n4):
        o = 8 + 0x130 * r
        iid = u(d4, o)
        if cat[iid] != 0x20:
            continue
        rid = u(d4, o + 0x128)
        it = recipe_item.get(rid)
        man_rows.append([f'{iid:#x}', f'{rid:#x}', f'{it:#x}' if it else '', items.get(it, '') if it else ''])
    write('forge_manuals.csv', ['manual_id', 'recipe_id', 'item_id', 'item'], man_rows)

    # forge recipes (slot 27, 0x54, same layout as Nioh 2): +0 id, +8 4 x (u32 base material type, u32 qty),
    # +0x28 4 x (u32 extra material item, u32 qty) (-1 = none), +0x48 item made, +0x50 mission that unlocks it
    # (0 = from the start). Base material types: from the material items' names and which gear uses each type
    # (1 swords/spears..., 4-7 armor); same order as Nioh 2's (1-4 checked in game there).
    BASE = {1: 'Tamahagane', 2: 'Wood', 3: 'Ingot', 4: 'Lacquer', 5: 'Iron Kozane', 6: 'Leather Kozane',
            7: 'Leather Cord'}
    nm0, tm0 = n1lib.table(0)
    mname = {}
    for r in range(nm0):
        mid = u(tm0, 8 + 0x23C * r)
        nme = (T(u(tm0, 8 + 0x23C * r + 0x1BC)) or '').strip()
        if nme and mid not in mname:
            mname[mid] = nme
    rec_rows = []
    for r in range(n27):
        o = 8 + 0x54 * r
        it, mid = u(t27, o + 0x48), u(t27, o + 0x50)
        mats = [f'{BASE.get(t, f"material type {t}")} x{q}' for t, q in struct.iter_unpack('<2I', t27[o + 8:o + 0x28]) if q]
        mats += [f'{items.get(m, hex(m))} x{q}' for m, q in struct.iter_unpack('<2I', t27[o + 0x28:o + 0x48])
                 if m not in (0, 0xFFFFFFFF) and q]
        unlock = 'from the start' if not mid else f"unlocked by {mname.get(mid, f'mission {mid:#x}')}"
        rec_rows.append([f'{it:#x}', items.get(it, ''), f'{u(t27, o):#x}', unlock, ' | '.join(mats)])
    write('forge_recipes.csv', ['item_id', 'item', 'recipe_id', 'unlock', 'materials'], rec_rows)

    # weapon attribute scaling: item +0xA8..+0xBC, one value per attribute in Nioh 1's order Body, Heart, Stamina,
    # Strength, Skill, Dexterity (each weapon type's main stat falls where expected: Sword Heart, Dual Swords Skill,
    # Spear Body, Kusarigama Dexterity, Odachi Strength). Values 40/45/50/60 = the grades Nioh 2 shows as
    # D+/C/C+/B+ (checked in Nioh 2 only).
    STATS = ['Body', 'Heart', 'Stamina', 'Strength', 'Skill', 'Dexterity']
    GRADE = {40: 'D+', 45: 'C', 50: 'C+', 60: 'B+'}
    sc_rows = []
    for r in range(n4):
        o = 8 + 0x130 * r
        vals = struct.unpack_from('<6I', d4, o + 0xA8)
        if any(vals):
            sc_rows.append([f'{u(d4, o):#x}', items.get(u(d4, o), ''),
                            ', '.join(f'{STATS[k]} {GRADE.get(v, v)}' for k, v in enumerate(vals) if v)])
    write('weapon_scaling.csv', ['item_id', 'item', 'scaling'], sc_rows)



if __name__ == '__main__':
    main()
