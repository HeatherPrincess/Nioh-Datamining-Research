"""Items that scripts give or make drop, read from the disassembled scripts (tools/mudscript.py).

Every compiled script (archive_08 mission scripts, archives 01/15/17/18 gadget and object scripts) is
disassembled; calls to these natives with constant arguments are listed:
  Character::AddDropTable(placement, drop table)        an enemy placed in the mission drops the table
  Character::AddDropTableShigurui(placement, table)     same, for a revenant placement
  Character::SetEnemyDropIDShigurui(placement, list)    a revenant placement uses this drop list (slot 30)
  Character::AddDropTableShiguruiPercent((revenant id, table, chance /10000))   beating that revenant
  Item::AddItem(item, [count], flag)                    given directly (NPC talk, event)
  Item::RandomDrop(chance /10000, table, ...)           breakable object / gadget drop
  Mujina::DropItemTable(chance /10000, table, ...)      Sudama ("mujina") drop, object script mujina_success_drop
  Character::AddDropTableAllMujina(table)               every Sudama in that mission drops the table
Item::Placement / Function::ItemPlacementWithChimi(placement id) only switch on map placements
(data/placements.csv); voice, effect, character and gadget ids that happen to equal item ids are ignored.
  Function::AddDropTableMugenNPC                        Abyss special NPCs: White Ochoko Cup + 6% random gear
                                                        (its body is read like any other function)
Not listed: debug functions, and Item::AddItem in setup_mission / Function::ElixerReset* (Dojo and tutorial
loadouts, taken away after the mission). Only code that can run counts: library functions ("Function::*", compiled into every script) are followed
from the script's own functions and from function names passed as strings (Script::Create); unused library
code is skipped. The old raw scan (any pushed number that matched a table id) listed the White Ochoko Cup
for every mission because of the unused library copy of Function::AddDropTableMugenNPC.

usage: python tools/build_scripts.py   (after build_data.py / build_placements.py)
writes data/script_sources.csv and data/revenant_script_drops.csv
"""
import collections
import csv
import glob
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import n1lib
import placement_ids
from mudscript import GENERIC, Script, calls, live_functions

ROOT = n1lib.ROOT

DISPLAY = {'The Endless Tower': 'The Abyss (The Endless Tower)'}   # the Abyss floor scripts' mission name


def main():
    T = n1lib.Text()
    n4, d4 = n1lib.table(4)
    items = {}
    for r in range(n4):
        o = 8 + 0x130 * r
        items[struct.unpack_from('<I', d4, o)[0]] = (T(struct.unpack_from('<I', d4, o + 8)[0]) or '').strip()
    m10, (n10, t10) = n1lib.idmap(10), n1lib.table(10)
    m30, (n30, t30) = n1lib.idmap(30), n1lib.table(30)
    n9, t9 = n1lib.table(9)
    revs = {}
    for r in range(n9):
        o = 8 + 0x134 * r
        rid = struct.unpack_from('<I', t9, o)[0]
        if rid:
            revs[rid] = (T(struct.unpack_from('<I', t9, o + 4)[0]) or '').replace('^01~RED~', '') or '(no name)'

    def iname(i):
        return items.get(i) or f'{i:#x}'

    def table(tid):
        """[(item id, weight %, qty)] of a drop table; a generator (< 0x100) is one random-gear row."""
        if tid < 0x100:
            return [(tid, 100.0, '')]
        if tid not in m10:
            return []
        o = 8 + 0x78 * m10[tid]
        out = []
        for k in range(5):
            w, lo, hi, it = struct.unpack_from('<4I', t10, o + 0x28 + 16 * k)
            if it:
                out.append((it, w / 100, f'{lo}-{hi}' if lo != hi else lo))
        return out

    def drop_list(lid):
        """[(chance %, table id)] of a drop list (slot 30); u16 base chance /10000, see build_data.list_entries."""
        o = 8 + 0x13C * m30[lid]
        out = []
        for i in range(24):
            base, typ, mx, cond, tid = struct.unpack_from('<4HI', t30, o + 0x1C + 12 * i)
            if tid:
                out.append((base / 100, tid))
        return out

    # mission -> script, corrected with the placement ids (tools/placement_ids.py; mission +0x1A8 alone is off
    # by one script for most missions)
    nm, tm = n1lib.table(0)
    script_missions = collections.defaultdict(list)
    unnamed_missions = collections.defaultdict(set)
    for sha, rs in placement_ids.script_missions().items():
        for r in rs:
            o = 8 + 0x23C * r
            name = (T(struct.unpack_from('<I', tm, o + 0x1BC)[0]) or '').strip()
            name = DISPLAY.get(name, name)
            if name and name not in script_missions[sha]:
                script_missions[sha].append(name)
            elif not name:
                unnamed_missions[sha].add(struct.unpack_from('<I', tm, o)[0])

    rows, rev_rows, seen = [], [], set()

    def add(it, tag, label, fn, how, target, tid, w, qty, chance):
        rows.append([f'{it:#x}', iname(it) if it >= 0x100 else f'random gear (generator {it:#x})', tag, label, fn,
                     how, target, tid, w, qty, chance])

    for arc in ('08', '17', '18', '15', '01', '06'):
        for f in sorted(glob.glob(os.path.join(ROOT, 'extracted', f'archive_{arc}', '*.bin'))):
            b = open(f, 'rb').read()
            if not b.startswith(b'\x182011'):
                continue
            sha = os.path.basename(f)[6:46]
            if sha in seen:  # archive_17 and archive_18 share files
                continue
            seen.add(sha)
            s = Script(b)
            num = os.path.basename(f)[:5]
            tag = f'{arc}/{num}'
            funcs = s.functions()
            body = {n: list(calls(s, a, e)) for n, a, e in funcs}
            graph = {n: [c for _, c, _ in cl] for n, cl in body.items()}
            live = live_functions(s, funcs, graph)
            if arc == '08':
                label = ' / '.join(script_missions.get(sha, [])) or (
                    'unnamed mission ' + ' / '.join(f'{m:#x}' for m in sorted(unnamed_missions[sha]))
                    if sha in unnamed_missions else f'mission script {num}, used by no mission')
            else:
                label = 'object script ' + (', '.join(x for x in s.strings if x not in GENERIC)[:60] or num)
            for fn, cl in body.items():
                if fn not in live or 'debug' in fn.lower():
                    continue
                for _, callee, args in cl:
                    c = lambda i: args[i] if i < len(args) and isinstance(args[i], int) and \
                        not isinstance(args[i], bool) else None  # noqa: E731
                    if callee in ('Character::AddDropTable', 'Character::AddDropTableShigurui') and c(1) is not None:
                        tid = c(1)
                        who = 'var' if c(0) is None else f'placement {c(0)}'
                        if fn == 'Function::AddDropTableMugenNPC':
                            how, who = 'Abyss special NPC drop', 'special NPC'
                            chance = 6.0 if tid < 0x100 else 100.0   # GetRand(100) <= 5
                        else:
                            how = 'enemy drop (script)' if callee.endswith('Table') else 'revenant drop (script)'
                            chance = 100.0
                        for it, w, qty in table(tid):
                            add(it, tag, label, fn, how, who, f'{tid:#x}', w, qty, round(chance * w / 100, 3))
                    elif callee == 'Character::SetEnemyDropIDShigurui' and c(1) in m30:
                        lid = c(1)
                        for lc, tid in drop_list(lid):
                            for it, w, qty in table(tid):
                                add(it, tag, label, fn, 'revenant drop list (script)', f'placement {c(0)}',
                                    f'{lid:#x}/{tid:#x}', w, qty, round(lc * w / 100, 3))
                    elif callee == 'Character::AddDropTableShiguruiPercent' and args and isinstance(args[0], tuple):
                        rid, tid, val = args[0][:3]
                        for it, w, qty in table(tid):
                            add(it, tag, label, fn, 'revenant drop (script)', revs.get(rid, f'{rid:#x}'),
                                f'{tid:#x}', w, qty, round(val / 100 * w / 100, 3))
                            rev_rows.append([f'{it:#x}', iname(it), f'{rid:#x}', revs.get(rid, ''), f'{tid:#x}', w,
                                             val / 100, ' / '.join(script_missions.get(sha, [])), num])
                    elif callee == 'Item::AddItem' and c(0) is not None and c(0) in items and                             fn != 'setup_mission' and not fn.startswith('Function::Elixer'):  # mission loadouts
                        qty = c(1) if c(1) is not None else 1
                        add(c(0), tag, label, fn, 'given (script)', '', '', '', qty, 100.0)
                    elif callee in ('Item::RandomDrop', 'Mujina::DropItemTable') and c(0) is not None                             and c(1) is not None:
                        how = 'object drop (script)' if callee == 'Item::RandomDrop' else 'Sudama drop (script)'
                        for it, w, qty in table(c(1)):
                            add(it, tag, label, fn, how, '', f'{c(1):#x}', w, qty, round(c(0) / 100 * w / 100, 3))
                    elif callee == 'Character::AddDropTableAllMujina' and c(0) is not None:
                        for it, w, qty in table(c(0)):
                            add(it, tag, label, fn, 'Sudama drop (script)', 'every Sudama in the mission',
                                f'{c(0):#x}', w, qty, w)
    uniq = []
    for r in rows:
        if r not in uniq:
            uniq.append(r)
    rev_uniq = []
    for r in rev_rows:
        if r not in rev_uniq:
            rev_uniq.append(r)
    for name, header, data in [
            ('script_sources.csv', ['item_id', 'item', 'script', 'mission_or_script', 'function', 'how', 'target',
                                    'drop_table', 'weight_pct', 'qty', 'chance_pct'], uniq),
            ('revenant_script_drops.csv', ['item_id', 'item', 'revenant_id', 'revenant', 'drop_table',
                                           'table_weight_pct', 'chance_pct', 'missions', 'script'], rev_uniq)]:
        with open(os.path.join(ROOT, 'data', name), 'w', newline='', encoding='utf-8') as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(data)
        print(f'{name}: {len(data)} rows')


if __name__ == '__main__':
    main()
