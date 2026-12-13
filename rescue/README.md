# iceland rescue

A small recovery system for the OnePlus Pad 4 that this port builds and owns: the port's own
kernel with a tiny initramfs built in, RAM-booted with `fastboot boot`. It is never flashed and
it changes nothing on the tablet unless an operator types a repair command with a token.

It was written between 2026-12-11 and 2026-12-13 after a SysRq emergency remount left the
tablet's root filesystem in a state the installed initramfs could not mount. With it the
tablet's data was copied out file by file, every storage unit was imaged, and the ext4 root
was repaired in place. Version 25 is the one that did that work, and this directory is that
version.

## What a booted rescue gives you

- A USB gadget, `1d6b:0104`, serial string `iceland-rescue`, with
  - a root shell on an ACM serial port (busybox `sh -i`, no login), and
  - eight removable **read-only** mass-storage units, one per UFS unit: `sda` is unit 0 and so
    on. On the host they show up as disks whose model is `lun0` to `lun7`. `userdata`, which
    holds the Ubuntu root, is a partition on unit 0.
- The kernel log on the tablet's own screen (the bootloader's splash framebuffer used as an
  `efifb` early console), and four status squares at the right edge, repainted every second:
  1. heartbeat: white and dark grey in turn while the rescue init runs
  2. green when a USB device controller exists, magenta when none does
  3. green when the host has configured the gadget, grey when bound without a host, magenta
     when not bound
  4. green when UFS disks are present, magenta when none are
- A status line in the kernel log (`iceland-rescue: status t=... udc=... state=... sd=...
  cpus=...`), about every ten seconds for the first three minutes and about every minute after
  that.
- One CPU. CPUs 1 to 7 are taken offline before the first storage unit is offered to the
  host, and after 90 seconds at the latest. See "Known limits".
- The hardware watchdog is kept quiet, and the charger stack is built in, so the tablet charges
  and asks its supply for 9 V while it sits in the rescue.
- e2fsprogs 1.47.2 under `/ir/e2fs` (run a tool with `ir-e2 TOOL ARGS`), and `ir-fsck`, which
  wraps the check and repair of the root filesystem in a fixed, gated procedure.
- `irfb dump` writes the framebuffer to standard output, `irfb fill` paints rectangles.

Why the initramfs is built into the kernel: this bootloader ignores the ramdisk inside a
`fastboot boot` image. It appends the flashed `vendor_boot` and `init_boot` ramdisks instead.
So the rescue userspace lives in the kernel image under its own directory `/ir`, and the
kernel command line in the built-in device tree says `rdinit=/ir/init`. The rescue therefore
runs nothing from the flashed ramdisks. The bootloader still has to be able to load them:
what it does with an `init_boot` it cannot parse has not been tried.

## Layout

| Path | What |
|---|---|
| `build-rescue.sh` | builds the image from the port's kernel tree and rootfs tree |
| `initramfs/init` | the rescue init (v7) |
| `initramfs/ir-fsck` | check, rehearse and repair the ext4 root (v2) |
| `initramfs/ir-e2` | run one of the bundled e2fsprogs tools |
| `initramfs/irfb.c` | framebuffer fill and dump through `/dev/mem` |
| `initramfs/e2fsck.conf`, `initramfs/e2fs-SOURCE.txt` | go into `/ir/e2fs` |
| `initramfs/initramfs.list.in` | what the built-in initramfs contains |
| `initramfs/flown-v25.sha256` | checksums of every file in the v25 initramfs as it flew |
| `kernel/` | two diagnostic kernel patches, applied only for a rescue build |
| `host/acm.py` | run one command on the rescue shell from the host |
| `host/acm-put.py` | send a file into the rescue's RAM filesystem (see "Known limits") |
| `host/bat-sample.sh` | one battery, charger and CPU sample |
| `host/raw-image.sh` | raw image of every storage unit with GNU ddrescue |
| `host/copy-home.py` | resumable file-level copy out of `userdata` with `debugfs -c` |
| `host/read-extents.py`, `host/hash-by-extents-direct.py`, `host/cmp-sparse.py` | verify copies against the device |
| `host/undo-blocks.py` | list the blocks an e2fsck undo file would put back |

Everything is BSD-3-Clause except the two kernel patches (`kernel/README`). No binaries are
kept here. busybox, e2fsprogs and their libraries are copied unchanged from the port's rootfs
tree at build time; `initramfs/e2fs-SOURCE.txt` names the packages and their licences and
travels inside the image.

## Build

```
rescue/build-rescue.sh KSRC KOBJ ROOTFS OUT [NAME] [JOBS]
```

`KSRC` and `KOBJ` are the kernel tree and object directory that
`scripts/build-mainline-kernel.sh` uses, `ROOTFS` is the port's rootfs tree, `OUT` is a new
directory. The script needs `clang`/`ld.lld`, `aarch64-linux-gnu-gcc` (for `irfb`),
`mkbootimg`, `unpack_bootimg` and `avbtool`.

The kernel tree is edited in place and restored when the script ends. The header of the script
lists the edits and the conditions under which it refuses to start. The result is
`OUT/ir-NAME.img`, with `OUT/SHA256SUMS` and the kernel configuration that was used.

The image that flew, v25, was built on 2026-12-13 by an earlier form of this script with fixed
paths, from the pinned Perpetua commit with `kernel/patches` 0001 to 0132:

| File | sha256 |
|---|---|
| kernel `Image` | `da069e7aa7c2eb7fb02f61edd40d878e71295d732a89d7756924f1d04f8b4bf2` |
| boot image | `d7fd76bb88681a974bb24188f5b1c1c23f398647f7c9842fcdc473e1bd9a78b9` |

A rebuild does not reproduce those two hashes, because the kernel embeds its build number and
build time. The initramfs contents can be compared exactly: the script prints how many staged
files equal `initramfs/flown-v25.sha256`.

`build-rescue.sh` in the form kept here was run once, on 2026-12-13, on the tree v25 was built
from: 20 of 20 staged files equal to the flown ones, kernel and boot image of the same sizes
as v25, kernel tree and `.config` restored. That image has not been booted on the tablet. Treat
the first image from any rebuild as untested until it has flown.

## Fly

The tablet must be in fastboot mode (hold Power and Volume Down). Then, on the host:

```
fastboot boot OUT/ir-NAME.img
```

Nothing is written to flash and the active slot is not touched. Power the tablet off or reboot
it and the rescue is gone. Wait for the gadget, then talk to it:

```
lsusb | grep 1d6b:0104
rescue/host/acm.py 'cat /sys/devices/system/cpu/online; cat /ir/log/status.txt'
```

`acm.py` finds the ACM port by USB id, never by name, runs one command and prints its output.
The port's normal initramfs has a debug gadget with the same USB id and the serial string
`iceland-debug`. Tell the two apart by the serial string, and stop any loop that talks to the
rescue shell before the tablet boots normally.

Reading the storage units from the host needs read permission on the block devices;
`raw-image.sh` prints the `setfacl` command when it lacks it. The units are read-only on the
tablet side whatever the host does.

Rules that came out of the flights:

- Check `cpus` is `0` before reading storage. Do not bring CPUs back online.
- One reader at a time on the storage units.
- Keep the host awake. A sleeping host ends the session.
- The clock starts unset. Set it from the host before any repair:
  `acm.py "date -u -s @$(date -u +%s)"`.

## Repairing the root filesystem

`ir-fsck` works on the partition named `userdata`, insists that it is ext4 with the label
`UBPAD4_ROOT` and not mounted, and sets the kernel's read-only flag on it for every step that
only looks.

```
ir-fsck info              superblock summary, repair token, what ran in this boot
ir-fsck check             e2fsck -fn: full check, changes nothing
ir-fsck rehearse          copy the metadata into RAM, repair the copy, check it again
ir-fsck probe TOKEN BLOCK write test on one free block, old content put back and verified
ir-fsck repair TOKEN      e2fsck -fy with an undo file, then a second full check
ir-fsck undo TOKEN        put back every block the repair overwrote
ir-fsck status [STEP [N]] what is running, exit codes, last lines of a step
ir-fsck export            logs and undo file as a tar on storage unit 7, for the host to read
ir-fsck attach | detach   offer the disk to the host again (read-only) / take it away
```

The token is `REPAIR-` plus the first eight characters of the filesystem UUID, printed by
`info`. Typing it is the operator's statement that the owner said yes and that a verified
backup exists. `repair` refuses unless `check`, `rehearse` and `probe` ran and passed in the
same boot, unless one CPU is online, the clock is set and 4 GB of memory are free. The long
steps detach from the serial line, so a dropped cable does not interrupt them.

Before a repair: copy the data out, image the units, and keep the undo file (`export`) after
it. The undo file is only valid until the filesystem is next mounted read-write.

The script can be exercised on a laptop against an image file through its test hooks
(`IR_DEV`, `IR_RUN` and the others named in its header). That is how the repair of 2026-12-13
was rehearsed against a copy of the tablet's metadata before it ran on the tablet.

## Known limits

- **All CPUs online plus storage reads lock the tablet up** (hard lockup reports on the
  screen; flights 29 to 32 and 34). The cause is not known. The single-CPU rule is a
  workaround, not a fix.
- **Reads are slow**, 11 to 17 MiB/s over the gadget. A full image of the 512 GB unit takes
  most of a day.
- **`acm-put.py` has a design error.** It relies on Ctrl-D meaning end of file. That holds on
  a fresh shell and fails once the shell on the port has been restarted, when the tty is left
  in raw mode. It failed that way on flight 35. Tools belong in the image, not in a side-load.
- The gadget stopped answering once on flight 35 after a failed side-load, while the tablet
  itself kept running. The cause is not known.
- The two kernel patches and the `initcall_blacklist` that keep the bootloader's splash alive
  are diagnostics for this one panel. The rescue has no display driver and no input: the
  screen only shows the log and the squares, and everything is driven from the host.
- The shell on the ACM port is root without a password. Anyone with the cable has the tablet.
- `build-rescue.sh` edits the kernel tree in place. Do not run a second kernel build in the
  same tree while it runs.

## Not here

Images, kernel binaries, flight logs, photos and the notes of the incident stay with the
owner's backup, not in this repository. So do the one-off scripts of the incident (resume
wrappers for the copy, the post-repair verification with its file lists).
