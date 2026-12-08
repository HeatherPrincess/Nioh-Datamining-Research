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


def main():
    b, segs = ps4_self.load(EBOOT)
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)

    def paths(k):
        pat, out, i = struct.pack('<Q', k), [], b.find(struct.pack('<Q', k))
        while i >= 0:
            if i % 8 == 0:
                o = ps4_self.va2off(segs, struct.unpack_from('<Q', b, i - 8)[0])
                if o is not None and b[o:o + 6] == b'/app0/':
                    out.append(b[o:o + 200].split(b'\0')[0].decode())
            i = b.find(pat, i + 1)
        return out

    for arg in sys.argv[1:]:
        res = int(arg, 16)
        i = b.find(b'\xBE' + struct.pack('<I', res))   # mov esi, resource
        keys = []
        for x in md.disasm(b[i:i + 60], i):
            m = re.match(r'mov (r8d|r9d), (0x[0-9a-f]+)$', f'{x.mnemonic} {x.op_str}')
            if m:
                keys.append(int(m.group(2), 16))
            if x.mnemonic == 'call':
                break
        print(hex(res))
        for k in keys:
            print(f'   {k:#x}', paths(k) if k != 0xFFFF else '(none)')


if __name__ == '__main__':
    main()
