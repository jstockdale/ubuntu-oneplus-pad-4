#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# Which filesystem blocks did e2fsck write? Reads the block list of an e2undo dry run
# ("e2undo -n -f -v UNDO FS") and checks every block against a metadata image of the same
# filesystem: is it a metadata block (present in the image), and what kind.
# usage: undo-blocks.py DRYRUN.txt META_BEFORE META_AFTER [CHANGED_BLOCKS_FILE]
import os, re, sys, subprocess, bisect
dry, A, Bf = sys.argv[1:4]; BS = 4096
blocks = set()
for l in open(dry):
    m = re.match(r"Replayed block of size (\d+) from \d+ to (\d+)$", l.strip())
    if not m: continue
    n, b = int(m.group(1)), int(m.group(2)); assert n % BS == 0
    blocks.update(range(b, b + n // BS))
env = dict(os.environ, LC_ALL="C")
d = subprocess.run(["/usr/sbin/dumpe2fs", A], capture_output=True, text=True, env=env).stdout
kinds = {}; itab = []
for m in re.finditer(r"(?m)^Group (\d+):.*?(?=^Group \d+:|\Z)", d, re.S):
    t = m.group(0)
    it = re.search(r"Inode table at (\d+)-(\d+)", t); itab.append((int(it.group(1)), int(it.group(2))))
    kinds[int(re.search(r"Block bitmap at (\d+)", t).group(1))] = "block bitmap"
    kinds[int(re.search(r"Inode bitmap at (\d+)", t).group(1))] = "inode bitmap"
    for x in re.finditer(r"(?:Primary|Backup) superblock at (\d+), Group descriptors at (\d+)-(\d+)", t):
        kinds[int(x.group(1))] = "superblock"
        for b in range(int(x.group(2)), int(x.group(3)) + 1): kinds[b] = "group descriptors"
itab.sort(); starts = [x[0] for x in itab]
def extents(p):
    fd = os.open(p, os.O_RDONLY); size = os.fstat(fd).st_size; pos = 0; out = []
    while pos < size:
        try: s = os.lseek(fd, pos, os.SEEK_DATA)
        except OSError: break
        e = os.lseek(fd, s, os.SEEK_HOLE); out.append((s // BS, (e + BS - 1) // BS)); pos = e
    os.close(fd); return out
def member(ext):
    st = [x[0] for x in ext]
    def f(b):
        i = bisect.bisect_right(st, b) - 1
        return i >= 0 and ext[i][0] <= b < ext[i][1]
    return f
inA = member(extents(A)); inB = member(extents(Bf))
cnt = {}; other = []; outside = []
for b in sorted(blocks):
    if b in kinds: k = kinds[b]
    else:
        i = bisect.bisect_right(starts, b) - 1
        if i >= 0 and itab[i][0] <= b <= itab[i][1]: k = "inode table"
        else: k = "other"; other.append(b)
    cnt[k] = cnt.get(k, 0) + 1
    if not (inA(b) or inB(b)): outside.append(b)
print("blocks recorded in the undo file (= every block e2fsck wrote): %d" % len(blocks))
for k in sorted(cnt): print("  %-18s %d" % (k, cnt[k]))
print("blocks that are NOT metadata in either image (would be file data): %d %s" % (len(outside), outside[:20]))
if other:
    # owner inodes of the other blocks, by the map after the repair
    r = subprocess.run(["/usr/sbin/debugfs", "-c", "-R", "icheck " + " ".join(map(str, other)), Bf], capture_output=True, text=True, env=env).stdout
    own = {}
    for l in r.splitlines():
        f = l.split()
        if len(f) >= 2 and f[0].isdigit(): own.setdefault(f[1] if f[1].isdigit() else " ".join(f[1:]), []).append(int(f[0]))
    for i in sorted(own, key=lambda x: (not x.isdigit(), int(x) if x.isdigit() else 0)): print("  other blocks owned by inode %s: %d" % (i, len(own[i])))
if len(sys.argv) > 4:
    ch = set()
    for l in open(sys.argv[4]):
        if l.strip().isdigit(): ch.add(int(l))
    print("changed blocks listed in %s: %d, of which not recorded in the undo file: %d" % (os.path.basename(sys.argv[4]), len(ch), len(ch - blocks)))
