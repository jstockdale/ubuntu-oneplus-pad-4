#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# Copy from SRC (a disk or an image, opened read-only with O_DIRECT so that no stale cached block
# can come back) exactly the 4096-byte blocks that hold data in the sparse file TEMPLATE, into the
# new sparse file OUT. SRC is read at OFFSET + position. OUT must not exist.
# usage: read-extents.py SRC OFFSET TEMPLATE OUT
import os, sys, mmap, time
src, off, tpl, out = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
BS = 4096; CH = 4 << 20
if off % BS: sys.exit("refusing: OFFSET is not a multiple of 4096")
if os.path.exists(out): sys.exit("refusing: %s exists" % out)
tf = os.open(tpl, os.O_RDONLY); size = os.fstat(tf).st_size
sf = os.open(src, os.O_RDONLY | os.O_DIRECT)
of = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
buf = mmap.mmap(-1, CH); mv = memoryview(buf)
pos = 0; total = 0; ranges = 0; t0 = time.time()
while pos < size:
    try: d = os.lseek(tf, pos, os.SEEK_DATA)
    except OSError: break
    h = os.lseek(tf, d, os.SEEK_HOLE)
    d -= d % BS; h = min(size, (h + BS - 1) // BS * BS)
    p = d
    while p < h:
        k = min(CH, h - p)
        got = os.preadv(sf, [mv[:k]], off + p)
        if got != k: sys.exit("short read from %s at byte %d: %d of %d; %s is incomplete" % (src, off + p, got, k, out))
        w = 0
        while w < k: w += os.pwrite(of, mv[w:k], p + w)
        p += k; total += k
    ranges += 1; pos = h
os.ftruncate(of, size); os.fsync(of); os.close(of)
print("read %d bytes in %d ranges from %s at offset %d in %.0f s; %s is %d bytes long" % (total, ranges, src, off, time.time() - t0, out, size))
