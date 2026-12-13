#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# sha256 of one file's content, taking the block map from a metadata image (META) and the data
# blocks from a disk or raw image (SRC at byte offset OFF), read with O_DIRECT so that no stale
# cached block can come back. Read-only.
# usage: hash-by-extents-direct.py META SRC OFF INODE SIZE [WANT_SHA256]     exit 1 if WANT differs
import sys, os, re, subprocess, hashlib, mmap
meta, src, off, ino, size = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]); BS = 4096; CH = 4 << 20
want = sys.argv[6] if len(sys.argv) > 6 else None
if off % BS: sys.exit("refusing: OFF is not a multiple of 4096")
out = subprocess.run(["/usr/sbin/debugfs", "-c", "-R", "dump_extents -l <%d>" % ino, meta], capture_output=True, text=True, env=dict(os.environ, LC_ALL="C")).stdout
ext = []
for l in out.splitlines():
    m = re.match(r"\s*\d+/\s*\d+\s+\d+/\s*\d+\s+(\d+)\s*-\s*(\d+)\s+(\d+)\s*-\s*(\d+)\s+(\d+)\s*(Uninit)?\s*$", l)
    if m: ext.append((int(m.group(1)), int(m.group(2)), int(m.group(3)), bool(m.group(6))))
if not ext and size: sys.exit("no extents found for inode %d in %s" % (ino, meta))
ext.sort(); fd = os.open(src, os.O_RDONLY | os.O_DIRECT); h = hashlib.sha256(); pos = 0; holes = 0
buf = mmap.mmap(-1, CH); mv = memoryview(buf)
def zeros(n):
    while n > 0: k = min(n, 1 << 20); h.update(bytes(k)); n -= k
for l0, l1, p0, uninit in ext:
    s = l0 * BS
    if s >= size: break
    if s > pos: zeros(s - pos); holes += s - pos; pos = s
    n = min((l1 - l0 + 1) * BS, size - s)
    if uninit: zeros(n)
    else:
        rp = off + p0 * BS; left = n
        while left > 0:
            k = min(left, CH); ka = (k + BS - 1) // BS * BS      # direct reads are whole blocks
            got = os.preadv(fd, [mv[:ka]], rp)
            if got != ka: sys.exit("short read at byte %d: %d of %d" % (rp, got, ka))
            h.update(mv[:k]); rp += k; left -= k
    pos = s + n
if pos < size: zeros(size - pos); holes += size - pos
d = h.hexdigest()
print("inode %d: %s extents %d hole_bytes %d map %s%s" % (ino, d, len(ext), holes, os.path.basename(meta), "" if want is None else (" MATCH" if d == want else " MISMATCH want " + want)))
sys.exit(0 if want is None or d == want else 1)
