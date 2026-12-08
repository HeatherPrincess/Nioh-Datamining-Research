"""Read-only dump of Nioh 1's hash maps from the running game: text id -> string index, and table id -> row.

Map object (heap): +0 u32 entry_count, +4 u32 empty key (0 or -1), +8 ptr entries_begin, +0x10 ptr entries_end,
+0x18 ptr = nioh.exe + 0x2C5A340. Entries are (u32 key, u32 value). Lookup (e.g. RVA 87B420): h = k*9 & 0x7FFFFFFF;
h ^= h >> 11 (& 0x7FFFFFFF); h = (h*0x8001 + (k >> 16)) & 0x7FFFFFFF; linear probe from h % slots.

- Text maps: globals at RVA 0x1B77190 + 16 * group. text id >> 22 = group; group g = TEXT_FILES[g] in n1lib.
- Id maps: one global per table slot (ID_MAPS below; matched by entry count and by the keys found in the table).

Writes dumps/text/group_GG.bin and dumps/idmap_slotNN.bin (raw entry arrays, empty slots included).

usage: python tools/dump_textmaps.py
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dump_exe import open_game, reader

TEXT_MAP_RVA, TEXT_GROUPS = 0x1B77190, 18
ID_MAPS = {  # slot: global RVA
    0: 0x18BACF0, 1: 0x18BAC90, 2: 0x18BAC60, 3: 0x18BACA0, 4: 0x18BACE0, 9: 0x18BAD48, 10: 0x18BAC80,
    12: 0x18BAD78, 13: 0x18A1B20, 14: 0x18BACD0, 15: 0x18BACB0, 16: 0x18BACC0, 17: 0x18BAD68, 18: 0x18BAD88,
    19: 0x18BAD98, 20: 0x18BAC70, 21: 0x18BAD58, 22: 0x18A1AC0, 23: 0x18A1B50, 24: 0x18A1AA0, 25: 0x18A1B10,
    26: 0x18A1B30, 27: 0x18A19C0, 28: 0x18A19B0, 29: 0x18A1AF0, 30: 0x18A1990, 31: 0x18A1AD0, 32: 0x18A1AE0,
    33: 0x18A1970, 34: 0x18A1960, 35: 0x18A1980, 36: 0x18A1930, 37: 0x18A1940, 38: 0x18A19E0, 39: 0x18BADA8,
    40: 0x18A1B00, 41: 0x18A19F0, 42: 0x18A1A70, 43: 0x18A1A80, 44: 0x18A1A90, 45: 0x18A1A30, 46: 0x18A1A00,
    47: 0x18A1A10, 48: 0x18A1A20, 49: 0x18A19A0, 50: 0x18A1950, 51: 0x18A1B40, 52: 0x18A1A60, 53: 0x18A19D0,
    54: 0x18A1AB0, 55: 0x18A1A50, 56: 0x18A1A40,
}  # slot 11 (1000 records) has no map found


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else 'dumps'
    pid, h, base = open_game()
    read = reader(h)
    q = lambda a: struct.unpack('<Q', read(a, 8))[0]

    def dump(rva, path):
        obj = q(base + rva)
        cnt, empty, beg, end = struct.unpack('<IIQQ', read(obj, 0x18))
        ent = read(beg, end - beg)
        if empty != 0xFFFFFFFF:  # store with -1 as the empty key, so loaders need not know
            ent = b''.join(p if p[:4] != struct.pack('<I', empty) else b'\xff' * 8
                           for p in (ent[i:i + 8] for i in range(0, len(ent), 8)))
        open(path, 'wb').write(ent)
        return cnt

    os.makedirs(os.path.join(out, 'text'), exist_ok=True)
    for g in range(TEXT_GROUPS):
        print(f'text group {g:2d}: {dump(TEXT_MAP_RVA + 16 * g, os.path.join(out, "text", f"group_{g:02d}.bin"))}')
    for slot, rva in ID_MAPS.items():
        print(f'slot {slot:2d} id map: {dump(rva, os.path.join(out, f"idmap_slot{slot:02d}.bin"))}')


if __name__ == '__main__':
    main()
