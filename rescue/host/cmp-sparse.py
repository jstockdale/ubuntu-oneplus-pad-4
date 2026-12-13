#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# Read-only compare of two sparse images block by block over the union of their data extents.
# usage: cmp-sparse.py A B [OFFSET_A [OFFSET_B]]   (offsets in bytes; a hole reads as zeros)
# Prints the number of differing 4 KiB blocks and the first 40 block numbers (relative to the offsets).
# With CMP_LIST=FILE in the environment every differing block number is also written to FILE, one per line.
import os, sys
a, b = sys.argv[1], sys.argv[2]
oa = int(sys.argv[3]) if len(sys.argv) > 3 else 0
ob = int(sys.argv[4]) if len(sys.argv) > 4 else 0
BS = 4096
def extents(path, off):
    fd = os.open(path, os.O_RDONLY); end = os.lseek(fd, 0, os.SEEK_END); pos = off; out = []
    while pos < end:
        try: s = os.lseek(fd, pos, os.SEEK_DATA)
        except OSError: break
        e = os.lseek(fd, s, os.SEEK_HOLE); out.append((s - off, e - off)); pos = e
    os.close(fd); return out, end - off
ea, la = extents(a, oa); eb, lb = extents(b, ob)
if la != lb: print(f"note: lengths differ: {la} and {lb}; comparing the first {min(la, lb)} bytes")
ev = sorted(ea + eb); merged = []
for s, e in ev:
    s -= s % BS; e = min(e + (-e) % BS, min(la, lb))
    if merged and s <= merged[-1][1]: merged[-1][1] = max(merged[-1][1], e)
    elif e > s: merged.append([s, e])
fa = open(a, 'rb', buffering=0); fb = open(b, 'rb', buffering=0); diff = []; total = 0
for s, e in merged:
    pos = s
    while pos < e:
        n = min(e - pos, 4 << 20)
        fa.seek(oa + pos); fb.seek(ob + pos); da = fa.read(n); db = fb.read(n)
        if len(da) != n or len(db) != n: sys.exit(f"short read at {pos}")
        total += n
        if da != db:
            for i in range(0, n, BS):
                if da[i:i+BS] != db[i:i+BS]: diff.append((pos + i) // BS)
        pos += n
print(f"compared {total} bytes of data in {len(merged)} ranges; differing blocks: {len(diff)}")
if diff: print("first differing blocks:", ' '.join(map(str, diff[:40])))
if os.environ.get("CMP_LIST"):
    with open(os.environ["CMP_LIST"], "x") as f: f.write(''.join("%d\n" % x for x in diff))
sys.exit(1 if diff else 0)
