# mutter: the pen's cursor on the hardware cursor plane

Ubuntu 26.04 ships mutter 50.1, where one native (KMS) cursor renderer exists per seat and the mouse pointer
owns it for the life of the session, even while hidden: `find_scanout_candidate()` re-asks for it every frame.
A tablet pen's cursor is therefore always composited in software, one full frame behind the pen, which on the
OnePlus Pad 4 reads as 100–250 ms of lag against a touchpad pointer that has none. Upstream fixed this
differently in 50.3 (hidden sprites get no renderer, MR !5126, with crash fallout), and Ubuntu 26.04 carries
none of it.

`0001-backends-native-Use-HW-cursor-for-tablet-tools-while-pointer-is-hidden.patch` (GPL-2.0-or-later, mutter's
licence) hands the native renderer to a tablet sprite while the cursor tracker says the pointer is hidden, and
back to the pointer the moment it is visible again. The hand-over gives the previous owner a software renderer
first, moves the native renderer, then drops the new owner's old software renderer, so no frame has a missing or
doubled cursor; a new `sprite-moved` signal lets Wayland cursor surfaces follow their sprite (frame callbacks for
Xwayland and wl_surface-cursor apps). Reviewed 2026-11-07 by three independent readers with each finding
adversarially checked: no defect in the patch; one pre-existing 50.1 race (the KMS thread keeps a raw sprite
pointer across an asynchronous replacement, hit only on tablet device removal) is exposed more often and is the
follow-up below.

## Build and install (on the tablet, Ubuntu 26.04 arm64; about 3 minutes)

```sh
# deb-src in /etc/apt/sources.list.d/ubuntu.sources: Types: deb deb-src
sudo apt update && sudo apt install build-essential devscripts quilt dpkg-dev && sudo apt build-dep mutter
mkdir -p ~/build/mutter/stock && cd ~/build/mutter && apt source mutter
(cd stock && apt download libmutter-18-0 gir1.2-mutter-18 mutter-common mutter-common-bin)   # rollback set
cd mutter-50.1
export QUILT_PATCHES=debian/patches QUILT_REFRESH_ARGS="-p ab --no-timestamps --no-index"
quilt import -P ubuntu/backends-native-Use-HW-cursor-for-tablet-tools.patch /path/to/0001-*.patch
quilt push && quilt refresh && quilt pop -a
dch --local +pen "d/p/ubuntu: use the HW cursor plane for tablet tools while the pointer is hidden"
DEB_BUILD_OPTIONS="nocheck parallel=$(nproc)" dpkg-buildpackage -b -uc -us
cd .. && sudo apt install ./libmutter-18-0_*+pen1_arm64.deb ./gir1.2-mutter-18_*+pen1_arm64.deb \
  ./mutter-common_*+pen1_all.deb ./mutter-common-bin_*+pen1_arm64.deb
sudo apt-mark hold libmutter-18-0 gir1.2-mutter-18 mutter-common mutter-common-bin
# log out and in
```

The hold also holds back gnome-shell updates that need a newer libmutter; when a mutter SRU appears, rebuild from
the new source with the same patch (a reject means a conflict with backported upstream changes).

Rollback: `sudo apt-mark unhold libmutter-18-0 gir1.2-mutter-18 mutter-common mutter-common-bin && sudo apt install
--allow-downgrades ~/build/mutter/stock/*.deb`, then log out and in.

## Verified 2026-11-07 (50.1-0ubuntu2.5+pen1, built and installed 18:48/19:22)

Sampling the DPU's cursor planes in `/sys/kernel/debug/dri/0/state` at 10 Hz while the owner hovered the pen with
the touchpad untouched: plane 94 carried a cursor whose position changed on every sample and whose image changed
as the pen crossed widgets; it went empty the moment the pen lifted and stayed empty through a 4.5 s pause; the
touchpad then put the arrow on the same plane. No criticals, no core dumps. The owner: "no noticeable lag".

## +pen2: the pre-existing KMS sprite race

`0002-backends-native-Drain-the-KMS-thread-before-a-sprite.patch` closes the one item the review confirmed. The
native cursor renderer gives the KMS thread a raw pointer to the sprite it follows and replaces it by posting a
task, so when a tablet device is removed `meta_clutter_backend_native_destroy_sprite()` could drop the sprite's
last reference while a cursor update on the KMS thread still queried it. The patch waits for the KMS thread to
drain its task queue (one synchronous no-op task; tasks are a FIFO) between the seat's renderer removal and the
unref, which also covers a sprite that lost the renderer in a hand-over just before. Touch sprites are skipped:
they never get a cursor renderer and one is destroyed at every finger lift, which must not pay a KMS round trip
(a second review caught the first draft doing exactly that). For pointer and tablet sprites the path is device
removal and teardown. The shutdown path already makes the same synchronous call from the main thread, and the
KMS thread never waits on the main thread, so it cannot deadlock; the second review traced every caller and the
backend's teardown order to confirm the KMS thread is alive whenever the destroy path can run.

Build: `quilt import` 0002 after 0001 (same `-P ubuntu/...` form), `dch --local +pen` (gives +pen2), build and
install as above — with `--allow-change-held-packages` on the `apt install`, since the +pen1 packages are on hold
(without it apt silently installs nothing). Installed and held 2026-11-07 20:30. Stress test: with the pen hovering, reload the touch module (`modprobe -r nt36536_ts; modprobe
nt36536_ts`, which removes the touchscreen and the pen for a moment) several times; gnome-shell must keep its pid,
`coredumpctl list gnome-shell` must stay empty, and the pen cursor must return to the hardware plane.

Stress test PASS 2026-11-07 20:47: five reloads with the pen hovering; shell pid unchanged, no core dump, no
critical; each cycle the plane emptied for a sample or two, then the recreated tablet sprite claimed the vacant
renderer ("Handing over ... (role -1) to sprite ... (role 1)", then "Realizing HW cursor") within two seconds.
Benign noise: logind "DeviceNotTaken" for the vanished touchscreen node, and one libinput pressure-offset note
at a re-probe.
