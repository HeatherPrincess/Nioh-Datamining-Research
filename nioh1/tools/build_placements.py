"""Item placements (chests, corpses, pickups) and enemy spawns of every Nioh 1 map, from archive_03.

archive_03 holds the game's tables, scrambled like Nioh 2's map files: every byte that is not 0 and not equal to
the key byte is XORed with KEY[pos % 16]; the first 32 bytes are a (zeroed) prefix. KEY is in the exe.
Decoded files = table blobs (u32 ?, u32 count, records), e.g. entry 0 = the mission table.

Linking (found 2026-12-05 with the player in Isle of Demons):
  - the loaded placement table object holds its file's SHA-256 name; exe table at RVA 0x17BF3C0
    (u64 pointer to a record, u64 map key) gives, per key, a record with three 0x50-byte strings, the third being
    the archive file name (as in extracted/archive_03/NNNNN_<name>.bin)
  - mission (slot 0) +0x1B4 = map key of its item placements, +0x1AC = map key of its enemy placements
Item placement record (0x144; table slot 5 while loaded; script Gadget::GetPlacementItemPosition RVA 896C50):
  +0 xyz, +0xC rotation, +0x18 gadget model, +0x1C placement id, +0x20 state/type,
  list A: 8 x (u32 id, u32 qty min, u32 qty max, u32 chance %) from +0x58 (every placement has entry 0 =
          generator 0x28, skipped here),
  list B: 8 x (u32 weight /10000, u32 ?, u32 id) from +0xDC.
  ids: item, drop table (slot 10), generator (< 0x100: random gear), or preset gear (slot 15, fixed effects).
Enemy placement record (0x8C): +0 character id, +4 xyz.
Runtime ids: +0x1C is only the row number; scripts use ids from exe arrays (tools/placement_ids.py), and a
placement appears only when a script calls Item::Placement / ItemPlacementWithChimi with its id (likely; columns
runtime_id and switched_on_by, empty = no script switches it on).

usage: python tools/build_placements.py  (needs extracted/archive_03, dumps/ tables)
writes mapfiles/ (decoded archive_03), data/map_files.csv, data/placements.csv, data/enemy_placements.csv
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

KEY = b'u2ms9b6c954lz0hy'
EXE = 'D:/ClaudeAiResources/GhidraProjects/Nioh1/input/nioh_dump.exe'
KEY_TABLE_RVA = 0x17BF3C0
ROOT = n1lib.ROOT
MODEL = {100: 'chest?', 101: 'chest?', 200: 'large chest?', 20: 'scripted pickup?'}  # 3xx = corpse / item spot?
GEN_SKIP = 0x28


def decode(b):
    tab = [bytes((x ^ k) if x not in (0, k) else x for x in range(256)) for k in KEY]
    out = bytearray(b)
    for j in range(16):
        out[j::16] = out[j::16].translate(tab[j])
    return bytes(out)


def decode_all():
    os.makedirs(os.path.join(ROOT, 'mapfiles'), exist_ok=True)
    out = {}
    for f in sorted(glob.glob(os.path.join(ROOT, 'extracted', 'archive_03', '*.bin'))):
        name = os.path.basename(f)
        dst = os.path.join(ROOT, 'mapfiles', name)
        if not os.path.exists(dst):
            open(dst, 'wb').write(decode(open(f, 'rb').read()[32:]))
        out[name[6:46]] = dst
    return out


def key_files():
    exe = open(EXE, 'rb').read()
    base = struct.unpack_from('<Q', exe, struct.unpack_from('<I', exe, 0x3C)[0] + 24 + 24)[0]
    out, t = {}, KEY_TABLE_RVA
    while True:
        p, k = struct.unpack_from('<QQ', exe, t)
        if not base < p < base + 0x3000000:
            break
        r = p - base + 0xA0
        out[k] = exe[r:exe.index(b'\0', r)].decode('latin1')[:40]
        t += 16
    return out


def main():
    files = decode_all()
    keys = key_files()
    T = n1lib.Text()
    n4, d4 = n1lib.table(4)
    items = {struct.unpack_from('<I', d4, 8 + 0x130 * r)[0]: T(struct.unpack_from('<I', d4, 8 + 0x130 * r + 8)[0])
             for r in range(n4)}
    n2, d2 = n1lib.table(2)
    chars = {struct.unpack_from('<I', d2, 8 + 0x1F4 * r)[0]:
             (T(struct.unpack_from('<I', d2, 8 + 0x1F4 * r + 0x20)[0]) or '').replace('^01~RED~', '')
             for r in range(n2)}
    m10 = n1lib.idmap(10)
    n10, t10 = n1lib.table(10)
    preset = n1lib.preset_gear()
    char_lists = {struct.unpack_from('<I', d2, 8 + 0x1F4 * r)[0]: list(struct.unpack_from('<6I', d2, 8 + 0x1F4 * r + 0x14C))
                  for r in range(n2)}

    def expand(i):
        """[(item id, name, how)] for an id that is an item, drop table or generator."""
        if i in items and i >= 0x100:
            return [(i, items[i], 'fixed')]
        if i in m10:
            if i < 0x100:
                return [(i, f'random gear (generator {i:#x})', 'random')]
            o = 8 + 0x78 * m10[i]
            out = []
            for k in range(5):
                w, lo, hi, it = struct.unpack_from('<4I', t10, o + 0x28 + 16 * k)
                if it:
                    out.append((it, items.get(it, f'{it:#x}'), f'table {i:#x} {w / 100:g}%'))
            return out
        if i in preset:
            return [(preset[i], items.get(preset[i], f'{preset[i]:#x}'), f'preset gear {i:#x}')]
        return [(i, f'{i:#x}', 'unknown id')]

    # missions per map file
    nm, tm = n1lib.table(0)
    by_file = collections.defaultdict(list)
    enemy_by_file = collections.defaultdict(list)
    for r in range(nm):
        o = 8 + 0x23C * r
        mid = struct.unpack_from('<I', tm, o)[0]
        name = (T(struct.unpack_from('<I', tm, o + 0x1BC)[0]) or '').strip() or f'(unnamed {mid:#x})'
        ek, ik = struct.unpack_from('<I', tm, o + 0x1AC)[0], struct.unpack_from('<I', tm, o + 0x1B4)[0]
        if ik in keys:
            by_file[keys[ik]].append((mid, name))
        if ek in keys:
            enemy_by_file[keys[ek]].append((mid, name))

    def mission_label(lst):
        names = []
        for _, n in lst:
            if n not in names:
                names.append(n)
        return ' / '.join(names)

    # runtime ids (exe arrays) and the scripts that switch each placement on (tools/placement_ids.py)
    runtime, switched = placement_ids.placement_ids(), placement_ids.switched_on()
    map_rows, rows = [], []
    for fn, missions in sorted(by_file.items(), key=lambda x: files.get(x[0], '')):
        path = files.get(fn)
        if not path:
            continue
        d = open(path, 'rb').read()
        n = struct.unpack_from('<I', d, 4)[0]
        label = mission_label(missions)
        map_rows.append([os.path.basename(path)[:5], fn, n, label, ' '.join(f'{m:#x}' for m, _ in missions)])
        for r in range(n):
            o = 8 + 0x144 * r
            x, y, z = struct.unpack_from('<3f', d, o)
            model, pid, state = struct.unpack_from('<3I', d, o + 0x18)
            rid = runtime.get(os.path.basename(path)[:5], [])
            rid = rid[r] if r < len(rid) else None
            by = sorted({f'{t} {f}' for t, f in switched.get(rid, [])}) if rid is not None else []
            base = [os.path.basename(path)[:5], label, f'{pid:#x}', model, MODEL.get(model, 'corpse / spot?'
                    if 300 <= model < 400 else '?'), state, round(x, 1), round(y, 1), round(z, 1),
                    rid if rid is not None else '', ' | '.join(by[:3])]
            for k in range(8):
                i, lo, hi, ch = struct.unpack_from('<4I', d, o + 0x58 + 16 * k)
                if not i or (k == 0 and i == GEN_SKIP):
                    continue
                for it, name, how in expand(i):
                    rows.append(base + [f'{it:#x}', name, 'A', how, f'{lo}-{hi}' if hi != lo else lo, ch])
            for k in range(8):
                w, _, i = struct.unpack_from('<3I', d, o + 0xDC + 12 * k)
                if not i:
                    continue
                for it, name, how in expand(i):
                    rows.append(base + [f'{it:#x}', name, 'B', how, '', w / 100])
    enemies = []
    for fn, missions in enemy_by_file.items():
        path = files.get(fn)
        if not path:
            continue
        d = open(path, 'rb').read()
        n = struct.unpack_from('<I', d, 4)[0]
        # +0x88 = which of the character's 6 drop-list slots this enemy uses (RVA D89360); an empty slot falls
        # back to slot 0
        cnt = collections.Counter()
        for r in range(n):
            cid, slot = struct.unpack_from('<I', d, 8 + 0x8C * r)[0], struct.unpack_from('<I', d, 8 + 0x8C * r + 0x88)[0]
            ls = char_lists.get(cid, [0] * 6)
            lid = (ls[slot] if slot < 6 else 0) or ls[0]
            cnt[(cid, slot, lid)] += 1
        for (cid, slot, lid), c in cnt.items():
            enemies.append([os.path.basename(path)[:5], mission_label(missions), f'{cid:#x}', chars.get(cid, ''), c,
                            slot, f'{lid:#x}' if lid else ''])

    def write(name, header, data):
        with open(os.path.join(ROOT, 'data', name), 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(data)
        print(f'{name}: {len(data)} rows')
    write('map_files.csv', ['file', 'name', 'placements', 'missions', 'mission_ids'], map_rows)
    write('placements.csv', ['file', 'missions', 'placement_id', 'model', 'kind', 'state', 'x', 'y', 'z',
                             'runtime_id', 'switched_on_by', 'item_id', 'item', 'list', 'how', 'qty', 'chance_pct'], rows)
    write('enemy_placements.csv', ['file', 'missions', 'char_id', 'character', 'count', 'list_slot', 'drop_list'],
          enemies)

    # drop tables that no character drop list and no placement uses (scripts only, or unused)
    used = {int(r['drop_table'], 16) for r in csv.DictReader(open(os.path.join(ROOT, 'data', 'drop_sources.csv'),
                                                                     encoding='utf-8'))}
    used |= {int(r[14].split()[1], 16) for r in rows if str(r[14]).startswith('table')}  # 'how' column
    nm0, t0 = n1lib.table(0)  # mission rewards of kind 2 can name a drop table (Tower of London -> Mariner's gear)
    for r in range(nm0):
        for k in range(8):
            _, _, _, kind, rid, _ = struct.unpack_from('<6I', t0, 8 + 0x23C * r + 0xAC + 24 * k)
            if kind == 2 and rid in m10:
                used.add(rid)
    unref = []
    for tid, row in m10.items():
        if tid < 0x100 or tid in used:
            continue
        for it, name, how in expand(tid):
            unref.append([f'{tid:#x}', f'{it:#x}', name, how.split()[-1]])
    write('unreferenced_drop_tables.csv', ['drop_table', 'item_id', 'item', 'weight'], unref)


if __name__ == '__main__':
    main()
