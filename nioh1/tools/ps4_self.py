"""Map a PS4 (fake-signed) SELF eboot: load() -> (bytes, segments); va2off() turns a virtual address into a file offset."""
import struct
def load(path):
    b = open(path, 'rb').read()
    n = struct.unpack_from('<H', b, 0x18)[0]
    ents = [struct.unpack_from('<4Q', b, 0x20 + 0x20 * i) for i in range(n)]
    eh = 0x20 + 0x20 * n
    assert b[eh:eh + 4] == b'\x7fELF', b[eh:eh + 4]
    phoff, = struct.unpack_from('<Q', b, eh + 0x20)
    phnum, = struct.unpack_from('<H', b, eh + 0x38)
    ph = [struct.unpack_from('<IIQQQQQQ', b, eh + phoff + 0x38 * i) for i in range(phnum)]
    segs = []
    for props, off, fsz, msz in ents:
        idx = (props >> 20) & 0xFFF
        if props & 0x800 and idx < phnum:      # blocked segment carrying phdr idx
            t, fl, poff, vaddr, paddr, pfsz, pmsz, al = ph[idx]
            segs.append((vaddr, pfsz, off))
    return b, segs
def va2off(segs, va):
    for vaddr, sz, off in segs:
        if vaddr <= va < vaddr + sz: return off + va - vaddr
    return None
if __name__ == '__main__':
    import sys
    b, segs = load(sys.argv[1])
    for s in segs: print([hex(x) for x in s])
