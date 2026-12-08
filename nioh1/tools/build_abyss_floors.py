"""The Abyss floor-clear rewards, from the exe.

Found 2026-12-07 by following the script native Mugen::LastBossDropItem (called by the Abyss script 08/00118 in
sub_event_check_boss_dead): native RVA 8A0C40 -> RVA 8B3FD0 drops 4 items (count from RVA 8B6170) next to the
last boss; each comes from RVA 8B6000(floor, slot, rare):
  table at .rdata RVA 11F9100: 121 floors (0..120) x 4 x (u16 item id, s16 qty); floors above 120 use
  111 + (floor - 121) % 10. Without the rare roll an item the save already has in its 3000-entry registry
  (smithing texts learned) is skipped, so a smithing text is a first-clear reward.

usage: python tools/build_abyss_floors.py   -> data/abyss_floor_rewards.csv
"""
import csv
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import n1lib

EXE = 'D:/ClaudeAiResources/GhidraProjects/Nioh1/input/nioh_dump.exe'   # dump: file offset = RVA
TABLE_RVA = 0x11F9100
FLOORS = 121


def main():
    d = open(EXE, 'rb').read()
    T = n1lib.Text()
    n4, d4 = n1lib.table(4)
    items = {}
    for r in range(n4):
        o = 8 + 0x130 * r
        iid = struct.unpack_from('<I', d4, o)[0]
        items[iid] = (T(struct.unpack_from('<I', d4, o + 8)[0]) or '').strip()
    rows = []
    for fl in range(FLOORS):
        for k in range(4):
            iid, qty = struct.unpack_from('<Hh', d, TABLE_RVA + fl * 16 + 4 * k)
            if iid and qty:
                rows.append([fl, k, f'{iid:#x}', items.get(iid, f'{iid:#x}'), qty])
    with open(os.path.join(n1lib.ROOT, 'data', 'abyss_floor_rewards.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['floor', 'slot', 'item_id', 'item', 'qty'])
        w.writerows(rows)
    print(f'abyss_floor_rewards.csv: {len(rows)} rows')


if __name__ == '__main__':
    main()
