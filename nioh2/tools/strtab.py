"""Read Nioh / Nioh 2 string tables (archive_19).

Layout (little-endian):
  u32 section_count, u32 section_offset[section_count]
  each section: u32 string_count, u32 string_offset[string_count] (relative to the section start)
  strings are UTF-16LE, NUL-terminated.
"""
import struct
import sys


def read_string(d, p):
    e = p
    while d[e:e + 2] != b'\0\0':
        e += 2
    return d[p:e].decode('utf-16-le', 'replace')


def parse(data):
    """Returns a list of sections, each a list of strings."""
    n = struct.unpack_from('<I', data, 0)[0]
    sections = []
    for so in struct.unpack_from(f'<{n}I', data, 4):
        c = struct.unpack_from('<I', data, so)[0]
        offs = struct.unpack_from(f'<{c}I', data, so + 4)
        sections.append([read_string(data, so + o) for o in offs])
    return sections


def is_string_table(data):
    try:
        n = struct.unpack_from('<I', data, 0)[0]
        if not 0 < n < 64:
            return False
        offs = struct.unpack_from(f'<{n}I', data, 4)
        return offs[0] == 4 + 4 * n + (-(4 + 4 * n) % 16) or offs[0] >= 4 + 4 * n and all(o < len(data) for o in offs)
    except struct.error:
        return False


if __name__ == '__main__':
    for path in sys.argv[1:]:
        for i, sec in enumerate(parse(open(path, 'rb').read())):
            for j, s in enumerate(sec):
                print(f'{i}\t{j}\t{s!r}')
