"""Mission list from the runtime dump of slot 0 (missions, 0x294-byte records, id map RVA 1E96D28).

  +0x00 id   +0x10 difficulty (0 = other/sub, 1 Dream of the Samurai, 2 Strong, 3 Demon, 4 Wise, 5 Nioh)
  +0x0C u16 enemy level base, +0x0E u16 gear level base, +0x60 f32 gear quality bonus: copied to game state
        +0x11C/+0x120/+0x124 when the mission loads (RVA 965E67). Grave level = +0x0C + revenant record +0x34,
        revenant gear level = +0x0E + revenant +0x38 (verified: Viper's Sanctum Samurai 19/19/-0.29,
        Strong 170/162/0.64; Nagai Nagahiro +6 -> 176 on Strong)
  +0x58 rarity bonus, +0x5C Divine chance (/10000): copied to game state +0x128/+0x12C (revenant gear rarity,
        see build_revenants.py)
  +0x14 the Dream of the Samurai copy of this mission (0 on that copy itself)
  +0x20 sorts in story order, but is not the recommended level (Forest Veiled in Darkness: 23, shown 9)
  +0x48 story order / region index   +0x1E4 name text   +0x254 internal id
Every mission exists once per difficulty. Revenants and the item tables point at the difficulty 1 (or 0) copies.

writes data/missions.csv
"""
import csv
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_items import Text

DIFFICULTY = ['Other', 'Dream of the Samurai', 'Dream of the Strong', 'Dream of the Demon', 'Dream of the Wise',
              'Dream of the Nioh']


def main():
    text = Text()
    d = open('dumps/table_00.bin', 'rb').read()
    n = struct.unpack_from('<I', d, 4)[0]
    rows = []
    for r in range(n):
        rec = d[8 + r * 0x294:8 + (r + 1) * 0x294]
        mid, diff = struct.unpack_from('<I', rec, 0)[0], struct.unpack_from('<I', rec, 0x10)[0]
        rows.append([f'{mid:#x}', text.get(struct.unpack_from('<I', rec, 0x1E4)[0]),
                     DIFFICULTY[diff] if diff < len(DIFFICULTY) else diff,
                     struct.unpack_from('<I', rec, 0x20)[0], struct.unpack_from('<I', rec, 0x48)[0],
                     *struct.unpack_from('<2H', rec, 0xC), round(struct.unpack_from('<f', rec, 0x60)[0], 2),
                     f"{struct.unpack_from('<I', rec, 0x14)[0]:#x}", *struct.unpack_from('<2I', rec, 0x58)])
    with open('data/missions.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['mission_id', 'name', 'difficulty', 'level', 'order', 'enemy_level', 'gear_level', 'quality',
                    'samurai_id', 'rarity_bonus', 'divine_chance'])
        w.writerows(rows)
    print(f'data/missions.csv: {len(rows)} mission rows')


if __name__ == '__main__':
    main()
