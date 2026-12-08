"""Write mod/content_restoration/restore_data.h (and restore_files.txt): everything the Content Restoration DLL
puts back into the PC game, taken from the PS4 1.23 data.

Items: every record the PC build blanked ("Unnamed Item" / swapped), found by diffing the PS4 item_database.bin
against the PC item table (dumps/table_04.bin). For each item the DLL writes every 4-byte field that differs,
except +0x00 (id) and +0x10 (icon: a per-record string the DLL renames in place). Model fields (+0x98..+0xA4)
point at resources through the model table; their factories are blank on PC (keys 0xFFFF) and get the PS4 keys.
Files: the PS4 files behind those keys, converted by tools/ps4_to_pc.py into RESTORE_DIR/<folder>/.

Checks (the script stops on any failure): the icon string is used by that record only and the PS4 name fits;
each factory site still has its blank key bytes; every key has a converted file; no key exists on PC.

usage: python tools/gen_content_restoration.py
"""
import csv
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import n1lib  # noqa: E402
from ps4_resource_files import Eboot  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = 'D:/ClaudeAiResources/GhidraProjects/Nioh1/input/nioh_dump.exe'
PS4_ITEMS = 'D:/ClaudeAiResources/Nioh1_PS4_1.23_Update/database/item_database.bin'
RESTORE_DIR = 'D:/ClaudeAiResources/Nioh1_restore_pc'
OUT = os.path.join(ROOT, 'mod', 'content_restoration')
MODEL_FIELDS = (0x98, 0x9C, 0xA0, 0xA4)

ITEMS = [
    (0xDA38, "Nioh's Tachi"), (0xC3B9, "Nioh's Dual Katana"), (0xB351, "Nioh's Spear"), (0x3FC2, "Nioh's Axe"),
    (0x40AE, "Nioh's Kusarigama"),
    (0xC585, 'Nioh Armor: Kabuto'), (0xF194, 'Nioh Armor: Do'), (0x345B, 'Nioh Armor: Kote'),
    (0xC77E, 'Nioh Armor: Hizayoroi'), (0xEC1E, 'Nioh Armor: Suneate'),
    (0x3B14, "Visitor's Dragon Kabuto"), (0x8B75, 'The Good Fox Kabuto'), (0x4D4C, 'Lucky Tanuki Kabuto'),
    (0xBF23, "Smithing Text: Nioh's Tachi"), (0x3E2F, "Smithing Text: Nioh's Dual Katana"),
    (0x96F1, "Smithing Text: Nioh's Spear"), (0x2DF5, "Smithing Text: Nioh's Axe"),
    (0xFE0A, "Smithing Text: Nioh's Kusarigama"), (0x5890, 'Smithing Text: Nioh Armor'),
    (0xEEF5, "Smithing Text: Visitor's Dragon Kabuto"), (0xE5D0, 'Smithing Text: The Good Fox Kabuto'),
    (0x75CF, 'Smithing Text: Lucky Tanuki Kabuto'),
    (0x239F, 'Garnet Prayer Beads'), (0x8F6C, "Dancer's Fan"),
]


# Not PS4 data but a source of our own: on console both charms came only from the store-gated Boons (no random-pool
# flag, even on PS4). Here they join the random accessory pool exactly like the regular accessories (Omamori Charms,
# Medicine Cases, Magatama, Fans): item +0x90 bit 0 (usable by the random pools) and the accessory pool entry
# +0x6C..+0x88 = four (u16 lo | u16 hi << 16, weight) tiers of 1-1 (weight 2 here). Confirmed in game 2026-12-08:
# both turned up in Special Finds (charms-only test build). (The Dancer's Fan's PS4 entry, 1-11 / 6-11
# weight 21, is the format of the Yasakani Magatama; it did not make the Fan roll in game.)
POOL_ITEMS = (0x239F, 0x8F6C)
POOL_FIELDS = range(0x6C, 0x8C, 4)
POOL_ENTRY = (1 | 1 << 16, 2) * 4   # weight 2: twice as likely as any one regular accessory (weight 1)
POOL_FLAG = (0x90, 1)
# --test-pool: a test build only. Both charms get an extreme entry (levels 1-999, weight 10000 in all four pairs) to
# see whether the random pool reaches them at all (Special Finds, drops). Never ship this: it floods accessory drops.
TEST_POOL = (1 | 999 << 16, 10000) * 4


def records(d, n):
    return {struct.unpack_from('<I', d, 8 + 0x130 * r)[0]: 8 + 0x130 * r for r in range(n)}


def cstr(d, o):
    return d[o:d.index(b'\0', o)].decode()


def main():
    n4, pc = n1lib.table(4)
    ps = open(PS4_ITEMS, 'rb').read()
    exe = open(EXE, 'rb').read()
    pc_at, ps_at = records(pc, n4), records(ps, struct.unpack_from('<I', ps, 4)[0])
    pc_icon_addr = {}
    for iid, o in pc_at.items():
        a = o + struct.unpack_from('<I', pc, o + 0x10)[0]
        pc_icon_addr.setdefault(a, []).append(iid)

    # PC model table: 'mov dword [rip+x], resource' (C7 05 disp32 imm32) right before 'mov edx, model value'
    def resources(value):
        out, pat = [], b'\xBA' + struct.pack('<I', value)
        i = exe.find(pat, 0, 0x1400000)
        while i >= 0:
            if exe[i - 10:i - 8] == b'\xC7\x05':
                out.append(struct.unpack_from('<I', exe, i - 4)[0])
            i = exe.find(pat, i + 1, 0x1400000)
        return out

    pc_factory = {int(r['resource'], 16): int(r['call_rva'], 16)
                  for r in csv.DictReader(open(os.path.join(ROOT, 'data', 'resource_factories.csv'))) if r['resource']}
    pc_keys = set()
    t = 0x17BF3C0
    base = struct.unpack_from('<Q', exe, struct.unpack_from('<I', exe, 0x3C)[0] + 48)[0]
    while True:
        p, k = struct.unpack_from('<QQ', exe, t)
        if not base < p < base + 0x3000000:
            break
        pc_keys.add(k)
        t += 16

    eboot = Eboot()
    items, factories, files = [], {}, {}
    k1 = bytes([0xC7, 0x44, 0x24, 0x20, 0xFF, 0xFF, 0, 0])
    k2 = bytes([0xC7, 0x44, 0x24, 0x28, 0xFF, 0xFF, 0, 0])
    for iid, label in ITEMS:
        a, b = pc_at[iid], ps_at[iid]
        fields = [(off, struct.unpack_from('<I', ps, b + off)[0]) for off in range(4, 0x130, 4)
                  if off != 0x10 and pc[a + off:a + off + 4] != ps[b + off:b + off + 4]]
        if iid in POOL_ITEMS:
            entry = TEST_POOL if '--test-pool' in sys.argv else POOL_ENTRY
            fields = [f for f in fields if f[0] not in POOL_FIELDS and f[0] != POOL_FLAG[0]] +                 list(zip(POOL_FIELDS, entry)) + [POOL_FLAG]
            fields.sort()
        pc_icon_at = a + struct.unpack_from('<I', pc, a + 0x10)[0]
        pc_icon, ps_icon = cstr(pc, pc_icon_at), cstr(ps, b + struct.unpack_from('<I', ps, b + 0x10)[0])
        if ps_icon != pc_icon:
            assert pc_icon_addr[pc_icon_at] == [iid], f'{label}: icon string shared with {pc_icon_addr[pc_icon_at]}'
            assert len(ps_icon) <= len(pc_icon), f'{label}: {ps_icon} longer than {pc_icon}'
        items.append((iid, label, ps_icon if ps_icon != pc_icon else None, fields))
        for off, v in fields:
            if off not in MODEL_FIELDS or not v:
                continue
            for res in resources(v):
                call = pc_factory[res]
                assert exe[call] == 0xE8 and exe[call - 8:call] == k1 and exe[call - 0x13:call - 0x0B] == k2, \
                    f'{label}: factory {res:#x} at {call:#x} is not blank'
                keys = eboot.keys(res)
                assert len(keys) == 2, f'{label}: no PS4 keys for resource {res:#x}'
                factories[res] = (call, keys[0], keys[1], label)
                for k in keys:
                    assert k not in pc_keys, f'key {k:#x} already exists on PC'
                    path = eboot.paths(k)[0]
                    folder, name = path.split('/')[-2], path.split('/')[-1].replace('.pg1m', '.g1m')
                    assert os.path.exists(os.path.join(RESTORE_DIR, folder, name)), f'not converted: {folder}/{name}'
                    files[k] = (folder, name)

    if '--charms-only' in sys.argv:   # TEST build only: no other accessory may roll, so any accessory is a charm
        for iid, o in pc_at.items():
            flag = struct.unpack_from('<I', pc, o + POOL_FLAG[0])[0]
            if pc[o + 4] == 0x1C and flag & 1 and iid not in POOL_ITEMS:
                items.append((iid, f'test: accessory {iid:#x} out of the pool', None, [(POOL_FLAG[0], flag & ~1)]))

    nf = max(len(f) for _, _, _, f in items)
    h = ['/* generated by tools/gen_content_restoration.py from the PS4 1.23 data; do not edit */',
         f'#define MAX_FIELDS {nf}',
         'typedef struct { unsigned id; const char *name; const char *icon; int n; unsigned off[MAX_FIELDS]; '
         'unsigned val[MAX_FIELDS]; } Restore;',
         'static const Restore ITEMS[] = {']
    for iid, label, icon, fields in items:
        offs = ', '.join(f'{o:#x}' for o, _ in fields)
        vals = ', '.join(f'{v:#x}' for _, v in fields)
        h.append(f'    {{{iid:#x}, "{label}", {chr(34) + icon + chr(34) if icon else "NULL"}, {len(fields)}, '
                 f'{{{offs}}}, {{{vals}}}}},')
    h += ['};', '', '/* blank PC factories (call RVA of 0xE84450) and the PS4 keys they get */',
          'typedef struct { unsigned res, call, key1, key2; } Factory;', 'static const Factory FACTORY[] = {']
    for res, (call, x, y, label) in sorted(factories.items()):
        h.append(f'    {{{res:#x}, {call:#x}, {x:#x}, {y:#x}}},   /* {label} */')
    h += ['};', '', '/* the file behind each key, in files\\ next to the DLL */',
          'typedef struct { unsigned key; const char *file; } KeyFile;', 'static const KeyFile FILES[] = {']
    for k, (folder, name) in sorted(files.items(), key=lambda x: x[1]):
        h.append(f'    {{{k:#x}, "{name}"}},')
    h.append('};')
    open(os.path.join(OUT, 'restore_data.h'), 'w').write('\n'.join(h) + '\n')
    with open(os.path.join(OUT, 'restore_files.txt'), 'w') as f:
        f.write(''.join(f'{folder}/{name}\n' for folder, name in sorted(set(files.values()))))
    print(f'{len(items)} items, {len(factories)} factories, {len(files)} files -> {OUT}')


if __name__ == '__main__':
    main()
