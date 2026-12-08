"""Shared loaders for the Nioh 1 runtime dumps (dumps/, from dump_tables.py and dump_textmaps.py)."""
import glob
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(ROOT, '..', 'nioh2', 'tools'))  # last: the projects share file names
import strtab  # noqa: E402  (same string-table format as Nioh 2)

# text group g (text id >> 22) = the g-th English string file in archive_19, in this order
TEXT_FILES = ['00001', '00011', '00023', '00034', '00045', '00056', '00067', '00078', '00089', '00100', '00111',
              '00122', '00133', '00144', '00155', '00166', '00241', '00256']
ENGLISH = 2


def table(slot):
    """(record_count, blob bytes) of a dumped table; records start at +8."""
    d = open(os.path.join(ROOT, 'dumps', f'table_{slot:02d}.bin'), 'rb').read()
    return struct.unpack_from('<I', d, 4)[0], d


def load_map(path):
    raw = open(path, 'rb').read()
    return {k: v for k, v in struct.iter_unpack('<II', raw[:len(raw) // 8 * 8]) if k != 0xFFFFFFFF}


def idmap(slot):
    return load_map(os.path.join(ROOT, 'dumps', f'idmap_slot{slot:02d}.bin'))


class Text:
    def __init__(self):
        self.maps, self.strings = {}, {}
        for g, f in enumerate(TEXT_FILES):
            self.maps[g] = load_map(os.path.join(ROOT, 'dumps', 'text', f'group_{g:02d}.bin'))
            path = glob.glob(os.path.join(ROOT, 'extracted', 'archive_19', f + '_*'))[0]
            self.strings[g] = strtab.parse(open(path, 'rb').read())[ENGLISH]

    def __call__(self, tid):
        g = tid >> 22
        i = self.maps.get(g, {}).get(tid)
        return None if i is None else self.strings[g][i]


def cstr(d, p):
    return d[p:d.index(b'\0', p)].decode('ascii', 'replace')


def preset_gear():
    """slot 15 (172 x 0x54): gear with fixed rarity and effects, given by rewards / placements.
    key (id map slot 15) -> item id at record +0."""
    n, d = table(15)
    rows = {r: struct.unpack_from('<I', d, 8 + 0x54 * r)[0] for r in range(n)}
    return {k: rows[r] for k, r in idmap(15).items() if r in rows and rows[r]}
