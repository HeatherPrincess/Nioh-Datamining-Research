"""Link each decoded map file (mapfiles/, see extract_mapfiles.py) to its map key, and map keys to missions.

  exe table at RVA 1D7DD40 (3856 x 16 bytes: u64 pointer to a 0xC0-byte record, u64 key). For a map key the
  record starts with the SHA-256 name of its map file (then a second hash and a stat name such as
  stat_mission_enter_SUB59_SH). File names are listed per archive in lfm_order_NN.bin, in entry order.
  missions: slot 0 record +0x1E0 = map key (The Viper's Sanctum 0xF54 -> key 0x10A65 -> archive_03 entry 84).

usage: python tools/map_keys.py      -> data/map_files.csv (file, map key, placements, missions)
"""
import csv
import os
import re
import struct
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_items import Text

EXE = 'D:/ClaudeAiResources/GhidraProjects/Nioh2/input/nioh2_1.28.8.0_decrypted.exe'
IMAGE_BASE = 0x7ff66b210000
TABLE_RVA = 0x1D7DD40  # in this dump, file offset == RVA for .rdata/.data
ARCHIVES = 'C:/Program Files (x86)/Steam/steamapps/common/Nioh2/archive'


def key_hashes():
    exe = open(EXE, 'rb').read()
    out, t = {}, TABLE_RVA
    while True:
        p, k = struct.unpack_from('<QQ', exe, t)
        if not (IMAGE_BASE < p < IMAGE_BASE + 0x3500000):
            break
        r = p - IMAGE_BASE
        out[k] = exe[r:exe.find(b'\0', r)].decode('latin1')
        t += 16
    return out


def main():
    hashes = key_hashes()
    files = {}  # hash -> (file name, placement count)
    for r in csv.DictReader(open('mapfiles/index.csv')):
        if r['section1 recsize/count'].startswith('0x18c/'):
            files[r['hash'].upper()] = (r['file'], int(r['section1 recsize/count'].split('/')[1]))

    text = Text()
    mis = open('dumps/table_00.bin', 'rb').read()
    by_key = defaultdict(list)
    for r in range(struct.unpack_from('<I', mis, 4)[0]):
        o = 8 + r * 0x294
        mid, diff = struct.unpack_from('<I', mis, o)[0], struct.unpack_from('<I', mis, o + 0x10)[0]
        name = text.get(struct.unpack_from('<I', mis, o + 0x1E4)[0])
        by_key[struct.unpack_from('<I', mis, o + 0x1E0)[0]].append((mid, diff, name))

    out = []
    for key, h in sorted(hashes.items()):
        if h.upper() not in files:
            continue
        f, n = files[h.upper()]
        ms = by_key.get(key, [])
        out.append([f, f'{key:#x}', n, '; '.join(sorted({nm for _, _, nm in ms if nm})),
                    ' '.join(f'{m:#x}/{d}' for m, d, _ in ms)])
    with open('data/map_files.csv', 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['file', 'map_key', 'placements', 'missions', 'mission_ids/difficulty'])
        w.writerows(out)
    print(f'{len(out)} map files linked to a key (of {len(files)}); {sum(1 for r in out if r[2])} with placements; '
          f'{sum(1 for r in out if r[3])} used by a named mission; '
          f'{sum(1 for r in out if r[2] and not r[3])} with placements but no named mission')


if __name__ == '__main__':
    main()
