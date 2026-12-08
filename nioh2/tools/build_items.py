"""Build the Nioh 2 master item list from the runtime dumps.

Inputs (made by dump_tables.py / dump_idmaps.py with the game running):
  dumps/table_04.bin          item table (slot 4): u32 ?, u32 count, count * 0x1A0-byte records,
                              then a pool of icon-name strings
  dumps/idmap_1E96B98.bin     item id -> row
  dumps/text/idmap_*.bin      text id -> string index, one map per text group (RVA 228A510 + 16 * group)
  extracted/archive_19/       string tables; group g = the g-th English table (see TEXT_FILES)

Item record fields known so far (offsets in the record):
  +0x00 u32 item id (what drop tables and scripts use)
  +0x04 u32 type/category bits
  +0x08 u32 name text id      (text id >> 22 = text group, mapped to a string index per group)
  +0x0C u32 description text id
  +0x14 u32 icon name, offset from the record start into the string pool
  +0x18 u32 alternate name text id, used instead of +0x08 in one game mode (RVA 8D5720)

usage: python tools/build_items.py  -> data/items.csv
"""
import csv
import glob
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import strtab

REC = 0x1A0

# Low byte of +0x04, named from the icon prefixes of named items in each category.
# "?" = inferred from the romanised icon prefix only, not confirmed in game.
CATEGORY = {
    0x00: 'Misc', 0x01: 'Consumable / key item', 0x02: 'Talisman / ninjutsu tool', 0x03: 'Key item',
    0x04: 'Ammo / misc', 0x05: 'Rifle ammo?', 0x06: 'Hand cannon ammo?',
    0x09: 'Sword', 0x0A: 'Dual Swords', 0x0B: 'Spear', 0x0C: 'Axe', 0x0D: 'Kusarigama', 0x0E: 'Odachi',
    0x0F: 'Tonfa', 0x10: 'Hatchets', 0x11: 'Switchglaive', 0x12: 'Splitstaff', 0x13: 'Fists',
    0x16: 'Bow', 0x17: 'Rifle?', 0x18: 'Hand Cannon',
    0x1B: 'Head', 0x1C: 'Chest', 0x1D: 'Hands', 0x1E: 'Legs', 0x1F: 'Feet',
    0x20: 'Accessory / charm', 0x21: 'Soul Core', 0x22: 'Secret technique scroll', 0x23: 'Forge manual',
    0x24: 'Material', 0x25: 'Appearance / cosmetic', 0x26: 'Hyakki item?',
}
TEXT_MAP_BASE = 0x228A510
ENGLISH = 2  # string table section index for English


def load_idmap(path):
    raw = open(path, 'rb').read()
    out = {}
    for i in range(0, len(raw) - 7, 8):
        k, r = struct.unpack_from('<II', raw, i)
        if k != 0xFFFFFFFF and r != 0xFFFFFFFF:
            out[k] = r
    return out


def english_text_groups():
    """English string tables in archive file order; their order matches the text groups."""
    groups = []
    for p in sorted(glob.glob('extracted/archive_19/*.bin')):
        try:
            secs = strtab.parse(open(p, 'rb').read())
        except Exception:
            continue
        if len(secs) > ENGLISH and secs[ENGLISH]:
            groups.append((os.path.basename(p)[:5], secs[ENGLISH]))
    return groups


class Text:
    """Text group g -> English string file. The archive order is not the group order, so groups are
    matched to files by string count (= map size); files with equal counts are taken in archive order."""

    def __init__(self):
        files = english_text_groups()
        self.maps = {}
        for p in glob.glob('dumps/text/idmap_*.bin'):
            g = (int(os.path.basename(p)[6:13], 16) - TEXT_MAP_BASE) // 16
            self.maps[g] = load_idmap(p)
        self.groups = {}
        unused = list(files)
        for g in sorted(self.maps):
            for f in unused:
                if len(f[1]) == len(self.maps[g]):
                    self.groups[g] = f
                    unused.remove(f)
                    break
            else:
                print(f'warning: no English string file has {len(self.maps[g])} strings (text group {g})')

    def get(self, tid):
        if tid in (0, 0xFFFFFFFF):
            return ''
        g = tid >> 22
        idx = self.maps.get(g, {}).get(tid)
        if idx is None or g not in self.groups:
            return f'<text {tid:#x}?>'
        # strip colour/format codes such as ^01~RED~ and ^0E@
        return re.sub(r'\^[0-9A-Fa-f]{2}(~[A-Z_]+~|@)?', '', self.groups[g][1][idx & 0xFFFF])


def main():
    text = Text()
    d = open('dumps/table_04.bin', 'rb').read()
    count = struct.unpack_from('<I', d, 4)[0]
    id2row = load_idmap('dumps/idmap_1E96B98.bin')
    row2id = {r: k for k, r in id2row.items()}

    def cstr(row, field):
        off = struct.unpack_from('<I', d, 8 + row * REC + field)[0]
        if not off:
            return ''
        t = 8 + row * REC + off
        return d[t:d.find(b'\0', t)].decode('latin1') if t < len(d) else ''

    os.makedirs('data', exist_ok=True)
    header = ['row', 'id', 'id_decimal', 'type', 'category', 'name', 'alt_name', 'icon', 'flags_24',
              'description']
    rows = []
    for row in range(count):
        r = 8 + row * REC
        iid, typ, name_t, desc_t = struct.unpack_from('<4I', d, r)
        alt_t, flags24 = struct.unpack_from('<I', d, r + 0x18)[0], struct.unpack_from('<I', d, r + 0x24)[0]
        if row2id.get(row, iid) != iid:
            print(f'warning: row {row} id {iid:#x} but map says {row2id[row]:#x}')
        rows.append([row, f'{iid:#06x}', iid, f'{typ:#x}', CATEGORY.get(typ & 0xFF, f'unknown {typ & 0xFF:#x}'),
                     text.get(name_t), text.get(alt_t), cstr(row, 0x14), f'{flags24:#x}',
                     text.get(desc_t).replace('\n', ' ')])
    with open('data/items.csv', 'w', newline='', encoding='utf-8') as f:
        csv.writer(f).writerows([header] + rows)
    odd = [r for r in rows if r[5] in ('', 'Unnamed Item')]
    with open('data/unnamed_items.csv', 'w', newline='', encoding='utf-8') as f:
        csv.writer(f).writerows([header] + odd)
    print(f'wrote data/items.csv: {count} items; data/unnamed_items.csv: {len(odd)} unnamed or blank')


if __name__ == '__main__':
    main()
