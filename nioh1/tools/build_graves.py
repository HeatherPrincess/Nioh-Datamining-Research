"""Revenant graves of Nioh 1: who, where (mission + position), how they died, gear and items.

slot 9 (376 x 0x134):
  +0x00 u32 id, +0x04 name text (group 1; '^01~RED~' prefix = named NPC grave), +0x08 killer text,
  +0x0C cause of death text ('Cut down by %ls' takes the killer), +0x10 f32 x, y, z, +0x1C f32 facing,
  +0x24 i32 grave level offset, +0x28 i32 gear level offset. RVA 8AFC90 builds the fighter: with L = mission
  level (mission u16 +0x0A, game state +0x118), grave level = min(750, B + +0x24) where B = L if L <= 230, else
  int((L - 230) * 0.6 + 230); gear / stat level = L + +0x28 (stats capped at 750). Verified in game on all five
  difficulties: Isuke the Brick (-2) in Isle of Demons (5/180/470/720/970) shows 3/178/372/522/672.
  +0x30..+0x4C stat values, +0x58 + 20*k gear slot k: (u32 item, u32 a, u32 b, u32 c, u32 d); slots Melee 1,
  Melee 2, Ranged, Head, Chest, Hands, Legs, Feet. b looks like a rarity-table id (mission rewards use the same
  1..22 range) but the table is not decoded, so quality is shown raw.
  +0xF0 .. +0x12C u32 item ids (written as ids): consumables (Elixir, Power Pill, Dung Ball, ...), overlapping the last gear
  slot's c / d.
Gear rarity (RVA A92FC0, called per gear slot from the grave builder RVA 8AFC90; a gear slot is really
  (u32 kind, u32 preset key, u32 item, u32 a, u32 b) from +0x50, so "b" is the rarity table index):
  1. Divine first: rand(0..10000) < mission +0x54 (Isle of Demons: Strong 50, Demon 300, Wise 1800, Nioh 4800;
     plus a player bonus RVA 8EE400, not counted) and a progress flag (game +0x16921D) is set.
  2. else r = floor + rand * (10001 - floor), floor = curve(mission +0x50) (RVA A81A50: 50 per point to 10, then
     35 to 50, 20 to 100, 10 to 200, then 7, 5, 4, 3, 2 per point per 100; Strong 40 -> 1550). r walks table[b]
     at RVA 1235010 (difficulty 1-2) or RVA 12351E0 (difficulty 3+); beyond the weights -> Common; the Divine
     share without the flag -> Exotic.
  3. a Divine piece becomes Ethereal (rarity 5) on difficulty 4 / 5 if rand < 800 / 900 x player multiplier
     and at least two of three flags (DLC?) are set.
  Checked against the user's Isuke the Brick screenshots (table 18) on all five difficulties: the rarities fit.
Gear item level (same function): level = clamp(G + roll, 1, 150) + min(B + roll, cap), G = mission level + record
  +0x28 (grave gear offset), B = mission u16 +0x0C (gear bonus: Isle of Demons 0 / 0 / 18 / 68 / 118), cap = 0 / 0 /
  50 / 100 / 150 by difficulty (RVA 814440); so 300 at most. Each roll uses the table at RVA 12353B0 [slot "a"]
  (5 weights: -3, -2..-1, -1..+1, +1..+2, +3; RVA A96610 for the 150 part, RVA A971F0 for the bonus part).
Grave level cap 750 is a constant in .rdata (RVA 11FCF2C), applied in RVA 8AFC90.
The record has no mission id. Mission scripts (archive_08) push the ids of their graves as constants
(opcode 0x0029): an id found in at most 6 scripts gives the grave's missions (mission -> script from
tools/placement_ids.mission_scripts(); mission +0x1A8 alone is off by one file for most missions).

usage: python tools/build_graves.py   (needs dumps/, extracted/archive_08)
writes data/graves.csv, data/mission_levels.csv, data/mission_ids.csv (id, row, name, difficulty 1-5, level)
"""
import collections
import csv
import glob
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import n1lib
import placement_ids

ROOT = n1lib.ROOT
SLOTS = ['Melee 1', 'Melee 2', 'Ranged', 'Head', 'Chest', 'Hands', 'Legs', 'Feet']
DIFF = {1: 'Samurai', 2: 'Strong', 3: 'Demon', 4: 'Wise', 5: 'Nioh'}
EXE = 'D:/ClaudeAiResources/GhidraProjects/Nioh1/input/nioh_dump.exe'  # runtime dump: file offset = RVA
RARITY_LOW, RARITY_HIGH = 0x1235010, 0x12351E0  # 5 u32 weights per table (Common..Divine): difficulty 1-2 / 3+


def main():
    T = n1lib.Text()
    n4, d4 = n1lib.table(4)
    items = {struct.unpack_from('<I', d4, 8 + 0x130 * r)[0]: T(struct.unpack_from('<I', d4, 8 + 0x130 * r + 8)[0])
             for r in range(n4)}
    n, d = n1lib.table(9)
    ids = {struct.unpack_from('<I', d, 8 + 0x134 * r)[0] for r in range(n)} - {0}

    nm, tm = n1lib.table(0)
    script_missions = collections.defaultdict(list)
    # mission -> script, corrected with the placement ids (tools/placement_ids.py): the +0x1A8 link via file
    # names points one script too far for most missions (the old manual "Guardian Spirit -> Isle of Demons" fix)
    for sha, rs in placement_ids.script_missions().items():
        for r in rs:
            o = 8 + 0x23C * r
            name = (T(struct.unpack_from('<I', tm, o + 0x1BC)[0]) or '').strip()
            diff = DIFF.get(struct.unpack_from('<I', tm, o + 0x10)[0], '')
            if name:
                script_missions[sha].append((name, diff))
    # mission level shown on the mission card = mission record u16 +0x0A (RVA 879A14 copies it to game state
    # +0x118 when the mission loads; the Abyss-style branch uses the table at RVA 8B6350 instead)
    mlevel = {}
    for r in range(nm):
        o = 8 + 0x23C * r
        name = (T(struct.unpack_from('<I', tm, o + 0x1BC)[0]) or '').strip()
        diff = struct.unpack_from('<I', tm, o + 0x10)[0]
        if name and 1 <= diff <= 5 and (name, diff) not in mlevel:
            mlevel[(name, diff)] = struct.unpack_from('<H', tm, o + 0x0A)[0]
    names = sorted({n for n, _ in mlevel})
    with open(os.path.join(ROOT, 'data', 'mission_ids.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['mission_id', 'row', 'name', 'difficulty', 'level'])
        for r in range(nm):
            o = 8 + 0x23C * r
            w.writerow([f'{struct.unpack_from("<I", tm, o)[0]:#x}', r,
                        (T(struct.unpack_from('<I', tm, o + 0x1BC)[0]) or '').strip(),
                        struct.unpack_from('<I', tm, o + 0x10)[0], struct.unpack_from('<H', tm, o + 0x0A)[0]])
    with open(os.path.join(ROOT, 'data', 'mission_levels.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['mission'] + [DIFF[k] for k in range(1, 6)])
        for nme in names:
            w.writerow([nme] + [mlevel.get((nme, k), '') for k in range(1, 6)])
    # grave gear rarity (RVA A92FC0, see the docstring): per-mission rarity floor parameter (+0x50) and Divine
    # chance (+0x54), and the two weight tables from the exe
    with open(os.path.join(ROOT, 'data', 'mission_rarity.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['mission', 'difficulty', 'floor_param', 'divine_per_10000', 'gear_bonus'])
        seen = set()
        for r in range(nm):
            o = 8 + 0x23C * r
            name = (T(struct.unpack_from('<I', tm, o + 0x1BC)[0]) or '').strip()
            diff = struct.unpack_from('<I', tm, o + 0x10)[0]
            if name and 1 <= diff <= 5 and (name, diff) not in seen:
                seen.add((name, diff))
                w.writerow([name, diff] + list(struct.unpack_from('<2I', tm, o + 0x50))
                           + [struct.unpack_from('<H', tm, o + 0x0C)[0]])
    exe = open(EXE, 'rb').read()
    with open(os.path.join(ROOT, 'data', 'rarity_tables.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['set', 'table', 'common', 'uncommon', 'rare', 'exotic', 'divine'])
        for name, rva in (('low', RARITY_LOW), ('high', RARITY_HIGH)):
            for k in range(30):
                w.writerow([name, k] + list(struct.unpack_from('<5I', exe, rva + 20 * k)))
    in_scripts = collections.defaultdict(set)
    for f in glob.glob(os.path.join(ROOT, 'extracted', 'archive_08', '*.bin')):
        b = open(f, 'rb').read()
        sha = os.path.basename(f)[6:46]
        for o in range(0, len(b) - 6, 2):
            if b[o:o + 2] == b'\x29\x00':
                v = struct.unpack_from('<I', b, o + 2)[0]
                if v in ids and v > 0x400:
                    in_scripts[v].add(sha)

    rows = []
    for r in range(n):
        o = 8 + 0x134 * r
        rid, name_t, killer_t, cause_t = struct.unpack_from('<4I', d, o)
        if not rid:
            continue
        raw = T(name_t) or ''
        name = raw.replace('^01~RED~', '') or '(no name)'
        killer = re.sub(r'\^\d\d~[A-Z]+~', '', T(killer_t) or '')
        cause = re.sub(r'\^\d\d~[A-Z]+~', '', (T(cause_t) or '').replace('%ls', killer or '?'))
        x, y, z, face = struct.unpack_from('<4f', d, o + 0x10)
        off_a, off_b = struct.unpack_from('<2i', d, o + 0x24)
        missions, diffs = [], collections.defaultdict(list)
        shas = in_scripts.get(rid, set())
        if len(shas) <= 6:
            for sha in shas:
                for mname, diff in script_missions.get(sha, []):
                    if mname not in missions:
                        missions.append(mname)
                    if diff and diff not in diffs[mname]:
                        diffs[mname].append(diff)
        gear = []
        for k in range(8):
            it, a, b, c, dd = struct.unpack_from('<5I', d, o + 0x58 + 20 * k)
            if it:
                gear.append(f'{SLOTS[k]}:{it:#x}:{a}:{b}')
        cons = []
        for p in range(0xF0, 0x130, 4):
            v = struct.unpack_from('<I', d, o + p)[0]
            if v in items and v and items[v] and f'{v:#x}' not in cons:
                cons.append(f'{v:#x}')
        rows.append([f'{rid:#x}', r, name, 'npc' if raw.startswith('^01~RED~') else '', killer, cause,
                     round(x, 1), round(y, 1), round(z, 1), off_a, off_b,
                     ' / '.join(missions),
                     ' / '.join(f'{m}: {", ".join(v)}' for m, v in diffs.items()),
                     ' | '.join(gear), ' | '.join(cons)])
    # the table is ordered by area: an unlinked grave between two linked graves (at most 6 rows away each side)
    # that share a mission is probably in that mission too
    linked = [i for i, x in enumerate(rows) if x[11]]
    guess = {}
    for i, x in enumerate(rows):
        if x[11] or x[6] == 0.0 and x[8] == 0.0:
            continue
        before = [j for j in linked if j < i and i - j <= 6]
        after = [j for j in linked if j > i and j - i <= 6]
        if before and after:
            common = [m for m in rows[before[-1]][11].split(' / ') if m in rows[after[0]][11].split(' / ')]
            if common:
                guess[i] = ' / '.join(common)
    for i, x in enumerate(rows):
        x.insert(12, guess.get(i, ''))
    with open(os.path.join(ROOT, 'data', 'graves.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['revenant_id', 'row', 'name', 'kind', 'killer', 'cause', 'x', 'y', 'z', 'offset_a', 'offset_b',
                    'missions', 'likely_missions', 'difficulties', 'gear', 'items'])
        w.writerows(rows)
    print(f'graves.csv: {len(rows)} graves, {sum(1 for r in rows if r[11])} with a mission, {len(guess)} more likely')


if __name__ == '__main__':
    main()
