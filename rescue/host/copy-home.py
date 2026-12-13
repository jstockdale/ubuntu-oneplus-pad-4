#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# File-level, read-only, resumable copy of a directory tree (default /home) out of the tablet's
# ext4 userdata partition, exposed by the iceland-rescue gadget. Uses debugfs in catastrophic
# read-only mode (-c): no kernel mount, no journal replay, nothing is written to the device.
#   DEST/tree/...      the files, same layout as on the tablet
#   DEST/INDEX.tsv     every entry found: inode mode uid gid size path   (written by the walk)
#   DEST/MANIFEST.tsv  every file copied and checked: inode size sha256 path
#   DEST/SYMLINKS.tsv  inode path target
#   DEST/PROBLEMS.txt  anything skipped or odd
# HOME_SRC picks the subtree, HOME_OUT the state directory, HOME_TREE the tree (so several passes
# over different subtrees can fill one tree), HOME_SEED the manifests of such earlier passes.
# Files are copied smallest first, cache directories last. Safe to re-run; finished files are skipped.
import hashlib, os, pickle, re, shutil, subprocess, sys, time

EXPECT = 493532278784            # userdata size from partition-map.txt
MIN_FREE = 10 << 30
BATCH_BYTES = 256 << 20
BATCH_FILES = 1000
LS_BATCH = 400
src_root = os.environ.get("HOME_SRC", "/home")
here = os.path.dirname(os.path.realpath(__file__))
dest = os.environ.get("HOME_OUT", os.path.join(os.path.dirname(here), "home"))
first = [p for p in os.environ.get("HOME_FIRST", "").split(",") if p]   # path prefixes to copy first
LAST = ("/.cache/", "/.local/share/Trash/", "/node_modules/", "/__pycache__/")
BENIGN = re.compile(r"^(debugfs \d|.*catastrophic mode|.*while changing ownership of|\s*$)")

def find_dev():
    if os.environ.get("UD_TEST_DEV"):                       # offline self-test only
        return os.environ["UD_TEST_DEV"]
    o = subprocess.run(["lsblk", "-P", "-b", "-o", "NAME,PKNAME,SIZE,RO,MODEL,PARTLABEL"],
                       capture_output=True, text=True).stdout
    rows = [dict(kv.split("=", 1) for kv in l.replace('" ', '"\x00').split("\x00")) for l in o.splitlines()]
    rows = [{k: v.strip('"') for k, v in r.items()} for r in rows]
    disks = [r["NAME"] for r in rows if r["MODEL"].strip() == "lun0"]
    if len(disks) != 1: sys.exit("expected exactly one lun0 disk, found %r" % disks)
    parts = [r for r in rows if r["PKNAME"] == disks[0] and r["PARTLABEL"] == "userdata"]
    if len(parts) != 1: sys.exit("userdata partition not found on %s" % disks[0])
    p = parts[0]
    if p["RO"] != "1": sys.exit("%s is not read-only, refusing" % p["NAME"])
    if int(p["SIZE"]) != EXPECT: sys.exit("size %s != expected %d, refusing" % (p["SIZE"], EXPECT))
    return "/dev/" + p["NAME"]

dev = find_dev()
tree = os.environ.get("HOME_TREE", os.path.join(dest, "tree")); stage = os.path.join(dest, ".stage")
os.makedirs(tree, exist_ok=True)
shutil.rmtree(stage, ignore_errors=True); os.makedirs(stage)
problems = open(os.path.join(dest, "PROBLEMS.txt"), "a")
def problem(s):
    problems.write(time.strftime("%FT%TZ ", time.gmtime()) + s + "\n"); problems.flush()
def say(s): print(time.strftime("%H:%M:%S ", time.gmtime()) + s, flush=True)

def debugfs(cmds, cwd=None):
    """Run a list of debugfs commands read-only. Returns (stdout bytes, [unexpected stderr lines])."""
    cf = os.path.join(stage, "cmds"); open(cf, "w", errors="surrogateescape").write("\n".join(cmds) + "\n")
    env = dict(os.environ, DEBUGFS_PAGER="__none__", PAGER="cat", LC_ALL="C")
    r = subprocess.run(["debugfs", "-c", "-f", cf, dev], capture_output=True, cwd=cwd, env=env)
    bad = [l for l in r.stderr.decode(errors="replace").splitlines() if not BENIGN.match(l)]
    if r.returncode != 0: bad.append("debugfs exit %d" % r.returncode)
    if not os.path.exists(dev): bad.append("device %s is gone" % dev)
    return r.stdout, bad

def alive():
    """True if an uncached read from the device still works."""
    try:
        import mmap
        fd = os.open(dev, os.O_RDONLY | os.O_DIRECT); buf = mmap.mmap(-1, 4096)
        try: return os.preadv(fd, [buf], 4096 * int(time.time() % 1000)) == 4096
        finally: os.close(fd)
    except OSError: return False

def sync_dest():
    # syncfs of the destination filesystem only: os.sync() also waits for every other mounted
    # drive (a stalling second drive held each batch for 30-80 s on 2026-12-12), and unlike
    # sync() this reports a writeback error.
    import ctypes
    fd = os.open(tree, os.O_RDONLY)
    try:
        if ctypes.CDLL(None, use_errno=True).syncfs(fd) != 0:
            e = ctypes.get_errno(); stop("syncfs of the destination failed: %s" % os.strerror(e))
    finally: os.close(fd)

def stop(why):
    say("STOP: " + why); problem("STOP: " + why); shutil.rmtree(stage, ignore_errors=True); sys.exit(2)

def ls(inodes):
    """ls -p for many directory inodes; returns {dir_inode: [(ino, mode, uid, gid, name, size)]}."""
    out, bad = debugfs(["ls -p <%d>" % i for i in inodes])
    if bad:
        if not alive(): stop("device lost during directory listing: " + " | ".join(bad[:3]))
        if len(inodes) > 1:
            res = {}
            for i in inodes: res.update(ls([i]))
            return res
        problem("directory inode %d unreadable, skipped: %s" % (inodes[0], " | ".join(bad[:3])))
        return {inodes[0]: []}
    res = {}; cur = None
    for line in out.decode(errors="surrogateescape").split("\n"):
        m = re.match(r"^debugfs: ls -p <(\d+)>$", line)
        if m: cur = int(m.group(1)); res[cur] = []; continue
        if not line.strip() or cur is None: continue
        f = line.split("/")
        if len(f) != 8 or f[0] != "" or not f[1].isdigit():
            problem("unparsed listing line in dir inode %s: %r" % (cur, line)); continue
        ino, mode, uid, gid, name, size = int(f[1]), int(f[2], 8), int(f[3]), int(f[4]), f[5], f[6]
        if name in (".", "..") or ino == 0: continue
        res[cur].append((ino, mode, uid, gid, name, int(size) if size else 0))
    missing = [i for i in inodes if i not in res]
    if missing: stop("no listing returned for %d directories" % len(missing))
    return res

# ---- walk ----
idx_path = os.path.join(dest, "INDEX.tsv")
entries = []                                   # (ino, mode, uid, gid, size, path)
if os.path.exists(idx_path) and not os.environ.get("HOME_REWALK"):
    for l in open(idx_path, errors="surrogateescape"):
        f = l.rstrip("\n").split("\t", 5)
        entries.append((int(f[0]), int(f[1], 8), int(f[2]), int(f[3]), int(f[4]), f[5]))
    say("index loaded: %d entries (set HOME_REWALK=1 to walk again)" % len(entries))
else:
    out, bad = debugfs(["stat %s" % src_root])
    m = re.search(rb"Inode: (\d+)\s+Type: directory", out)
    if bad or not m: stop("cannot stat %s: %r %r" % (src_root, bad[:3], out[:200]))
    todo = [(int(m.group(1)), src_root)]; t0 = time.time(); ndirs = 0; nb = 0; lastck = time.time()
    ck = os.path.join(dest, "WALK.partial")
    if os.path.exists(ck):
        entries, todo, ndirs = pickle.load(open(ck, "rb"))
        say("walk resumed from checkpoint: %d dirs done, %d entries, %d dirs queued" % (ndirs, len(entries), len(todo)))
    while todo:
        nb += 1
        if time.time() - lastck >= 30:          # checkpoint by time: the file is tens of MiB
            lastck = time.time()
            with open(ck + ".tmp", "wb") as f: pickle.dump((entries, todo, ndirs), f); f.flush(); os.fsync(f.fileno())
            os.rename(ck + ".tmp", ck)
        batch, todo = todo[:LS_BATCH], todo[LS_BATCH:]
        res = ls([i for i, _ in batch])
        for dino, dpath in batch:
            ndirs += 1
            for ino, mode, uid, gid, name, size in res[dino]:
                path = dpath.rstrip("/") + "/" + name
                entries.append((ino, mode, uid, gid, size, path))
                if mode & 0o170000 == 0o040000: todo.append((ino, path))
        if nb % 5 == 0 or not todo: say("walk: %d dirs, %d entries, %d dirs queued" % (ndirs, len(entries), len(todo)))
    tmp = idx_path + ".tmp"
    with open(tmp, "w", errors="surrogateescape") as f:
        for e in entries: f.write("%d\t%06o\t%d\t%d\t%d\t%s\n" % e)
        f.flush(); os.fsync(f.fileno())
    os.rename(tmp, idx_path)
    if os.path.exists(ck): os.unlink(ck)
    say("walk done in %.0f s: %d entries" % (time.time() - t0, len(entries)))

def local(path): return os.path.join(tree, path.lstrip("/"))
files = []; links = []; nbytes = 0
for ino, mode, uid, gid, size, path in entries:
    if "\n" in path or "\t" in path: problem("skipped, control character in name: %r" % path); continue
    t = mode & 0o170000
    if t == 0o040000: os.makedirs(local(path), exist_ok=True)
    elif t == 0o100000: files.append((ino, size, path)); nbytes += size
    elif t == 0o120000: links.append((ino, path))
    else: problem("special file not copied (mode %06o): %s" % (mode, path))
say("index: %d regular files, %.2f GiB; %d symlinks" % (len(files), nbytes / 2**30, len(links)))

# ---- symlinks ----
sl_path = os.path.join(dest, "SYMLINKS.tsv")
have = set(int(l.split("\t")[0]) for l in open(sl_path, errors="surrogateescape")) if os.path.exists(sl_path) else set()
links = [(i, p) for i, p in links if i not in have]
for k in range(0, len(links), 500):
    part = links[k:k + 500]
    out, bad = debugfs(["stat <%d>" % i for i, _ in part])
    if bad: stop("symlink stat failed: " + " | ".join(bad[:3]))
    blocks = re.split(rb"(?m)^debugfs: stat <(\d+)>$", out)
    tg = {int(blocks[j]): blocks[j + 1] for j in range(1, len(blocks) - 1, 2)}
    with open(sl_path, "a", errors="surrogateescape") as f:
        for ino, path in part:
            m = re.search(rb'Fast link dest: "(.*)"\n', tg.get(ino, b""), re.S)
            if m: target = m.group(1).decode(errors="surrogateescape")
            else:
                sp = os.path.join(stage, "L%d" % ino)
                o2, b2 = debugfs(["dump <%d> L%d" % (ino, ino)], cwd=stage)
                if b2 or not os.path.isfile(sp):
                    if not alive(): stop("device lost reading symlink %s" % path)
                    problem("symlink target unreadable (inode %d): %s" % (ino, path)); continue
                target = open(sp, "rb").read().decode(errors="surrogateescape"); os.unlink(sp)
            f.write("%d\t%s\t%s\n" % (ino, path, target))
            lp = local(path)
            try:
                os.makedirs(os.path.dirname(lp), exist_ok=True)
                if not os.path.lexists(lp): os.symlink(target, lp)
            except OSError as e: problem("symlink create failed %s: %s" % (path, e))

# ---- files ----
man_path = os.path.join(dest, "MANIFEST.tsv")
done = {}                                      # inode -> first path copied
if os.path.exists(man_path):
    for l in open(man_path, errors="surrogateescape"):
        f = l.rstrip("\n").split("\t", 3)
        if len(f) == 4: done.setdefault(int(f[0]), f[3]); done[("p", f[3])] = 1
# Manifests of earlier partial passes into the same tree (HOME_SEED=file,file): adopt their files.
for sp_ in [x for x in os.environ.get("HOME_SEED", "").split(",") if x]:
    if not os.path.exists(sp_): continue
    nad = 0
    with open(man_path, "a", errors="surrogateescape") as mf:
        for l in open(sp_, errors="surrogateescape"):
            f = l.rstrip("\n").split("\t", 3)
            if len(f) != 4 or ("p", f[3]) in done or not os.path.lexists(local(f[3])): continue
            mf.write(l if l.endswith("\n") else l + "\n"); done.setdefault(int(f[0]), f[3]); done[("p", f[3])] = 1; nad += 1
        mf.flush(); os.fsync(mf.fileno())
    say("adopted %d files from %s" % (nad, sp_))
def rank(e):
    ino, size, path = e
    for n, p in enumerate(first):
        if path.startswith(p): return (0, n, size)
    return (2 if any(x in path for x in LAST) else 1, 0, size)
pending = sorted([e for e in files if ("p", e[2]) not in done], key=rank)
left = sum(e[1] for e in pending)
say("to copy: %d files, %.2f GiB (already done: %d files)" % (len(pending), left / 2**30, len(files) - len(pending)))
man = open(man_path, "a", errors="surrogateescape")
copied = 0; cbytes = 0; t0 = time.time(); k = 0; failed = set(); nfailed = []
while k < len(pending):
    st = os.statvfs(dest)
    if st.f_bavail * st.f_frsize < MIN_FREE: stop("destination has under %d GiB free" % (MIN_FREE >> 30))
    batch = []; bb = 0; seen = set(); mlines = []
    while k < len(pending) and len(batch) < BATCH_FILES and (not batch or bb + pending[k][1] <= BATCH_BYTES):
        e = pending[k]; k += 1
        if e[0] in done or e[0] in seen:           # hard link to a file we already have or are fetching
            batch.append(e + (True,)); continue
        seen.add(e[0]); batch.append(e + (False,)); bb += e[1]
    fetch = [e for e in batch if not e[3]]
    tb = time.time()
    if fetch:
        out, bad = debugfs(['dump -p <%d> %d' % (e[0], e[0]) for e in fetch], cwd=stage)
        if bad:
            if not alive(): stop("device lost in a batch of %d files (first: %s): %s" % (len(fetch), fetch[0][2], " | ".join(bad[:3])))
            say("batch had errors with the device still up; retrying its %d files one by one" % len(fetch))
            for e in fetch:
                sp = os.path.join(stage, str(e[0]))
                if os.path.exists(sp): os.unlink(sp)
                out, bad1 = debugfs(['dump -p <%d> %d' % (e[0], e[0])], cwd=stage)
                if bad1 or not os.path.isfile(sp) or os.path.getsize(sp) != e[1]:
                    if not alive(): stop("device lost reading %s" % e[2])
                    problem("file unreadable, skipped (inode %d, %d bytes): %s: %s" % (e[0], e[1], e[2], " | ".join(bad1[:2])))
                    if os.path.exists(sp): os.unlink(sp)
                    failed.add(e[0]); nfailed.append(e[2])
                    if len(nfailed) > 200: stop("more than 200 unreadable files with the device up; something else is wrong")
    for ino, size, path, is_link in batch:
        if ino in failed: continue
        lp = local(path); os.makedirs(os.path.dirname(lp), exist_ok=True)
        if is_link:
            srcp = local(done[ino])
            if os.path.lexists(lp): os.unlink(lp)
            os.link(srcp, lp); h = "hardlink:" + done[ino]
        else:
            sp = os.path.join(stage, str(ino))
            if not os.path.isfile(sp): stop("no output for inode %d %s" % (ino, path))
            got = os.path.getsize(sp)
            if got != size: stop("size mismatch inode %d %s: got %d want %d" % (ino, path, got, size))
            hh = hashlib.sha256()
            with open(sp, "rb") as f:
                for blk in iter(lambda: f.read(4 << 20), b""): hh.update(blk)
            h = hh.hexdigest(); os.replace(sp, lp); done[ino] = path; cbytes += size
        mlines.append("%d\t%d\t%s\t%s\n" % (ino, size, h, path)); copied += 1
    sync_dest()                                # file data on disk before the manifest says so
    man.write("".join(mlines)); man.flush(); os.fsync(man.fileno())
    dt = time.time() - tb
    say("files %d/%d  %.2f of %.2f GiB  batch %d files %.1f MiB in %.0f s (%.1f MiB/s)  up to size %d" % (
        copied, len(pending), cbytes / 2**30, left / 2**30, len(batch), bb / 2**20, dt, bb / 2**20 / max(dt, 0.01), batch[-1][1]))
shutil.rmtree(stage, ignore_errors=True)
if nfailed: say("%d files could not be read and were skipped; see PROBLEMS.txt" % len(nfailed))
say("pass finished: %d files copied this run in %.0f s; %d of %d regular files are in the manifest" % (
    copied, time.time() - t0, sum(1 for e in files if e[0] in done), len(files)))
