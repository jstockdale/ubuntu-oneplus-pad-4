#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# Run one command on the rescue shell over the ACM port and print its output.
import os, sys, termios, time, select
import glob
def find(vid="1d6b", pid="0104"):
    # The rescue gadget's ACM port by USB id. Never assume ttyACM0: other boards use that name too.
    for t in sorted(glob.glob("/sys/class/tty/ttyACM*")):
        p = os.path.realpath(t + "/device")
        while len(p) > 1 and not os.path.exists(p + "/idVendor"): p = os.path.dirname(p)
        try:
            if open(p + "/idVendor").read().strip() == vid and open(p + "/idProduct").read().strip() == pid:
                return "/dev/" + os.path.basename(t)
        except OSError: pass
    return None
if sys.argv[1] == "--find":  # print the port and exit; an optional VID:PID is for testing the lookup only
    d = find(*sys.argv[2].split(":")) if len(sys.argv) > 2 else find()
    if d: print(d); sys.exit(0)
    sys.exit(3)
dev = find(); cmd = sys.argv[1]; tmo = float(sys.argv[2]) if len(sys.argv) > 2 else 15
if not dev: sys.stdout.write("ACM-ERROR: no rescue gadget ACM port (1d6b:0104)\n"); sys.exit(3)
fd = os.open(dev, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
a = termios.tcgetattr(fd); a[0] = 0; a[1] = 0; a[3] = 0; a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
termios.tcsetattr(fd, termios.TCSANOW, a)
time.sleep(0.2)
try:
    while os.read(fd, 65536): pass
except BlockingIOError: pass
mk = "IRDONE%d" % os.getpid()
os.write(fd, ("\n%s; echo %s$?\n" % (cmd, mk)).encode())
buf = b""; end = time.time() + tmo
while time.time() < end:
    r, _, _ = select.select([fd], [], [], 0.5)
    if r:
        try: buf += os.read(fd, 65536)
        except BlockingIOError: pass
        # marker followed by a digit = the echo's output, not the typed command line
        i = buf.rfind(mk.encode())
        if i >= 0 and buf[i+len(mk):i+len(mk)+1].isdigit() and b"\n" in buf[i:]: break
sys.stdout.write(buf.decode(errors="replace").replace("\r", ""))
