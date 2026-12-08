"""Match the PS4 build's named files to the PC archive entries by content.

The PC game keeps its files in 20 numbered archives with hashed names (tools/lnk_extract.py); the PS4 package keeps
the real tree (mission/CH02_MAIN01/CH02_MAIN01.bmud, stage/S010_LONDON/..., database/..., string/...). Files are
paired when they have the same size and the same SHA-1. Unmatched files on either side are listed too: they are
what differs between the platforms (or what has a different format there, such as textures).

usage: python tools/match_ps4.py <PS4 folder> <PC full extraction folder> [label]
  e.g. python tools/match_ps4.py D:/ClaudeAiResources/Nioh1_PS4_1.00_Game D:/ClaudeAiResources/Nioh1_PC_full ps4_1.00
writes data/ps4_match_<label>.csv  (ps4_path, size, pc_archive, pc_file, status)
"""
import collections
import csv
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sha1(path):
    h = hashlib.sha1()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 22), b''):
            h.update(chunk)
    return h.hexdigest()


def walk(root):
    for dp, _, fn in os.walk(root):
        for f in fn:
            p = os.path.join(dp, f)
            yield os.path.relpath(p, root).replace('\\', '/'), os.path.getsize(p)


def main():
    ps4, pc = sys.argv[1], sys.argv[2]
    label = sys.argv[3] if len(sys.argv) > 3 else 'ps4'
    pc_files = [(r, s) for r, s in walk(pc) if r.startswith('archive_')]
    by_size = collections.defaultdict(list)
    for r, s in pc_files:
        by_size[s].append(r)
    cache = {}

    def h(base, rel):
        k = (base, rel)
        if k not in cache:
            cache[k] = sha1(os.path.join(base, rel))
        return cache[k]

    rows, used = [], set()
    ps4_files = sorted(walk(ps4))
    for i, (rel, size) in enumerate(ps4_files):
        cands = by_size.get(size, [])
        hit = None
        if cands:
            hp = h(ps4, rel)
            for c in cands:
                if h(pc, c) == hp:
                    hit = c
                    break
        if hit:
            used.add(hit)
            a, f = hit.split('/', 1)
            rows.append([rel, size, a, f, 'same'])
        else:
            rows.append([rel, size, '', '', 'PS4 only (or different bytes)'])
        if i % 500 == 0:
            print(f'{i}/{len(ps4_files)}', flush=True)
    for r, s in pc_files:
        if r not in used:
            a, f = r.split('/', 1)
            rows.append(['', s, a, f, 'PC only (or different bytes)'])
    out = os.path.join(ROOT, 'data', f'ps4_match_{label}.csv')
    with open(out, 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['ps4_path', 'size', 'pc_archive', 'pc_file', 'status'])
        w.writerows(rows)
    print(out, collections.Counter(r[4] for r in rows))


if __name__ == '__main__':
    main()
