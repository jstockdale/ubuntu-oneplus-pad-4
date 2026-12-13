#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# Copy one file from the laptop into the rescue shell's RAM filesystem over the ACM port:
# base64 text down the serial line, decoded there, sha256 compared at the end.
# usage: acm-put.py HOSTFILE TABLETPATH [PORT]     (PORT only for testing against a pty)
# Writes a file under the rescue ramdisk only. It never names a block device.
# IR_PUT_MAX (seconds, default 150) bounds the whole transfer. On any failure after the tablet
# side started decoding, one end-of-file is sent so that the shell comes back to its prompt.
import os, sys, termios, time, select, base64, hashlib, glob
def find(vid="1d6b", pid="0104"):
    for t in sorted(glob.glob("/sys/class/tty/ttyACM*")):
        p = os.path.realpath(t + "/device")
        while len(p) > 1 and not os.path.exists(p + "/idVendor"): p = os.path.dirname(p)
        try:
            if open(p + "/idVendor").read().strip() == vid and open(p + "/idProduct").read().strip() == pid:
                return "/dev/" + os.path.basename(t)
        except OSError: pass
    return None
src, dst = sys.argv[1], sys.argv[2]
dev = sys.argv[3] if len(sys.argv) > 3 else find()
if not dev: sys.exit("ACM-ERROR: no rescue gadget ACM port (1d6b:0104)")
if not dst.startswith("/ir/") and len(sys.argv) <= 3: sys.exit("refusing: the target must be under /ir/")
if any(c in dst for c in " '\"$`;&|<>\\\n"): sys.exit("refusing: plain path only")
data = open(src, "rb").read(); want = hashlib.sha256(data).hexdigest()
text = base64.encodebytes(data)          # 76-column lines, newline terminated
fd = os.open(dev, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
a = termios.tcgetattr(fd); a[0] = 0; a[1] = 0; a[3] = 0; a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
termios.tcsetattr(fd, termios.TCSANOW, a)
time.sleep(0.2)
buf = b""
def pump(t=0.0):
    global buf
    r, _, _ = select.select([fd], [], [], t)
    if r:
        try: buf += os.read(fd, 65536)
        except BlockingIOError: pass
def wait(mark, tmo):
    end = time.time() + tmo
    while time.time() < end:
        pump(0.2)
        if mark in buf: return True
    return False
MAX = float(os.environ.get("IR_PUT_MAX", "150")); dead = None; started = False
def bail(msg):
    # Leave the shell usable: if "base64 -d" is still reading, end its input exactly once.
    if started and b"IREOF" not in buf:
        try: os.write(fd, b"\n\x04")
        except OSError: pass
        back = wait(b"IREND", 15)
        msg += "; decoder ended and shell is back at its prompt" if back else "; SHELL MAY STILL BE READING INPUT: send one Ctrl-D before anything else"
    sys.exit("ACM-ERROR: " + msg)
def send(b):
    off = 0; end = time.time() + 30
    while off < len(b):
        if time.time() > end: bail("the port stopped taking data at byte %d" % off)
        if dead and time.time() > dead: bail("over the %d s limit at byte %d of %d" % (MAX, off, len(b)))
        pump(0)
        _, w, _ = select.select([], [fd], [], 0.5)
        if not w: continue
        try: n = os.write(fd, b[off:off + 2048])
        except BlockingIOError: continue
        off += n; end = time.time() + 30
pump(0.3); buf = b""
# The markers are typed with '' inside so that the echo of the command line never matches them.
send(("\nstty -echo; echo IR''RDY; base64 -d > %s; echo IR''EOF$?; stty echo; sha256sum < %s; echo IR''END\n" % (dst, dst)).encode())
if not wait(b"IRRDY", 15): sys.exit("ACM-ERROR: the shell did not get ready; got: %r" % buf[-200:])
started = True; t0 = time.time(); dead = t0 + MAX; send(text); send(b"\x04")
if not wait(b"IREND", max(10.0, dead - time.time())): bail("no end marker; got: %r" % buf[-300:])
out = buf.decode(errors="replace").replace("\r", "")
rc = out.split("IREOF", 1)[1][:1] if "IREOF" in out else "?"
got = ""
for l in out.split("IREOF", 1)[-1].splitlines():
    w = l.split()
    if w and len(w[0]) == 64 and all(c in "0123456789abcdef" for c in w[0]): got = w[0]
ok = (rc == "0" and got == want)
print("%s: %d bytes as %d base64 bytes in %.1f s; decode exit %s; sha256 %s" % (dst, len(data), len(text), time.time() - t0, rc, "MATCH " + want if ok else "MISMATCH want %s got %s" % (want, got or "nothing")))
sys.exit(0 if ok else 1)
