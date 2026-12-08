"""Print the PS4 files behind resource numbers, read from the PS4 1.23 eboot.

The PS4 factories call the register function with the resource number in esi and keys in r8d / r9d (+3 pushes);
the PS4 key table holds (u64 path pointer, u64 key) with real /app0/ paths. Keys are the same numbers as on PC.

usage: python tools/ps4_resource_files.py 0xB24 0xB25 ...
"""
import re
import struct
import sys

import capstone

import ps4_self

EBOOT = 'D:/ClaudeAiResources/Nioh1_PS4_1.23_Update/eboot.bin'


class Eboot:
    """The PS4 1.23 eboot: resource -> file keys, key -> /app0/ paths."""

    def __init__(self, path=EBOOT):
        self.b, self.segs = ps4_self.load(path)
        self.md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)

    def paths(self, k):
        b, pat, out = self.b, struct.pack('<Q', k), []
        i = b.find(pat)
        while i >= 0:
            if i % 8 == 0:
                o = ps4_self.va2off(self.segs, struct.unpack_from('<Q', b, i - 8)[0])
                if o is not None and b[o:o + 6] == b'/app0/':
                    out.append(b[o:o + 200].split(b'\0')[0].decode())
            i = b.find(pat, i + 1)
        return out

    def keys(self, res):
        b, keys, pat = self.b, [], b'\xBE' + struct.pack('<I', res)   # mov esi, resource
        i = b.find(pat)
        while i >= 0 and not keys:   # the first match is not always the factory: take the one that sets r8d / r9d
            found = {}
            for x in self.md.disasm(b[i:i + 60], i):
                m = re.match(r'mov (r8d|r9d), (0x[0-9a-f]+)$', f'{x.mnemonic} {x.op_str}')
                if m:
                    found[m.group(1)] = int(m.group(2), 16)
                if x.mnemonic == 'call':
                    break
            if len(found) == 2:
                keys = [found['r8d'], found['r9d']]
            i = b.find(pat, i + 1)
        return keys


def main():
    e = Eboot()
    for arg in sys.argv[1:]:
        res = int(arg, 16)
        print(hex(res))
        for k in e.keys(res):
            print(f'   {k:#x}', e.paths(k) if k != 0xFFFF else '(none)')


if __name__ == '__main__':
    main()
