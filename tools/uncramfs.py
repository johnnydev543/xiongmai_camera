#!/usr/bin/env python3
# Minimal cramfs extractor (little-endian, zlib blocks). Read-only.
import os, sys, struct, zlib, stat

MAGIC = 0x28cd3d45
BLK = 4096

def u32(b, o): return struct.unpack_from('<I', b, o)[0]

class Inode:
    __slots__ = ('mode','uid','size','gid','namelen','offset','name')

def parse_inode(data, o):
    w0 = u32(data, o); w1 = u32(data, o+4); w2 = u32(data, o+8)
    n = Inode()
    n.mode = w0 & 0xffff
    n.uid  = (w0 >> 16) & 0xffff
    n.size = w1 & 0xffffff
    n.gid  = (w1 >> 24) & 0xff
    n.namelen = (w2 & 0x3f) * 4          # bytes, padded to /4
    n.offset  = (w2 >> 6) * 4            # byte offset into image
    name = data[o+12 : o+12+n.namelen]
    name = name.split(b'\x00',1)[0]
    n.name = name.decode('utf-8','replace')
    return n, o + 12 + n.namelen

def read_file(data, ino):
    size = ino.size
    if size == 0: return b''
    nblocks = (size + BLK - 1) // BLK
    tbl = ino.offset
    ptrs = [u32(data, tbl + 4*i) for i in range(nblocks)]
    out = bytearray()
    start = tbl + 4*nblocks
    prev = start
    for i in range(nblocks):
        end = ptrs[i]
        chunk = data[prev:end]
        if chunk:
            try:
                out += zlib.decompress(chunk)
            except Exception as e:
                # some cramfs store uncompressed if first block byte flag; fall back raw
                out += chunk
        prev = end
    return bytes(out[:size])

def walk(data, ino, path, counts):
    if stat.S_ISDIR(ino.mode):
        os.makedirs(path, exist_ok=True)
        counts['dirs'] += 1
        o = ino.offset
        endd = ino.offset + ino.size
        while o < endd:
            child, nxt = parse_inode(data, o)
            o = nxt
            if child.name in ('', '.', '..'):
                continue
            walk(data, child, os.path.join(path, child.name), counts)
    elif stat.S_ISLNK(ino.mode):
        target = read_file(data, ino).decode('utf-8','replace')
        counts['links'] += 1
        try:
            if os.path.lexists(path): os.remove(path)
            os.symlink(target, path)
        except Exception:
            with open(path+'.symlink','w') as f: f.write(target)
    elif stat.S_ISREG(ino.mode):
        counts['files'] += 1
        with open(path, 'wb') as f:
            f.write(read_file(data, ino))
        try: os.chmod(path, ino.mode & 0o777)
        except Exception: pass
    else:
        counts['special'] += 1  # device nodes, fifos -> skip

def main(img, outdir):
    with open(img,'rb') as f: data = f.read()
    if u32(data,0) != MAGIC:
        print('bad magic', hex(u32(data,0))); return 1
    size = u32(data,4)
    sig = data[16:32]
    name = data[48:64].split(b'\x00',1)[0].decode('ascii','replace')
    # root inode at offset 64
    root, _ = parse_inode(data, 64)
    print(f'[{os.path.basename(img)}] sig={sig} vol="{name}" size={size} rootsize={root.size}')
    counts = dict(dirs=0,files=0,links=0,special=0)
    os.makedirs(outdir, exist_ok=True)
    # root inode name is empty; walk its contents into outdir
    root.name = ''
    # emulate dir walk at outdir
    o = root.offset; endd = root.offset + root.size
    while o < endd:
        child, nxt = parse_inode(data, o); o = nxt
        if child.name in ('','.','..'): continue
        walk(data, child, os.path.join(outdir, child.name), counts)
    print('   extracted:', counts)
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1], sys.argv[2]))
