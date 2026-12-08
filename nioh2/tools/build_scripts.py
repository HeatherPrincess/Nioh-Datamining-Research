"""Items that Nioh 2 scripts give or make drop, from the disassembled scripts.

Uses the script reader shared with Nioh 1 (nioh1/tools/mudscript.py; the format and VM are the
same, all 1,339 Nioh 2 scripts decode). Only code that can run counts (library "Function::*" code is followed from
the script's own functions). Calls read, with constant arguments:
  Character::AddDropTable(placement, drop table)        an enemy of the mission drops the table
      (also inside Function::AddDropForYokaiBoss / AddDropForHumanBoss: the boss of the mission)
  Character::AddDropTableShiguruiPercent((revenant, table, chance /10000))   beating that revenant
  Character::AddDropFixItem(character, preset gear)     a fixed drop (slot 15 preset gear, +0 item)
  Character::SetFallKillGetItem(placement, item)        item for that enemy (falling kill / key events)
  Item::AddItem(item, [count], flag)                    given directly (NPC talk, events)
  Item::AddEquipment(preset gear, flag, flag)           gear given directly (NPC talk)
  Item::RandomDrop(chance /10000, table, ...)           breakable object / gadget drop
  Mujina::DropItemTable(chance /10000, table, ...)      Mujina (Sudama) drop
Not listed: debug functions, and Item::AddItem / AddEquipment in setup_mission, Function::ElixerReset* and
Function::Setup_Equipment_Slot2 (Dojo / tutorial loadouts).

Mission labels come from placement_ids.mission_scripts() (+0x1DC corrected: where checked, the script a mission
runs is the file after the linked one).

usage: python tools/build_scripts.py   -> data/script_sources.csv
"""
import collections
import csv
import glob
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import placement_ids
from build_items import Text, load_idmap
from mudscript import GENERIC, Script

GENERATOR_MAX = 0x5E
LOADOUT = ('setup_mission', 'Function::ElixerReset', 'Function::Setup_Equipment_Slot2')


def table(slot, rs):
    d = open(f'dumps/table_{slot:02d}.bin', 'rb').read()
    n = struct.unpack_from('<I', d, 4)[0]
    return [d[8 + r * rs:8 + (r + 1) * rs] for r in range(n)]


def main():
    text = Text()
    items = {int(r['id'], 16): r['name'] or f"({r['category']} {r['id']})" for r in csv.DictReader(
        open('data/items.csv', encoding='utf-8'))}
    t10, m10 = table(10, 0x68), load_idmap('dumps/idmap_1E96A98.bin')
    t15, m15 = table(15, 0x5C), load_idmap('dumps/idmap_1E96AF8.bin')
    revs = {int(r['revenant_id'], 16): r['grave_name'] for r in csv.DictReader(
        open('data/revenant_list.csv', encoding='utf-8'))}
    mis = open('dumps/table_00.bin', 'rb').read()
    mission_names = collections.defaultdict(list)
    for n, rows in placement_ids.script_missions().items():
        for r in rows:
            name = text.get(struct.unpack_from('<I', mis, 8 + r * 0x294 + 0x1E4)[0]) or ''
            if name and name not in mission_names[n]:
                mission_names[n].append(name)

    def drops(tid):
        """[(item id or generator, weight %, qty)] of a drop table id."""
        if tid < GENERATOR_MAX:
            return [(tid, 100.0, '')]
        if tid not in m10:
            return []
        rec = t10[m10[tid]]
        out = []
        for e in range(5):
            w, lo, hi, iid = struct.unpack_from('<4I', rec, 0x18 + 16 * e)
            if iid:
                out.append((iid, w / 100, f'{lo}-{hi}' if lo != hi else lo))
        return out

    def preset(pid):
        return struct.unpack_from('<I', t15[m15[pid]], 0)[0] if pid in m15 else None

    rows, seen = [], set()

    def add(it, tag, label, fn, how, target, tid, w, qty, chance):
        name = items.get(it) if it >= GENERATOR_MAX else f'random gear (generator {it:#x})'
        row = [f'{it:#06x}', name or f'{it:#x}', tag, label, fn, how, target, tid, w, qty, chance]
        if row not in rows:
            rows.append(row)

    for arc in ('08', '17', '18', '15', '06'):
        for f in sorted(glob.glob(os.path.join('extracted', f'archive_{arc}', '*.bin'))):
            b = open(f, 'rb').read()
            if not b.startswith(b'\x182011'):
                continue
            sha = os.path.basename(f)[6:46]
            if sha in seen:   # archive_17 and archive_18 share files
                continue
            seen.add(sha)
            num = int(os.path.basename(f)[:5])
            tag = f'{arc}/{num:05d}'
            s = Script(b)
            body, live = s.live_calls()
            if arc == '08':
                label = ' / '.join(mission_names.get(num, [])) or f'mission script {num:05d}, used by no named mission'
            else:
                label = 'object script ' + (', '.join(x for x in s.strings if x not in GENERIC)[:60] or f'{num:05d}')
            for fn, cl in body.items():
                if fn not in live or 'debug' in fn.lower():
                    continue
                for _, callee, args in cl:
                    def c(i):
                        a = args[i] if i < len(args) else None
                        return a if isinstance(a, int) and not isinstance(a, bool) else None
                    if callee == 'Character::AddDropTable' and c(1) is not None:
                        boss = fn.startswith('Function::AddDropFor')
                        how = 'boss drop (script)' if boss else 'enemy drop (script)'
                        who = 'the mission boss' if boss else ('' if c(0) is None else f'placement {c(0)}')
                        for it, w, qty in drops(c(1)):
                            add(it, tag, label, fn, how, who, f'{c(1):#x}', w, qty, w)
                    elif callee == 'Character::AddDropTableShiguruiPercent' and args and isinstance(args[0], tuple):
                        rid, tid, val = args[0][:3]
                        for it, w, qty in drops(tid):
                            add(it, tag, label, fn, 'revenant drop (script)', revs.get(rid, f'{rid:#x}'),
                                f'{tid:#x}', w, qty, round(val / 100 * w / 100, 3))
                    elif callee == 'Character::AddDropFixItem' and c(1) is not None and preset(c(1)):
                        add(preset(c(1)), tag, label, fn, 'fixed drop (script)', '', f'preset {c(1):#x}', '', 1, 100.0)
                    elif callee == 'Character::SetFallKillGetItem' and c(1) in items:
                        add(c(1), tag, label, fn, 'enemy drop (script)', f'placement {c(0)}', '', '', 1, 100.0)
                    elif callee == 'Item::AddItem' and c(0) in items and not fn.startswith(LOADOUT):
                        add(c(0), tag, label, fn, 'given (script)', '', '', '', c(1) or 1, 100.0)
                    elif callee == 'Item::AddEquipment' and c(0) is not None and preset(c(0)) \
                            and not fn.startswith(LOADOUT):
                        add(preset(c(0)), tag, label, fn, 'given (script)', '', f'preset {c(0):#x}', '', 1, 100.0)
                    elif callee in ('Item::RandomDrop', 'Mujina::DropItemTable'):
                        chance, tid = c(0), c(1)
                        if tid is None or (tid not in m10 and tid >= GENERATOR_MAX):
                            chance, tid = None, c(0)
                        if tid is None or (tid not in m10 and tid >= GENERATOR_MAX):
                            continue
                        how = 'object drop (script)' if callee == 'Item::RandomDrop' else 'Mujina drop (script)'
                        for it, w, qty in drops(tid):
                            add(it, tag, label, fn, how, '', f'{tid:#x}', w, qty,
                                round(chance / 100 * w / 100, 3) if chance is not None else '')
    with open('data/script_sources.csv', 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['item_id', 'item', 'script', 'mission_or_script', 'function', 'how', 'target', 'drop_table',
                    'weight_pct', 'qty', 'chance_pct'])
        w.writerows(rows)
    print(f'script_sources.csv: {len(rows)} rows, {len({r[0] for r in rows})} items')


if __name__ == '__main__':
    main()
