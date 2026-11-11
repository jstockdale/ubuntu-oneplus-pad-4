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

## +pen3: the ghost pen cursor after lock, resume or rotation

`0003-clutter-stage-Do-not-re-pick-a-tablet-sprite-whose-t.patch` fixes a stock 50.1 behaviour the hardware
cursor made more visible. A pen's sprite outlives proximity, parked at its last coordinates; every re-pick of all
sprites after a relayout (the lock screen appearing, a resume from suspend, monitors-changed, rotation) and
meta-backend's update_cursors on monitors-changed handed the parked sprite a focus actor and a cursor again, so a
pen cursor appeared at the old position with the pen nowhere near the tablet (observed 2026-11-07 20:51: power key
→ lock + suspend → the cursor came up with the screen on the hardware plane, moved to software when the touchpad
took the plane, and stayed). The patch gives ClutterSprite a `parked` flag: set in clutter_stage_emit_event right
after the PROXIMITY_OUT focus clear, cleared by any event from the tool (proximity-in, motion, button).
clutter_stage_pick_and_update_sprite returns early for a parked sprite (covering every re-pick caller),
update_devices_in_view_foreach_cb and meta-backend's update_cursor_foreach_cb skip it, and
meta_seat_native_maybe_ensure_cursor_renderer refuses it a renderer, which also keeps the 0001 hand-over rules
away from it. Pointer and touch sprites are untouched. The new `clutter_sprite_is_parked` is exported from
libmutter-clutter (libmutter calls it), and Ubuntu's rules set `DPKG_GENSYMBOLS_CHECK_LEVEL=4`, so a new symbol
is a hard build error. Before building +pen3 add ` clutter_sprite_is_parked@Base 50.1-0ubuntu2.5+pen3` to
`debian/libmutter-18-0.symbols`, in alphabetical place in the `libmutter-clutter-18.so.0` section (after
`clutter_sprite_invalidate_cursor`). The first +pen3 build on 2026-11-07 learned this the long way: it failed in
dh_makeshlibs and the generated `debian/libmutter-18-0/DEBIAN/symbols` was copied over the file, which also re-tags
`clutter_backend_get_global_cursor_type` (Ubuntu lists it with a future version). The patch's ordering relies on
Ubuntu's synchronous PROXIMITY_OUT processing (see the commit message); under stock 50.1 routing an eraser flip
could leave the sprite parked until its first motion.

Test: hover the pen, lift it away, short-press the power key (lock + suspend), wake: no pen cursor. Then the same
with the pen still hovering: its cursor must still be there and follow. Then rotate the tablet with the pen away.
**PASS 2026-11-07 23:00** (installed and held 22:50): parked pen + lock/suspend/resume: no ghost; hovering pen: cursor
kept and following. The rotation part could not run: the tablet has no accelerometer on the Linux side yet (sensors
rung, docs/sensors-plan.md).

## +pen4 (2026-11-10): gnome-shell crash on a touch tab tear-off — upstream fix backported

Symptom (owner, 2026-11-10): tearing a tab out of a window and dropping it back into the tab bar **by touch** crashed
gnome-shell; the same with the mouse did not. Core (apport, 16:14:40): SIGSEGV in `touch_can_grab_surface+8`
(src/wayland/meta-wayland-touch.c), reached from `activation_activate` → `maybe_activate` → `token_can_activate` →
`meta_wayland_seat_get_grab_info` → `meta_wayland_touch_find_grab_sequence`: the client (Chrome was the app running)
asks xdg-activation to activate the new window with the touch serial, mutter walks the touch sequences, and one has
`focus_surface == NULL` (every other reader in that file checks it; this one dereferenced it). Ubuntu's 50.1-0ubuntu2.5
carries the focus/current touch-surface split but not its fix.

Fix: upstream commit 13ed6caed4580d6d1ee8812a4d180ea8b5035ddc "wayland/touch: Do not crash on empty focus surface"
(Alessandro Astone, Canonical; main 2026-10-23; work item 4871, MR 5375) — a three-line NULL check. Carried here as
`0004-wayland-touch-Do-not-crash-on-empty-focus-surface.patch` with the upstream author kept and an iceland note.
Not ours to upstream; Ubuntu will get it with a mutter SRU — drop 0004 when `apt changelog mutter` shows it.

Not implicated: the three +pen patches (they do not touch the Wayland touch code), the kernel (#66/#67), and the torch
work (the LED class driver has no path into this; the `iceland-torch` Shell extension was present but not enabled at
the time). Build and install: `quilt import -P ubuntu/wayland-touch-Do-not-crash-on-empty-focus-surface.patch 0004-*.patch`
after 0003, `dch --local +pen` (gives +pen4), build and install as for +pen2/+pen3 (`--allow-change-held-packages`,
re-hold); the new libmutter loads at the next login. Reproduction protocol for the check: Chrome or GNOME Console with
two tabs, drag one tab out by finger into its own window, drag it back into the first window's tab bar, repeat five
times; before the fix the shell restarts (apport writes `/var/crash/_usr_bin_gnome-shell.1000.crash`).
