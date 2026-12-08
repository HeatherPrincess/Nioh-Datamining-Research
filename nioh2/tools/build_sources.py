"""Every known way to get each Nioh 2 item, and the items with one source or none.

Inputs: the runtime dumps (dumps/), data/items.csv, data/drop_sources.csv, data/revenants.csv.

Tables decoded here (record offsets):
  slot 0  missions (0x294): reward k at +0xD4 + 0x18*k, k < 8: (u32 condition?, u32 kind, u32 id, u32 qty, ...)
          kind 0 = item id, kind 2 = built-in random generator (id < 0x5E, as in drop lists).
          +0x1E4 mission name text
  slot 26 forge recipes (0x54): +0x04 prerequisite recipe (slot 26 key), +0x28..+0x40 4 x (material item, qty),
          +0x48 forged item, +0x50 mission that unlocks it (0 = always)
  slot 39 blacksmith / shop list (0x2C): +0x00 item, +0x20/+0x24 mission ids. Nearly identical to the forge list.
  slot 15 preset special effects (0x5C): +0x00 item, +0x24 + 8*k (u32 effect variant, u32 number), k < 5.
          UNVERIFIED: the numbers (e.g. Ancient Crown 'Ki 96') may be roll weights rather than effect values.
          effect variant = slot 13 key; slot 13 record +0 high 16 bits = effect id in slot 12;
          slot 12 (0x44): +0x00 id, +0x24 name text, +0x28 description, +0x2C value format.
  slot 41 clans (0x80): +0x04 name, +0x54 + 8*k (tea utensil item, weight), k < 5  -> clan rewards
  slot 48 (0x14): +0x04 character name, +0x0C Soul Core item                    -> boss soul cores
  slot 55 (0x14): +0x0C yokai name, +0x10 material item                         -> yokai materials
  slot 42 (0x24): +0x04 and +0x10 items, purpose unknown                        -> "other table 42"

Writes:
  data/item_sources.csv     one line per (item, source)
  data/item_source_summary.csv  one line per item: source counts, fixed effects, verdict (judged per id and
                            per name, since one name often has several ids)
  data/fixed_effects.csv    one line per item with fixed effects
"""
import csv
import os
import struct
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_items import Text, load_idmap

MISSIONS = 'dumps/idmap_1E96D28.bin'


def table(slot, rs):
    d = open(f'dumps/table_{slot:02d}.bin', 'rb').read()
    n = struct.unpack_from('<I', d, 4)[0]
    return [d[8 + r * rs:8 + (r + 1) * rs] for r in range(n)]


def u32(rec, off, n=1):
    v = struct.unpack_from(f'<{n}I', rec, off)
    return v if n > 1 else v[0]


BASE_MATERIAL = {1: 'Tamahagane', 2: 'Wood', 3: 'Ingot', 4: 'Lacquer', 5: 'Iron Platelet', 6: 'Leather Platelet',
                 7: 'Leather Cord'}  # 1-4 checked in game; 5-7 inferred from which gear uses them
# weapon scaling slots +0xC0..+0xDC. Heart / Strength / Skill confirmed in game (swords); the others inferred from
# each weapon type's main stat.
SCALING_STATS = ['Stamina', 'Heart', 'Constitution', 'Strength', 'Skill', 'Dexterity', 'Magic', 'Courage']
GRADE = {40: 'D+', 45: 'C', 50: 'C+', 60: 'B+'}  # the only four values used; all four seen in game
MELEE = range(0x09, 0x14)


def effect_text(text, eff12, var13, rec13_by_key, key):
    e = eff12.get(var13.get(key))
    if e is None:
        return f'effect {key:#x}'
    label, fmt = text.get(u32(e, 0x24)), text.get(u32(e, 0x2C))
    if '%ls' in label:  # e.g. "%ls~~ (Enemy Killed)": the name part comes from the text id at +0x30
        label = label.replace('%ls', text.get(u32(e, 0x30)), 1)
    label = label.replace('~~', '')
    v = u32(rec13_by_key[key], 8)
    if '%d.%d' in fmt:
        num = fmt.replace('%d.%d', f'{v // 10}.{v % 10}', 1).replace('%%', '%')
    elif '%d' in fmt:
        num = fmt.replace('%d', str(v), 1).replace('%%', '%')
    else:
        num = fmt
    return f'{label} {num}'.strip()


def item_stats(text, eff12, var13):
    """Per item, from the item record (slot 4): fixed effects (+0x6C, +0x70 -> slot 13 keys, value at slot 13
    record +8), Break +0xF0, Block +0xF4, scaling grades +0xC0..+0xDC, attack +0xE8.
    Attack: forge screen at level 190 showed 661 + (+0xE8) for three swords; other levels not known yet."""
    d = open('dumps/table_04.bin', 'rb').read()
    n = struct.unpack_from('<I', d, 4)[0]
    t13 = table(13, 0x104)
    rec13 = {k: t13[row] for k, row in load_idmap('dumps/idmap_1E96ED8.bin').items()}
    out = {}
    for r in range(n):
        rec = d[8 + r * 0x1A0:8 + (r + 1) * 0x1A0]
        iid, cat = u32(rec, 0), rec[4]
        st = {}
        fx = [effect_text(text, eff12, var13, rec13, k) for k in u32(rec, 0x6C, 2) if k > 0x100 and k in rec13]
        if fx:
            st['fixed_effects'] = '; '.join(fx)
        if cat in MELEE or cat in (0x16, 0x17, 0x18):
            st['break'], st['block'] = u32(rec, 0xF0), u32(rec, 0xF4)
            sc = [f'{SCALING_STATS[k]} {GRADE.get(v, v)}' for k, v in enumerate(u32(rec, 0xC0, 8)) if v]
            st['scaling'] = ', '.join(sc)
            if cat in MELEE:
                st['attack_lv190_est'] = 661 + u32(rec, 0xE8)
        if st:
            out[iid] = st
    return out


def main():
    text = Text()
    items = {int(r['id'], 16): r for r in csv.DictReader(open('data/items.csv', encoding='utf-8'))}
    name = lambda i: (items[i]['name'] or items[i]['icon'] or '(blank)') if i in items else f'{i:#x}?'

    missions = table(0, 0x294)
    mis_row = load_idmap(MISSIONS)
    mis_name = lambda m: (text.get(u32(missions[mis_row[m]], 0x1E4)) or f'mission {m:#x}') if m in mis_row else ''

    src = []  # (item id, source type, source, detail)
    t10, t10_row, reward_tables = table(10, 0x68), load_idmap('dumps/idmap_1E96A98.bin'), set()

    def reward_table(tid):
        rec = t10[t10_row[tid]]
        return [(u32(rec, 0x18 + 16 * e) / 100, u32(rec, 0x24 + 16 * e)) for e in range(5) if u32(rec, 0x24 + 16 * e)]

    for rec in missions:
        mname = text.get(u32(rec, 0x1E4)) or f'mission {u32(rec, 0):#x}'
        for k in range(8):
            cond, kind, iid, qty = u32(rec, 0xD4 + 0x18 * k, 4)
            if iid and kind == 0:
                src.append((iid, 'Mission reward', mname, f'qty {qty}, reward type {cond}'))
            elif iid and kind == 2 and iid in t10_row:   # kind 2 = a drop table rolled as the reward
                for w, it in reward_table(iid):
                    src.append((it, 'Mission reward', mname, f'random from table {iid:#x} ({w:g}%), reward type {cond}'))
                reward_tables.add(iid)

    forge = table(26, 0x54)
    for rec in forge:
        iid, mid = u32(rec, 0x48), u32(rec, 0x50)
        base = [u32(rec, 0x08 + 8 * k, 2) for k in range(4)]
        extra = [u32(rec, 0x28 + 8 * k, 2) for k in range(4)]
        mats = [f'{BASE_MATERIAL.get(t, f"material type {t}")} x{q}' for t, q in base if q]
        mats += [f'{name(m)} x{q}' for m, q in extra if m not in (0, 0xFFFFFFFF)]
        unlock = f'Unlocked by {mis_name(mid)}' if mid else 'Available from the start'
        src.append((iid, 'Forge', unlock, ', '.join(mats)))

    forge_items = {u32(r, 0x48) for r in forge}
    for rec in table(39, 0x2C):
        iid = u32(rec, 0)
        if iid not in forge_items:
            mids = [m for m in u32(rec, 0x20, 2) if m]
            src.append((iid, 'Shop', f'Unlocked by {mis_name(mids[0])}' if mids else 'Available from the start', ''))

    for rec in table(41, 0x80):
        clan = text.get(u32(rec, 4))
        for k in range(5):
            iid, w = u32(rec, 0x54 + 8 * k, 2)
            if iid:
                src.append((iid, 'Clan reward', clan, f'weight {w}'))

    for rec in table(48, 0x14):
        if u32(rec, 0xC):
            src.append((u32(rec, 0xC), 'Soul Core table (48)', text.get(u32(rec, 4)), ''))

    for rec in table(55, 0x14):
        if u32(rec, 0x10):
            src.append((u32(rec, 0x10), 'Yokai material table (55)', text.get(u32(rec, 0xC)), ''))

    for rec in table(42, 0x24):
        for off in (4, 0x10):
            if u32(rec, off):
                src.append((u32(rec, off), 'Other table (42)', f'group {u32(rec, 0):#x}', ''))

    for r in csv.DictReader(open('data/drop_sources.csv', encoding='utf-8')):
        pct = float(r['list_chance_pct']) * float(r['item_weight_pct']) / 100
        flag = f" (flag {r['list_flag']})" if r['list_flag'] != '0' else ''
        src.append((int(r['item_id'], 16), 'Enemy drop', r['character'],
                    (f'{pct:.2f}%' if pct else 'special rule (0% roll)') + flag))
    for r in csv.DictReader(open('data/revenants.csv', encoding='utf-8')):
        if r['slot'] != 'consumable':
            src.append((int(r['item_id'], 16), 'Revenant gear', r['revenant'] or f"row {r['revenant_row']}",
                        r['mission']))
    # map placements (corpses, chests, pickups; data/placements.csv from build_placements.py)
    placed_tables = set()
    for r in csv.DictReader(open('data/placements.csv', encoding='utf-8')):
        placed_tables |= {int(t, 16) for t in r['table_ids'].split()}
        for iid in r['item_ids'].split():
            src.append((int(iid, 16), 'Placed in maps', r['missions'] or f"map {r['map_key']}", f"row {r['row']}"))
    # what the scripts actually give or drop (tools/build_scripts.py, disassembled scripts)
    script_tables = set()
    if os.path.exists('data/script_sources.csv'):
        for r in csv.DictReader(open('data/script_sources.csv', encoding='utf-8')):
            iid = int(r['item_id'], 16)
            if r['drop_table'].startswith('0x'):
                script_tables.add(int(r['drop_table'], 16))
            if iid < 0x5E:   # random gear generator
                continue
            chance = f", {r['chance_pct']}%" if r['chance_pct'] and r['chance_pct'] != '100.0' else ''
            target = f", {r['target']}" if r['target'] else ''
            src.append((iid, 'Script', r['mission_or_script'], f"{r['how']}{chance}{target} ({r['function']})"))
    for r in csv.DictReader(open('data/unreferenced_drop_tables.csv', encoding='utf-8')):
        iid = r.get('item_id')
        if iid and int(r['drop_table'], 16) not in script_tables | placed_tables | reward_tables:
            src.append((int(iid, 16), 'Unused drop table', r.get('drop_table', ''), 'no character, map or script uses it'))

    # slot 15 effect lists (meaning unknown: not the in-game fixed effects, which are in the item record)
    eff12 = {u32(r, 0): r for r in table(12, 0x44)}
    var13 = {k: u32(table(13, 0x104)[row], 0) >> 16 for k, row in load_idmap('dumps/idmap_1E96ED8.bin').items()}
    fixed = defaultdict(list)
    for rec in table(15, 0x5C):
        iid = u32(rec, 0)
        for k in range(5):
            var, val = u32(rec, 0x24 + 8 * k, 2)
            if var:
                e = eff12.get(var13.get(var))
                fixed[iid].append(f'{text.get(u32(e, 0x24)) if e else f"effect {var:#x}"} {val}')

    stats = item_stats(text, eff12, var13)
    os.makedirs('data', exist_ok=True)
    with open('data/item_stats.csv', 'w', newline='', encoding='utf-8') as f:
        cols = ['fixed_effects', 'attack_lv190_est', 'scaling', 'break', 'block']
        w = csv.writer(f)
        w.writerow(['item_id', 'item', 'category'] + cols)
        for iid, st in sorted(stats.items(), key=lambda x: name(x[0])):
            w.writerow([f'{iid:#06x}', name(iid), items.get(iid, {}).get('category', '?')] + [st.get(c, '') for c in cols])
    with open('data/item_sources.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['item_id', 'item', 'category', 'source_type', 'source', 'detail'])
        for iid, t, s, det in sorted(src, key=lambda x: (name(x[0]), x[1], x[2])):
            w.writerow([f'{iid:#06x}', name(iid), items.get(iid, {}).get('category', '?'), t, s, det])

    with open('data/slot15_effects.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['item_id', 'item', 'category', 'slot15_effects'])
        for iid in sorted(fixed, key=name):
            w.writerow([f'{iid:#06x}', name(iid), items.get(iid, {}).get('category', '?'), '; '.join(fixed[iid])])

    by_item = defaultdict(lambda: defaultdict(set))
    for iid, t, s, _ in src:
        by_item[iid][t].add(s)
    gear = {'Head', 'Chest', 'Hands', 'Legs', 'Feet', 'Accessory / charm', 'Soul Core', 'Sword', 'Dual Swords',
            'Spear', 'Axe', 'Kusarigama', 'Odachi', 'Tonfa', 'Hatchets', 'Switchglaive', 'Splitstaff', 'Fists',
            'Bow', 'Rifle?', 'Hand Cannon'}
    # the same item name often has several ids (starter gear, story copies, ...): judge by name as well
    by_name = defaultdict(lambda: defaultdict(set))
    for iid, it in items.items():
        if it['name'] not in ('', 'Unnamed Item'):
            for t, v in by_item.get(iid, {}).items():
                by_name[(it['name'], it['category'])][t] |= v
    rows = []
    for iid, it in items.items():
        s = by_item.get(iid, {})
        ns = by_name.get((it['name'], it['category']), {})
        obtainable = {t for t in ns if t not in ('Revenant gear', 'Unused drop table')}
        if not ns:
            verdict = 'no known source'
        elif not obtainable and 'Revenant gear' in ns:
            verdict = 'revenant only'
        elif not obtainable:
            verdict = 'only in unused drop table'
        elif len(set().union(*(v for t, v in ns.items() if t in obtainable))) == 1:
            verdict = 'single source'
        else:
            verdict = ''
        if verdict and not s and ns:
            verdict += ' (via another id)'
        elif not verdict and not s:
            verdict = 'this id has no source (name obtainable via another id)'
        rows.append([it['id'], it['name'], it['category'], it['icon'], verdict,
                     '; '.join(f'{t}: {len(v)}' for t, v in sorted(s.items())),
                     ' | '.join(f'{t}: ' + ', '.join(sorted(v))[:150] for t, v in sorted(s.items())),
                     stats.get(iid, {}).get('fixed_effects', '')])
    rank = lambda v: (0 if v.startswith('no known') else 1 if v.startswith(('revenant', 'only in')) else
                      2 if v.startswith('single') else 3 if v else 4)
    rows.sort(key=lambda r: (rank(r[4]), r[2] not in gear, r[2], r[1]))
    with open('data/item_source_summary.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['id', 'name', 'category', 'icon', 'verdict', 'source_counts', 'sources', 'fixed_effects'])
        w.writerows(rows)
    from collections import Counter
    named_gear = [r for r in rows if r[1] not in ('', 'Unnamed Item') and r[2] in gear]
    print(f'{len(src)} source lines; {len(fixed)} items with fixed effects')
    print('named gear verdicts:', Counter(r[4] or 'several sources' for r in named_gear))


if __name__ == '__main__':
    main()
