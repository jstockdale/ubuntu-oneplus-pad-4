# Porting log

Oldest first, new entries appended at the end. Every entry records what was done, what was observed (with the
command or file that shows it), and what it changed about the plan. Claims
about the hardware belong in `hardware-status.md` once they have evidence;
this file is the narrative.

## 2026-10-29 — project scaffolded

Decisions taken (and why):

- **Ubuntu 26.04 LTS** as the base: it carries Mesa 26, which has the initial
  Adreno 840 (Gen 8) support, so the GPU stack needs no backports. This is the
  one deliberate divergence from the gts9u template's 24.04.
- **GNOME on Wayland** and **Waydroid**, matching the template, so the device
  packages and docs stay structurally identical across ports.
- **Kernel = pinned [denialwm/linux-perpetua](https://github.com/denialwm/linux-perpetua)**,
  branch `perpetua/v7.3`, rather than the template's pinned-torvalds-plus-
  local-patches: Perpetua *is* the device source for iceland (DTS, panel,
  touch, backlight, speaker, Type-C mux drivers, and the `android-gki` boot
  packaging tool). Our `kernel/` carries only Ubuntu-facing config fragments
  and a (currently empty) patch directory. The pin is recorded in
  `scripts/fetch-perpetua.sh` and must move deliberately — upstream is
  landing camera support at a fast clip (CAMSS + four sensor drivers merged
  2026-10-25..28).

Facts established without hardware (sources in the repo's README and the
research notes in `~/projects/arch-oneplus-pad-4`):

- OnePlus Pad 4 = OPD2514 = Perpetua device `iceland`, SoC SM8850-AC
  ("kaanapali"), Adreno 840, 13.2″ 3392×2400 144 Hz, Wi-Fi-only, no microSD,
  no fingerprint.
- The iceland DTS already wires USB-C DP alt mode (`mdss_dp0` +
  `usb_dp_qmpphy`), dual-DSI NT36536 panel, SPI touch, KTZ8869 backlight, 6×
  TFA9865, WCD9395 + USBSS mux, WCN7860 (ath12k, `pci17cb,110e`), oplus
  battery manager. The modem node is deleted. Firmware is expected under
  `/lib/firmware/qcom/kaanapali/iceland/` (seen in the DTS:
  `adsp.mbn`, GPU zap `gen80200_zap.mbn`).
- Microphone and camera are the two gaps the Denial device matrix admits;
  camera kernel work is in flight upstream.

Open questions carried into the next session (also mirrored in
`boot-strategy.md`'s assumptions table): product string for the installer
gate, `fastboot boot` support, init_boot size margin, userdata raw-flash
behaviour, vendor-ramdisk concatenation hygiene, the full firmware file list,
suspend/battery behaviour under GNOME, stylus and sensors existence.

Next steps, in order:

1. `scripts/check-build-deps.sh` on the build host; fix what it reports.
2. `fetch-perpetua.sh` + `build-mainline-kernel.sh` — get a configured build
   with our fragments merged and the symbol check green (no hardware needed).
3. Obtain the stock OTA package for the installed firmware;
   `stage-stock-images.sh` and `stage-firmware.py record`.
4. Minimal-profile rootfs + first `fastboot boot` attempt (assumption 3), with
   USB networking + SSH as the only goal.
5. Only then the desktop profile, Waydroid, and the release pipeline
   end-to-end.

## 2026-10-29 — OTA located; the iceland-mainline ecosystem discovered

- Installed build identified from Oxygen Updater: `OPD2514_11.A.38_0380_202608042337`
  = **OxygenOS 16.0.10.501(EX01), GLO region** (catalog: roms.danielspringer.at
  OTA API). Full package: 6.74 GiB, MD5 `56fac9cb6aadebfb4104a7b2e7df6bcb`.
  The pending update is `11.C.08` = **ColorOS 17.0.0.101** — deliberately
  declined (OxygenOS is the base every iceland port was developed on; ColorOS
  unlock policy risk). Auto-update is to stay off on the dev unit.
- Discovered a second, further-along port ecosystem:
  **github.com/mzakamin-hub/{iceland-mainline,iceland-linux,iceland-firmware}**
  (+ iceland-u-boot; Fedora 44, U-Boot in boot_b, GRUB, btrfs on userdata,
  dual boot with BlissROM; kernel = patch queue on linux-next "7.4 base").
  Their hardware answers adopted as strong priors, each still to be confirmed
  on our unit: `fastboot getvar product` = **canoe**; `fastboot boot` works;
  sparse-flashing userdata works; stock 11.A.38 wanted on **both slots**;
  working camera/sensors/pen/DP; no SuperVOOC.
- Fixed in this repo accordingly: the installer's product gate now uses the
  repo constant `configs/install/expected-fastboot-product` (= canoe) instead
  of the OTA metadata product (OPD2514) — those are different namespaces and
  the old gate would have refused every real device.
- `mzakamin-hub/iceland-firmware` is built from stock **11.A.38** (our exact
  build) and its `MANIFEST.tsv` documents each blob's stock source path —
  next session: use it to replace the guessed `source` paths in
  `configs/firmware/iceland.toml` before the first `record` run.

## 2026-10-29 (later) — GLO support decided; handoff semantics understood

- Decision: this port targets the **GLO** variant (our dev unit's region).
- Read Perpetua's fdt-handoff binding and history: `stock-model` /
  `stock-compatible` / `stock-bootargs` are each "one of these" string
  arrays, ANDed; the model match exists because the **RedMagic 11 Pro shares
  the qcom,canoe bootloader**. A mismatch boots the vendor tree "as usual" —
  i.e. a silently dead tablet on mainline. The pinned DTS names only the IN
  model ("...Canoe MTP,iceland-O IN"), so a GLO mismatch is likely.
  `scripts/check-handoff-match.sh` now verifies model+compatible offline
  against the staged stock `vendor_boot.img`; stock-bootargs
  (`oplusboot.prjname=25978`) is ABL-appended at boot and only verifiable on
  the first RAM boot.
- Found and defused an initramfs landmine: the built-in tree's bootargs say
  **`rdinit=/rescue/mainline-init`** (Perpetua's boot userspace layout). Our
  initramfs now ships a `/rescue/mainline-init -> /init` symlink via the
  `iceland-rescue-init` initramfs-tools hook (zero kernel delta), and
  `make-initramfs.sh` refuses an archive without it.

## 2026-10-29 (evening) — GLO handoff fully verified offline; no patch needed

Measured from the staged GLO 11.A.38 firmware plus the running unit
(SELinux blocks adb's /proc/device-tree reads on OxygenOS; properties and
the OTA's own images do not lie):

- `ro.boot.dtb_idx=12` → base FDT = "CanoeP v2 SoC" (`qcom,canoep`);
  `ro.boot.dtbo_idx=6` → board overlay 06 of ten (five board variants ×
  two silicon families in dtbo).
- Overlay 06 root: model **"Qualcomm Technologies, Inc. Canoe
  MTP,iceland-O IN"** — identical to the pinned stock-model even on GLO
  firmware (OnePlus ships the IN board string for project 0x657a/25978
  globally) — and compatible "qcom,canoe-mtp qcom,canoe qcom,canoep-mtp
  qcom,canoep qcom,mtp", which contains the pinned `qcom,canoe`.
- `ro.boot.prjname=25978` matches stock-bootargs.
- VERDICT (scripts/check-handoff-final.sh): all three handoff legs MATCH;
  the pinned Perpetua tree accepts this unit unpatched. Assumption 5's
  product gate ("canoe") still gets its direct confirmation at first
  fastboot contact.

Tooling hardened along the way by real-world contact: quoted-string
parsing in check-handoff-match.sh, the pipefail/head trap in
inspect-dtbo.sh, zip-direct payload extraction in stage-stock-images.sh,
and check-handoff-final.sh for the composed-root question.

## 2026-10-29 (night) — shared workdir; firmware staged end-to-end; kernel rebuild

- Workdir relocated to user-owned **/srv/ubuntu-iceland** so Claude's
  sandboxed shell runs and verifies every root-free stage directly; only
  rootfs/initramfs/image keep sudo. In-image ownership made
  builder-independent (forced --owner=0 at both merge points).
- **Firmware chapter closed offline**: 28/28 phase-1 files staged from the
  owner's own OTA and hash-verified against the iceland-firmware 11.A.38
  manifest — including the pil-join (adsp/cdsp ×4) and FwUp-strip (touch)
  reimplementations, byte-exact on first run. Three real-world extraction
  lessons now in stage-firmware.py: EROFS/ext4/vfat by superblock magic,
  debugfs rdump for ext4, MTOOLS_SKIP_CHECK=1 for the zero-CHS NON-HLOS
  vfat (reproduced on a scratch image before shipping).
- First kernel build attempt died with a buried make Error 2; the 1000-line
  scrollback holds only successful lines. Box has 8 cores/14 GB and was
  simultaneously extracting a 6.7 GB payload — OOM during the vmlinux link
  is the working theory. Clean rebuild (relocation invalidated the old
  build dir's absolute paths anyway) now running detached under Claude's
  watch at -j6.

## 2026-10-30 — kernel green; the merge_config lesson

Both earlier build failures were one bug: scripts/kconfig/merge_config.sh
re-resolves through alldefconfig, which re-defaulted CONFIG_DRM_MSM (a
symbol no fragment mentions), demoting DRM_KMS_HELPER to =m and killing
the vmlinux link on undefined DRM helper symbols. Proven by config diff
plus an A/B of both merge strategies; fixed as append + olddefconfig.
The OOM theory was wrong.

Clean build: Linux 7.3.0+ at pin 7c98a10e, Image 42.8 MB with the iceland
DTB built in, 939 stripped modules (18 MB), fragment guard green on the
as-built config, and the built DTB's fdt-handoff matching every value
verified against the GLO unit. Artifacts staged with hashes under
out/kernel-iceland. Also ready ahead of first boot: the factory-data
capture script with its mock-tablet test (tests/check-capture-script.sh),
NOPASSWD sudo on dev images, and the DRM-streaming roadmap row.

Next: checkpoint 2 (minimal rootfs, sudo), then initramfs, test image,
tablet prep, RAM boot.

## 2026-10-29 (late night) — tablet unlocked; every live assumption confirmed

Pre-unlock snapshot banked (1,783 props, work/). Live fastboot contact:
**product: canoe** (assumption 5 closed on hardware), current-slot b,
unlocked: no → `fastboot flashing unlock` → confirmed on-device → wipe →
verifiedbootstate **orange**, vbmeta.device_state **unlocked**, still
slot _b. Active slot B means the unit has OTA'd and both slots are
populated: the empty-slot EDL hazard is retired for this device. Unit
serial of the owner's tablet banked off-repo (future factory-capture label). ColorOS 17 note: the
catalog offer came via Oxygen Updater only; stock's staged rollout has
not reached this unit; auto-update disabled regardless (and the wipe
removed Oxygen Updater itself).

Remaining before the RAM boot: rootfs (checkpoint 2) → initramfs →
test image. The tablet side is done.

## 2026-10-29 (midnight) — RAM-boot image ready; the initramfs education

Checkpoint 3 closed the hard way, every lesson caught by a gate rather
than a dark panel: MODULES=most blew the 8.4 MB init_boot budget (17.3 MB
— mostly udev hwdb and the module tree); MODULES=list left 13.2 MB of
stock payload; the trim hook plus the measured udev removal (verified
against the shipped scripts: wait_for_udev no-ops, resolve_device uses
blkid, the polling loop is the designed wait-for-root fallback) landed
2.53 MB with a 5.9 MB margin. The closure audit caught two real defects
en route: Ubuntu's own orphaned mount.fuse3, and the klibc runtime that
is no library but the INTERP of thirteen boot utilities. The real
system's udev is untouched: coldplug replays everything after
switch_root.

test-boot.img: 45,350,912 bytes (kernel with built-in DTB + the 2.53 MB
initramfs, v4, unsigned-footer). Known wrinkle: stock header OS version
fields read as unset and are mirrored as such. Next: fastboot boot.

## 2026-10-30 — Attempts 1–3 dark; the decompressor finds the bug

Three RAM boots (`fastboot boot test-boot.img`), three identical results:
"Booting OKAY", panel dark, the device gone from USB entirely, no
self-reboot (built-in `panic=0` makes a panic and a healthy headless boot
look alike — noted for later, fixed in the diag image). Attempt 2 flew an
ACM debug gadget in init-top that raced dwc3's asynchronous UDC
registration; attempt 3 flew the fixed script (backgrounded 30 s poll,
verified byte-for-byte in the flown archive) and still nothing — a clean
negative: the kernel never reached our initramfs.

Working the boot chain backwards found two candidate killers:

1. **The fdt-handoff match is stricter at runtime than offline.** Reading
   `arch/arm64/kernel/fdt-handoff.c`: `stock-model` is an exact `strcmp`
   against the *live* root model and `stock-bootargs`
   (`oplusboot.prjname=25978`) a word-match against the *live*
   `/chosen/bootargs` — both of which ABL composes at boot, and nothing
   guarantees RAM boots get the dtbo overlay applied. A failed match
   boots the Android tree silently (dark, dead USB); a passed match that
   then errors hangs on `cpu_relax()` forever. Both invisible.

2. **The ramdisk layout was fatal all along.** ABL prepends the stock
   vendor ramdisk — LZ4-legacy — to ours, and Ubuntu's initramfs-tools
   emits a *plain cpio segment first*. The kernel's LZ4-legacy decoder
   (`lib/decompress_unlz4.c`) has no end-of-stream marker: after the
   vendor frame it reads the next four bytes as a chunk size, and ASCII
   `0707` is an ~0.8 GB chunk. In the no-fill path there is not even a
   bounds check before `LZ4_decompress_safe` eats garbage; the whole
   unpack fails before PID 1 (`init/initramfs.c`). Android never hits
   this because its chain is LZ4 end to end; Perpetua's rescue ramdisk is
   a single LZ4 stream. Ours was the odd one out — and the old
   `make-initramfs.sh` gate even documented the prepend while blessing
   the layout that breaks under it.

Fixes, all verified offline: `make-initramfs.sh` now repacks the archive
as **one LZ4-legacy frame over the concatenated raw cpio bytes**
(entry-exact, decoded by the kernel as successive cpio archives, exactly
like stock's vendor+generic pair) and its gate now enforces LZ4-from-
byte-0. `make-diag-bootimg.sh` builds the attempt-4 image with no root
and no rootfs writes: the repacked initramfs plus an LZ4 overlay segment
carrying `scripts/diag/iceland-usb-debug-beacon` (ACM stream on UDC,
forced reboot after a 30 s UDC timeout), and a diagnostic kernel —
handoff match loosened to compatible-only (`qcom,canoe`/`qcom,canoep`,
covering a skipped dtbo) and `panic=0` → `panic=10` — built from the
release worktree and reverted after. Outcome map: ACM = read the log;
reboot ~15–25 s = post-handoff panic; reboot ~35–50 s = userspace ran,
USB never probed; dark = handoff hang or match still failing. RAM boot
only; nothing diagnostic is ever flashed.

## 2026-10-30 (later) — The control pair solves it: ABL ignores RAM-boot ramdisks

Flights 4–7 (gadget console, built-in watchdog, clk/pd sweep disabled)
all died identically: gadget on the bus at T+1 s, dead by ~T+6 s, reset
with no panic delay. Nothing kernel-side moved the needle — because
nothing we changed was in the air. The control pair told the truth:

- Stock kernel-only boot.img RAM-boots to full Android → the ABL
  substitutes flashed init_boot for a missing ramdisk; `fastboot boot`
  itself is fine.
- Stock kernel + OUR ramdisk in the image ALSO boots full Android,
  Android USB up 6 s after handoff → **the ABL never loaded our
  ramdisk at all**. On this ABL, `fastboot boot` always boots the
  flashed init_boot + vendor ramdisk.

So attempts 1–7 ran our kernel with Android's ramdisk: handoff fine,
rdinit=/rescue/mainline-init absent — and the kernel's fallback list
(/sbin/init, /etc/init, /bin/init, /bin/sh) does NOT include /init, so
Android's init never ran either: "No working init found" panic. Under
panic=0 (attempts 1–3) that HANGS until a forced reset — exactly what
we observed; under the diag panic=10 it resets ~10 s after the early
panic — the 7-s-black / 3-s-logo signature. Not a watchdog, not the clock sweep,
not TrustZone. The beacon never fired because our initramfs never flew;
qemu (which does load it) keeps proving the archive itself sound.

Consequences kept: the single-LZ4 repack stands (the FLASHED chain is
vendor LZ4 + our archive, where the boundary rule is real), QCOM_WDT=y
stands (a module-less initramfs must feed the dog itself once we are
actually in the air). Next flight: flash init_boot_b with our wrapped
initramfs (first persistent write, stock image retained for restore),
then `fastboot boot` a kernel-only image of our kernel — the full
Ubuntu chain with still nothing permanent on boot_b.

## 2026-10-30 (later still) — RAM-boot ramdisk delivery: every accepted path ignores the downloaded ramdisk

Confirming the control-pair finding against every delivery variant this
ABL offers:

- pre-built header-v4 image with ramdisk: boots, ramdisk ignored
  (the stock-kernel hybrid booted Android with our cpio aboard);
- `fastboot boot <kernel> <ramdisk>` (client-constructed, default
  header): accepted for download, refused at boot, silent fall-back to
  the fastboot screen;
- the same with --header-version 3: returned
  "Failed to load/authenticate boot image: Load Error" — but the command
  was issued while the ABL sat on its failure screen (winking mascot,
  CN text) left by the previous attempt, so that run was void. Retested
  from clean fastboot: v3 is ACCEPTED, the kernel starts, and the same
  7-s-black / 3-s-logo RESET follows (no-init panic + panic=10), after
  which the flashed stock chain boots Android normally — the
  v3-embedded ramdisk is ignored exactly like v4's. The failure screen still serves the
  fastboot protocol and `fastboot reboot` returns to Android.

Corroboration from the wild: cfig/Android_boot_image_editor
discussion #144 reports a Pixel ignoring the merged-in ramdisk on
`fastboot boot` the same way — AOSP leaves RAM-boot ramdisk semantics
to the vendor, and init_boot-era bootloaders took the license.

Conclusion: on this ABL the downloaded ramdisk is never used; only the
flashed init_boot reaches the kernel. Testing our chain therefore
requires the first persistent write — init_boot_b carrying our wrapped
initramfs (image staged, stock image retained for one-command restore)
with the kernel still RAM-booted. Held pending the external research
agents' reports, at the owner's call.

## 2026-10-30 — Device research lands: watchdog confirmed armed, slot-retry rules, sibling ports

The device-research sweep (primary sources, repos cloned) settles the
open questions:

- **ABL hands off with the APSS watchdog armed — by the maintainers' own
  word.** Perpetua's rescue PID1 loads qcom-wdt.ko as its FIRST act
  ("Let the standard watchdog core service a watchdog left running by
  ABL", phonewave usb_rescue_init.c); the Fedora port pets the same dog
  (Gunyah-emulated APSS WDT, 30 s once managed); upstream U-Boot stops
  it in probe on Snapdragon. Our CONFIG_QCOM_WDT=y (fragment, since v3)
  probes even earlier than their module load. Our flights never reached
  the bite because the no-init panic killed them first; with the
  flashed init_boot the dog is handled.
- **Slot mechanics (operational rules):** flashing boot* resets the
  slot's flags; every NORMAL boot of a not-yet-successful slot burns a
  retry; at zero ABL marks the slot unbootable and switches slots.
  fastboot/recovery/charger boots burn nothing. So while a diag
  init_boot is flashed: no normal power-on boots; fastboot-driven boots
  only; after restoring stock, boot Android fully once to re-mark the
  slot successful. For the real install, the rootfs must mark its own
  slot good (qbootctl -m) — added to the phase plan.
- **Diagnostics:** pstore/ramoops does NOT survive this device's resets
  (PS_HOLD re-initializes DDR); instead Android's /proc/bootloader_log
  records the reset reason — read it after any fuse event.
  qcom_scm.download_mode=full can hold crashes in dump mode.
- **ABL facts from the sibling ports:** fastboot boot skips verifying
  the downloaded image but loads dtbo/vendor_boot/init_boot from flash
  (their measurement matches our delivery matrix); `adb reboot
  bootloader`-style reboots requested from mainline Linux are ignored
  (use Vol-Down+Power); flashed boot_b MUST carry an AVB hash footer
  even unlocked (INVALID_METADATA strands the slot) — android-gki adds
  it; max-download-size 768 MiB; cable-in power-on = charger mode.
- **Ecosystem:** three sibling Linux ports exist for iceland — Arch
  (Perpetua, flash-only, ext4-on-userdata), Fedora (mzakamin-hub,
  U-Boot EFI chain, 555-patch display/GPU queue incl. the splash
  handover recipe), and an Ubuntu EDK2-BootApp port (SuperTurtleDev,
  custom GPT approach). Ours stays Perpetua-aligned (flash boot_b +
  init_boot_b only); the iceland-linux patch queue is the mining ground
  for display/GPU once we boot. tb323fu's bring-up cmdline (incl.
  initcall_blacklist=...genpd_power_off_unused — pd_ignore_unused alone
  does not stop of_genpd_sync_state) is the survival kit if later
  bring-up stalls; the idle cluster-off reset workaround exists if
  idle resets appear.

## 2026-10-30 — Fedora-port review: corrections and adoptions

The deep review of mzakamin-hub's Fedora port (the best-documented
sibling) lands these on our plan:

- **init_boot flashes do not touch slot flags** (only names starting
  with "boot" do; ABL source + measured) — Phase A is flag-neutral.
  The qbootctl -m requirement binds to Phase B's boot_b flash.
- **The handoff-memory hazard is already closed for us**: their sharpest
  warning (never boot a DT without ABL's real /memory; a zero-size
  memory node sent a OnePlus 15 to EDL) is exactly what Perpetua's
  fdt-handoff.c does right — we read the code: usable RAM comes from the
  STOCK tree's /memory minus its no-map holes, and kernel+initrd bounds
  are validated inside it (hard stop otherwise).
- **GPU firmware pair hazard for the desktop phase**: stock OTA's GMU
  5.3.39/SQE 0x103 resets the tablet early in boot when GPU preemption
  is enabled; mainline defaults preemption off — never enable it on the
  stock pair; the working "vendor533" pair is documented in their
  iceland-firmware MANIFEST.
- **fwupd ships with Ubuntu and lists UFS storage firmware as updatable
  by default** — the one software path to a dead tablet that bypasses
  partitions; the rootfs must disable/guard those fwupd plugins before
  first boot (Phase B item).
- Our initramfs already satisfies their hard rule (no remoteproc/
  firmware-consumer modules in the initramfs — ours carries none), and
  our bring-up-only use of clk/pd_ignore_unused matches their F24
  policy (never on the installed system).
- Adoption queue for after first light: splash-handover patch set
  (simple-framebuffer node with MMCX/MX/MXC TURBO votes + both MDSS
  GDSCs incl. INT2, video-mode splash detect, multi-PD mdss attach,
  KTZ8869 write-only-diffs), audio UCM2+topology (distribution-
  neutral), sensors (hexagonrpc/libssc/iio-sensor-proxy) recipe, config
  gotchas (DMABUF_DEBUG=n, GPIO_SHARED_PROXY=y,
  FW_DEVLINK_SYNC_STATE_TIMEOUT=y, CMA heap off), cpuidle 0277/0278
  ready-switches if idle resets appear, binder note (7.4 drops the C
  driver; binderfs path for Waydroid on any future rebase).

## 2026-10-30 (afternoon) — Phase A flight 1: the loop, the cmdline, the feeder

First flashed flight (diag init_boot_b + RAM-booted diag kernel): our
kernel raised the gadget at T+2 s and died before enumeration finished
(host journal), then every NORMAL boot looped at the logo ~4 s apart —
stock kernel + our ramdisk, and the watchdog petter Android normally
loads from vendor modules in its first second never loads from ours.
Slot flags survived untouched (b: successful, 6 retries; and we learned
slot a is marked unbootable on this unit — ABL would park in fastboot,
not switch). Stock init_boot restored; Android normal.

The bugreport captured what SELinux hides: the full runtime cmdline.
oplusboot.prjname=25978 IS a live cmdline word — the strict handoff
bootargs leg verifies at runtime on this GLO unit. Also: init=/init,
console=ttynull, panel mdss_dsi_panel_XN251_P_D_A0024_vid (NT36536),
oplus_region=167, verifiedbootstate=orange. LAST KMSG in the bugreport
is empty — pstore really does not survive these resets.

Open question: why our built-in qcom-wdt + HANDLE_BOOT_ENABLED did not
keep the dog fed (suspect: the already-running detection through the
hypervisor-emulated register). Countermeasure built: the diag overlay
now replaces rescue/mainline-init with a wrapper that disarms/feeds
/dev/watchdog* within ~2 s of kernel start, stamps kmsg markers, then
execs /init. New diag initrd + stock-templated init_boot rebuilt and
cross-verified.

## 2026-10-30 (evening) — The real killer: a usr-merge symlink losing to the vendor ramdisk

The panel console (v8, apps-SMMU left alone) finally showed the death in
writing: "Failed to execute /rescue/mainline-init (error -2)" → "No
working init found" at 0.65 s — with the whole UFS enumerated and
g_serial bound above it. Reproduced on the desk in qemu with the real
vendor blob prepended; our archive alone boots fine. An automated qemu
bisect over the vendor archive's 509 entries pinned the trigger to
entry 4, lib/modules — and with init/initramfs.c in hand the mechanism
is exact: the vendor ramdisk extracts first and owns a non-empty real
lib/; our usr-merge `lib -> usr/lib` symlink then silently loses
(rmdir of a non-empty directory, errors deliberately ignored), and
every dynamic executable afterwards fails ENOENT on
/lib/ld-linux-aarch64.so.1. PID 1 never existed; under panic=0 that
hang-then-forced-reset, under panic=10 the quick reset — every flight
of the flashed era, and the stock-kernel 4-second loop, were this one
bug. The SMMU only ever killed the screen that would have shown it.

Fix in scripts/repack-initramfs.py, shared by make-initramfs.sh and the
diag builder: the lib entry becomes a real directory carrying loader
symlinks (ld-linux-aarch64.so.1, klibc-*.so) that resolve through
usr/lib — it merges over the vendor's lib/ instead of fighting it.
Verified: the full vendor00+archive chain boots in qemu to the wrapper
(6.6 s), /init, and the 30 s beacon.

## 2026-10-30 (night) — PHASE A COMPLETE: interactive Ubuntu initramfs on hardware

Flight 18: stable `(initramfs)` shell over the USB ACM console, no
resets, waiting indefinitely. Evidence captured live
(out/flight-18.log on the build host):

- `/proc/device-tree/model` = "OnePlus Pad 4" — the built-in mainline
  DTS is what booted;
- `/proc/device-tree/chosen/linux,fdt-handoff` present — the handoff
  formally engaged, ABL memory map carried;
- all six UFS LUNs enumerated (sda..sdf incl. the 103-partition sde),
  zram0 present; `userdata` located at sda15 from inside the system;
- g_serial console enumerated as "Linux 7.3.0+ with dwc3-gadget";
- minutes idle without reset: the ABL-armed watchdog is genuinely
  handled by the built-in driver.

The road here, for the record: ABL ignores RAM-boot ramdisks (flash
init_boot_b instead); the archive must be one LZ4-legacy frame; lib/
must be a real directory with loader links or the vendor ramdisk
poisons every dynamic exec; the apps SMMU probe kills the splash
scanout (diag leaves it disabled; the kaanapali-mdss client patch is
the real fix later); panic=N doubles as initramfs-tools policy (keep it
off diag cmdlines; break=mount for a deliberate shell); the beacon
pattern must never reboot once a console exists.

Next: Phase B — rootfs image, release boot+init_boot pair via
android-gki, userdata (sda15) flash, first boot, factory-data capture
first, then the desktop profile.

## 2026-10-30 (late) — The rehearsal boots to login; three archive bugs dead

The qemu full-system rig (diag kernel + release initramfs + the flashed
userdata image, snapshot mode) earned its keep three times over before
the tablet flew B.4:

1. wait-for-root vanishes from the archive silently (mkinitramfs's own
   unconditional copy_exec loses it in the chroot) — now placed by our
   last-word zzz hook and gated by make-initramfs.
2. 26.04's wait-for-root binary links libudev and resolves through
   udevd — structurally incompatible with the udev-less archive.
   Replaced with a blkid shim honoring the same contract (wait for
   spec, print TYPE).
3. Our own conf.d shipped ROOTFLAGS=rw,noatime — the init script
   splices ROOTFLAGS verbatim expecting the "-o" form, so the root
   mount ran as `mount -r -t ext4 rw,noatime /dev/vda /root` and died
   on usage. Latent since day one; found via the in-guest debug trace.
   Options for / live in fstab.

Final rehearsal: resolve, mount, switch_root, systemd, zero failed
units, "ubuntu-iceland login:". Bundle init_boot rebuilt (ad589da5…).

## 2026-10-31 — The post-boot reset: evidence table and suspect ladder

Constant: every boot that reaches the full system dies 17-33 s after
kernel start; every boot held in the initramfs lives indefinitely; the
bootloader-era hangs (attempts 1-3) sat 90+ s without reset, so no
bootloader-armed fuse is in play. The killer is a booted-system actor.

Cleared by single-variable flights: the watchdog (v16/v17 carry a
probe-time stop patch; deaths unchanged), the NT36536 TDDI touch probe
(v17 disables its SPI; died on schedule — despite a seductive
mechanism: the module-only-in-booted-system timing, and a probe that
resets the live panel IC before deferring), every watchdog feeder
variant (all shortened life or changed nothing), and the first
service-mask flight (confounded by a feeder, rerun pending).

Remaining classes: (1) udev's module parade — v18 masks udev entirely;
if it lives, the bisect is interactive modprobe over the serial login,
no rebuilds; (2) base services; (3) storage writes — the booted system
is the only configuration that writes UFS (journal flush, online
resize), the initramfs flights never wrote a byte; testable with a
read-only boot if classes 1-2 clear.

## 2026-10-31 — v18/v20 verdicts; v21 scrapped on the pad; v22 is the rig

v18 (udevd + trigger masked) reached multi-user and graphical target,
only pd-mapper failed, and lived until we stopped watching. Killer
narrowed to what udev's coldplug does: load every module the DT
aliases ask for. Two misreadings along the way — the flight was twice
declared dead while its screen log was still growing. Rule: read the
whole log; a stall ("waiting for two dev units") is not a death.

v20 (only the trigger masked) stalled on device units: pre-existing
devices are announced ONLY by the coldplug trigger, so masking it
starves every dev-*.device — ttyGS0's getty included. Masking udev is
therefore not a shippable mitigation, just a diagnostic lever.

The parade, computed instead of guessed: 211 DT compatibles from the
live DTB crossed with modules.alias "of:" entries → 28 loadable
modules; +ath12k +btqca (non-of paths) → 30 blacklisted.

v21 was built with module_blacklist= and scrapped before flying:
that list is enforced in the kernel's load_module() — a listed module
is -EPERM for EVERY caller, our bisect modprobes included. v22 swaps
in modprobe.blacklist=, the kmod-level list: udev coldplug applies it
(KMOD_PROBE_APPLY_BLACKLIST), explicit modprobe by name bypasses it.
Same safety, one-flight interactive bisect.

Bisect ladder (least → most suspect; probe, settle ~20 s, next):
qcom_rng, leds_qcom_flash, leds_qcom_lpg, pci_pwrctrl_pwrseq,
pwrseq_qcom_wcn, nt36536_ts, i2c_qcom_cci, phy_qcom_mipi_csi2,
spi_geni_qcom, pinctrl_sm8650_lpass_lpi, qcom_camss, hci_uart, btqca,
fastrpc, snd_soc_tfa9865, snd_soc_wcd939x, soundwire_qcom,
snd_soc_lpass_tx_macro, snd_soc_lpass_rx_macro, snd_soc_lpass_va_macro,
snd_soc_lpass_wsa_macro, q6prm_clocks, q6prm, q6apm_dai,
q6apm_lpass_dais, snd_q6apm, snd_soc_sc8280xp, ipa, ath12k, and LAST
qcom_q6v5_pas — the TZ PAS remoteproc boot, the one class the Fedora
port keeps out of early boot, and the mechanism that best explains a
silent secure-side reset. The module whose probe resets the tablet is
the killer; the durable fix is a rootfs modprobe.d blacklist until its
bring-up phase.

Also landed: device 0.2.10 drops serial-getty@ttyGS0's BindsTo on the
udev device unit and waits for the node itself — v18 was a live system
nobody could type into; never again.

## 2026-10-31 — Flight v22: alive, loginless; the T+60 link bounce

v22 booted clean in ~8 s: full udev, coldplug done, zero failed units,
getty on ttyGS0, prompt on the host. It then LIVED — from boot to the
deliberate unplug five minutes later. Two independent proofs now stand
(v18, v22): the coldplug module parade kills the box; everything else
is innocent.

Nobody could type into the prompt. Audit of the whole serial path
against known good: u_serial.c (gs_open / gs_start_io / gs_start_rx /
gserial_connect / gserial_disconnect) is mainline-identical; config
carries U_SERIAL_CONSOLE + G_SERIAL + F_ACM correctly; the DT pins
dr_mode="peripheral" and deletes usb-role-switch (so no UCSI role
flip is possible); the prompt itself proves gs_start_io succeeded —
RX was armed on the first attach. No code defect found.

The host journal held the real event: the gadget link BOUNCED once at
T+~60 s (13:54:04 disconnect, 13:54:06 re-enumerate; no reboot — the
same boot continued). The first screen died with its port; a second
listener attached to the new port and never received a byte. On
disconnect u_serial calls tty_hangup(), so agetty was restarted by
systemd — its reprinted prompt SHOULD have reached attach #2. Its
absence is the one genuine device-side anomaly. Whether typing was
also dead before the bounce is unknown (the two screens are
indistinguishable to the operator). Host-side injection probes never
reached the wire (sandbox EACCES; screen holds the port), so they
exonerate nothing.

Attach #2 then stayed up 4.5 min: the bounce is ONE-SHOT, not
periodic. Candidates, ranked: deferred-probe-timeout cleanup at T+60;
gadget-side suspend mishandling; host autosuspend escalation;
pmic_glink aux probing (role flip excluded by DT). The tablet kept a
persistent journal (journal-flush ran) — the previous-boot kernel log
on sda15 names the culprit next login.

Next flight re-flies the same v22 image with a reattaching listener,
types within 30 s of the prompt (pre-bounce RX test), and tests again
after the bounce; if even pre-bounce typing is dead, a raw tee/cat
split test isolates host vs device without screen in the path.

## 2026-10-31 — The bisect convicts pwrseq_qcom_wcn (twice)

Factory capture first: 167 images + SHA256SUMS in /var/fcap on the
tablet (6.3 GB) — GPTs of all six LUNs, full lun-sd[b-f] images, every
partition <= 2 GiB including persist, devinfo, nonmodemst1/2, both
slots' whole boot chain. super (14.6 G) skipped: stock-ROM restorable.
Pull plan: scp over usb0 on the release-kernel flight.

The ladder then walked, hands off: qcom_rng, leds_qcom_flash,
leds_qcom_lpg, pci_pwrctrl_pwrseq all SURVIVED; pwrseq_qcom_wcn's
insmod printed at 14:58:29 and the log ends mid-settle. Identical
death one run earlier (confounded then by a Ctrl-C; not this time).
pwrseq_qcom_wcn powers the WCN radio rails and unblocks the deferred
qcom-pcie bridge, so the reset fires at rail-enable / PCIe link
bring-up. Mechanism TBD; identity confirmed.

25 rungs remain untested (qcom_q6v5_pas still the top remaining
suspect). Next boot: write the 30-module modprobe.d blacklist onto
the rootfs (makes the blacklist-less release kernel safe for the
capture pull), then run the remainder ladder without pwrseq_qcom_wcn.

## 2026-10-31 — Deaf-RX boot lottery, characterized

The serial-input failure is decided once per boot: a bad boot is deaf
(host->device) on its first attach, on the T+60 re-attach, after cable
replug and after direct writes to the port, while device->host streams
perfectly; a good boot hears from the first byte and stays good for
hours. Replug re-runs usb_ep_enable + gs_start_io (fresh requests both
sides), so connect-cycle state is exonerated — the poison lives below
that, per boot. Suspects: HS-PHY init vs dwc3 ordering races under the
diag cmdline (fw_devlink=off, initcall_blacklist, clk/pd_ignore), PHY
tuning/efuse application. Mitigation tonight: press Enter at the
prompt; deaf boot -> power-press (logind clean shutdown works
loginless) and re-fly. May not reproduce on the release kernel's
untouched cmdline; dedicated hunt after the parade is mapped.

## 2026-10-31 — Parade fully mapped: one killer; 0.2.11 ships the policy

The remainder ladder (24 rungs, pwrseq_qcom_wcn excluded) walked end
to end and SURVIVED — qcom_q6v5_pas, the whole audio stack, ipa and
ath12k included. The coldplug parade holds exactly one killer:
pwrseq_qcom_wcn.

Root-cause picture: the nubia kaanapali board wires its WCN PMU
identically (TLMM 16 wlan-enable, PMH0104 gpio5 bt-enable, same
supplies) and works; our board dies at driver BIND, where the
pinctrl-0 default states write both pins' config. Classic signature
of an XPU-protected pin write under OPLUS firmware. Confirmation plan
(WLAN phase): split the pmu node — BT half deleted, then WLAN half —
one flight names the guilty block, and the DT then reserves the pin
instead of blacklisting the driver.

Sequencing, one variable per flight: the gate flight keeps the full
30-line on-device parade file (its job is the capture pull + qbootctl,
minimal risk). Installing 0.2.11 over ssh during that session swaps in
the packaged 2-line policy (/usr/lib/modprobe.d/iceland.conf:
pwrseq_qcom_wcn + nt36536_ts, the latter because the release kernel
re-enables the touch SPI and the TDDI probe resets the live panel).
The NEXT release boot then validates full parallel coldplug of the
remaining 27 under the real config — apps_smmu live, no diag cmdline.

Also characterized today: the deaf-RX boot lottery (separate entry)
and the T+60 one-shot USB bounce (flight A only; never recurred).
Both filed for the hardening pass, neither blocks Phase B.

## 2026-10-31 — Gate flight: capture pulled, fixes installed, qbootctl proven

Release-kernel RAM boot (the exact flash-candidate configuration: same
kernel payload, same flashed init_boot_b initramfs). ACM+ECM composite
enumerated clean; host NetworkManager got a persistent iceland-usb
profile (192.168.7.1/24) after its DHCP attempt was found starving the
link. Pull: 169 files, 6.3 GB, zero bad checksums; tarballed as
oneplus-pad4-iceland-<serial>-factory-2026-10-31.tar.zst (723 MB,
sha256 25749ef9…) — <serial> is the owner's tablet's, from androidboot.serialno.

Surprises worth remembering: the flashed rootfs was still running
device package 0.2.1 (not 0.2.9 as assumed — the image predated the
late packages); 0.2.11 + qbootctl 0.2.2 now installed over ssh, old
parade file auto-removed, 2-line policy and getty drop-in verified on
disk. Slot dump: _b active/successful/bootable, _a flagged UNBOOTABLE
(OPLUS post-OTA state) — so no automatic Android fallback: a failing
boot_b ends at button-combo fastboot + stock reflash, not a slot
switch. qbootctl -m exercised live: exit 0, idempotent, table intact;
its service (multi-user) is the post-flash retry protection, needed
because flashing boot_b resets slot flags.

Gate-boot baseline archived to factory/gate-boot/ (journal, lsmod=20
under the parade file, cmdline "rdinit=… loglevel=7 … bootconfig" with
no blacklist, failed=pd-mapper only). dmesg errors all known classes:
UFS attr idn 13 noise, DSI PLL no-lock + missing gen80200_sqe.fw (the
display debt, probing without SMMU faults), battmgr uevent EAGAIN.
ModemManager AT-probes the gadget's login prompt from the host —
cosmetic; ignore-rule filed for the hardening pass.

Remaining unknown before B.5, by design: parallel coldplug of the 27
freed modules under the release kernel — the next validation flight.

## 2026-10-31 — Tracked: early serial output loss on some boots

Operator-observed: some boots show less early console output than
others on the host listener. Known contributors to fold into the
hardening pass alongside the deaf-RX lottery: the u_serial console
buffer is bounded (early lines overrun and drop until the host
enumerates and drains), the listener attaches only once /dev/ttyACM0
exists (bytes sent before attach are gone), and enumeration timing
varies boot to boot. Candidate fixes: larger gs_console buffer or
log_buf replay via the beacon on connect; listener pre-arm via udev
rule instead of poll loop.

## 2026-10-31 — Deaf-RX "lottery" solved: concurrent host readers

Operator-found: multiple listener loops/screen sessions (each restart
left the prior one alive under its orphaned sudo shell) were attached
to /dev/ttyACM0 simultaneously. Competing readers split the
device-to-host byte stream: typed input reached the tablet and agetty
echoed, but the echo was consumed by a hidden session, so the visible
one looked deaf and its -L log stayed frozen. Fits every observation
(usbmon showed host-to-device bulk completing; injected CRs never
appeared in the watched log; "per-boot" pattern tracked which stale
sessions existed at attach time). The USB PHY is exonerated; the
earlier deaf-RX entries stand corrected. Discipline: exactly one
listener; audit with lsof /dev/ttyACM0 before each flight. Still
open and unrelated: the validation boot's missing enumeration, and
flight A's one-shot T+60 re-enumeration.

## 2026-10-31 — Validation-boot verdict: one chmod; 0.2.12

The unreachable validation boot was healthy end to end: multi-user at
T+1 s, all 27 freed modules coldplugged in parallel cleanly, DSP stack
active (32 remoteproc/adsp lines, PDR avs/audio lookup -6 expected).
The only failure: ubuntu-iceland-usb-gadget.service died at EXEC —
the 0.2.11 deb shipped /usr/libexec/ubuntu-iceland-usb-gadget mode
644 (status 203/EXEC, "Permission denied"). Latent packaging-tree
regression, never caught because no package since 0.2.1 had been
installed on-device until today. Tree audit found a second 644
executable: hooks/zzz-iceland-ensure — the wait-for-root ensure hook,
which mkinitramfs would have SILENTLY SKIPPED on the next on-device
regen. Both fixed; 0.2.12 built with all six executables verified
rwxr-xr-x inside the archive; on-device chmod issued over serial for
the already-installed copies. Net: the parallel-coldplug gate PASSED;
access fixed; next release boot is the B.5 go/no-go.

## 2026-10-31 — B.5: boot_b flashed

Final release re-flight: zero failed units (pd-mapper green now that
the ADSP boots), 63 modules in parallel coldplug, qbootctl auto-marked
_b at T+1 s, gadget/getty active — and the panel lit: msm_dpu bound
both DSI controllers, DP and GPU, "Initialized msm 1.13.0", fb0
msmdrmfb — kernel console on glass (gen80200_sqe.fw still missing, no
acceleration; DSI PHY probe order still lottery-ish; display phase
will finish the job). 0.2.13 installed (fixed ECM MACs; host iface
becomes enx026963656c68 permanently).

Then the write: fastboot flash boot_b with bundle/boot.img
(e362bcf4…, the image that flew clean twice), 45 ms. fastboot reboot
issued — first standalone boot pending verification (battery pause).
Restore at arm's reach: factory/fcap/part-boot_b.img. From here the
tablet boots Ubuntu on power-on; fastboot boot remains for diag
kernels, and slot flags are re-marked by qbootctl.service each boot.

## 2026-10-31 — Phase B complete: standalone Ubuntu verified

First flashed boot, on battery at 1%: power-on to Ubuntu with no PC.
Zero failed units; slot _b re-marked Active/Successful/Bootable by
qbootctl.service after the flash's flag reset — the protection loop
closed exactly as designed. Gadget (fixed MAC enx026963656c68), getty
and ssh all up; kernel console on the panel; battery telemetry live
via ADSP battmgr. Three access paths, one write, full restore kit
banked on Drive. Next: Phase C — display proper (GPU firmware, DSI
PHY probe order), WLAN (pwrseq split-node XPU hunt), touch driver,
audio, then GNOME/Wayland and Waydroid.

## 2026-10-31 — Charging chain verified operational

On the standalone boot, measured not assumed: battery Charging
(charge_type Fast), +164→176 mA into the cell at 3.48 V / 27.0 °C,
USB input ~1.1 A @ 4.66 V from a PC SDP port, UCSI/Type-C stack live
(port0 + partner; no PD contract — source is a PC port). Charge
control is ADSP-autonomous as on stock; kernel side is telemetry +
Type-C only, all present. Net-positive even with SoC + panel running;
PD wall charger negotiates properly for real charge rates; pre-boot
(off) charging is charger-firmware-handled below the OS. Known
cosmetic: boot-time power_supply synthetic uevent EAGAIN; battmgr
input current_now reads slightly above its advertised current_max.

## 2026-11-01 — C0 complete; first Wayland desktop on glass

C0 gate met: host NAT (wlo1 masquerade) + tablet default route/DNS →
apt self-sufficient; first apt pass exposed a clock trap (epoch-pinned
Sep 16 made resolute-security Release files "not valid yet" — always
sync clock before judging apt); chrony kicked (online/burst/makestep)
→ Stratum 3 NTS, true time; update clean (22 suites), upgrade applied,
toolkit installed (weston kmscube mesa-utils evtest i2c-tools
stress-ng); mDNS works (ubuntu-iceland.local); MM ignore rule in;
single-listener discipline held.

Then, same boot, no reboot: Weston 14 on KMS. Launch lore: needs
XDG_RUNTIME_DIR provided, --tty is gone in 14, embedded-seatd builtin
seat works headless, --continue-without-input required while touch is
blacklisted, --renderer=pixman for the no-GPU path. Output DSI-1
enabled (SDR, sRGB), desktop visible on the panel, and weston-flower
runs as a live client — full pipeline client→compositor→KMS→DSI
proven on CPU rendering. Bonus input inventory for C2: pmic_pwrkey
(event0), pmic_resin (event1), gpio-keys (event2) — hardware buttons
already deliver input events. Battery net-positive under desktop load
(+364 mA at 2%, 28.0 C). Next: C1 proper — DSI lottery census once
charged, then GPU firmware for real rendering.

## 2026-11-01 — The Adreno 840 lives: GPU firmware landed, GL desktop up

The hunt took one evening because everything was already in reach. The
driver's manifest (a6xx_catalog): gen80200_sqe.fw + gen80200_gmu.bin +
gen80200_aqe.fw, zap at qcom/kaanapali/iceland/gen80200_zap.mbn (DTS).
The loader is strict (adreno_load_fw returns on any missing file), so
all four were required. Sources, every byte verified:
- SQE e2d4e742… + GMU 06f4484f… — the "vendor pair" (GMU v5.3.33,
  SQE 0x094) from the Fedora port's firmware repo clone, hashes
  matching its MANIFEST.tsv, itself triple-corroborated
  (SuperTurtleDev = map220v = Lenovo TB323FU stock). Chosen over
  stock's pair (GMU 5.3.39/SQE 0x103), which per that README resets
  the tablet early in boot unless GPU preemption is off.
- AQE ed7916ca… — extracted from OUR stock vendor.img (EROFS,
  fsck.erofs --extract; full tree now at stock/vendor-extracted/),
  byte-identical to SuperTurtleDev's published copy.
- Zap d185bfc9… — already shipped by our overlay; tablet copy =
  overlay = stock vendor extraction, three-way match.

Result on reboot: all three request_fw loads "from new location",
"[drm] Loaded GMU firmware v5.3.33", renderD128 appears; kmscube: 400
frames, exit 0, "renderer: Adreno (TM) 840", GLES 3.2, no faults;
weston relaunched WITHOUT pixman: "Using GL renderer" on DSI-1 — an
accelerated Wayland desktop on glass. Firmware banked into
out/rootfs-overlay/lib/firmware/qcom/ so every future image ships it.
Watch item: gcc/gxclkctl/gpucc report sync_state pending on the GMU —
benign so far, revisit if clock gating misbehaves.

Papercuts for device 0.2.14: access script should not tear down and
recreate an existing gadget (the 1 s bounce makes host NetworkManager
drop the profile; it also replayed an old interface-name into the
profile once via shell history); ship Gateway=192.168.7.1 + DNS with
a high metric in 80-iceland-usb0.network so route/DNS survive reboots.

C1 remaining: DSI PHY lottery census + probe-order fix (battery >20%
first), backlight sweep. Then C2 (touch) is the road to GNOME.

## 2026-11-01 — 0.2.14 installed: networking survives reboots

Route (proto static, metric 1024) + DNS now ship in the .network file
and applied live via postinst networkctl reload; internet verified
with no manual steps. Beacon gadget now opt-in (iceland-dbg bootargs
marker) in the packaged initramfs script — the flashed init_boot keeps
the old beacon until its next refresh, covered meanwhile by host NM
autoconnect-retries 0. Battery note: hours on the PC port still reads
1-2% — PD wall charger overnight before the census.

## 2026-11-01 — Overnight research: the WLAN reset has a prime suspect

Deep-research pass (agent, ~30 min) wrote docs/wifi-plan.md (674
lines, committed). Headlines: our captured dtbo/vendor_boot decompile
proves downstream uses the SAME pins as our DT (TLMM16 / PMIC-J gpio5
/ TLMM18 sw_ctrl) — wrong-pins hypothesis dead; Android's own cnss2
drives these pins, so static XPU is nearly excluded. Prime suspect
(~55%): upstream dbd674ccf30f ("power off WLAN at probe", post-rc7)
changed wlan-enable gpiod_get from GPIOD_ASIS to GPIOD_OUT_LOW — and
deleted a FIXME comment warning against exactly that — so v7.3-final
yanks a bootloader-live WCN low at bind; the working Fedora port runs
rc7 (no write). Flight matrix F0-F4 in the plan (F0 = devmem reads,
method-checked on a safe pin first); fix #1 = local ASIS revert +
upstream regression report (the line has flip-flopped twice before).
Firmware staging block ready (WCN7860/hw2.0, 6 files, hashes
transcribed from the Fedora MANIFEST.tsv). New rail from the research:
never dump whole-TLMM pinctrl/gpio debugfs on this device. Caveat for
the matrix: flight patches live in kernel/patches/ which release
builds also apply — remove 90-flight.patch before any release build.

## 2026-11-01 — The WLAN power-on hunt: a day of falsifications

F0/F1 (diag, zero-change): all four bind-time writes ran under trace,
probe returned 0, boot lived — probe-time theory dead, dbd674 revert
(v23) obsolete before flying. The deferred PCIe bridge then probed,
found the WCN alive on bootloader-leftover power, ath12k_wifi7 auto
loaded (cmdline blacklist says "ath12k"; the driver is ath12k_wifi7 —
gap noted), MHI powered on, and the SoC reset — at that time with no
firmware staged.

Supply archaeology: our DT and 7860 driver support both descend from
map220v (vddio-flavored, self-consistent); the Fedora port pairs the
infiniti driver list (vddcx-flavored) with their 0167 DT remap. We
adopted 0167 alone (v24) — wrong: our driver ignores vddcx, so S1J
(the radio's core rail) was never enabled; chip half-alive, link
trains nothing ("Device not found"), system lives. v25 same (module
trap: make-diag builds Image+dtbs only — the 0004 driver fix compiled
into nothing; rootfs module replaced by hand afterwards, original
kept at /root/pwrseq-qcom-wcn.ko.zst.orig). v25B (true pair, full
power-off first): instant silent reset at the pwrctrl modprobe.

The discriminator, 4/4 across flights: every configuration that votes
S1J from Linux resets instantly and silently; every one that leaves
S1J alone survives (v24, v25 alive; original map, v25B dead). S2J on
the same PMIC votes fine — it is S1J itself, not the PMIC path.

Verification pass (user-ordered) killed my favorite mechanism: the
rpmh readback feature is IN v7.3-rc7 (merge-base proof) — the working
Fedora stack shares it, and their S1J floor is the same 400 mV. The
mode-order fix (9561d678) is in our pin and absent from theirs.
Mechanism: unproven. v26 (S1J floor raised to the OnePlus-15 family
value, 892 mV — patch 0005, correct regardless): reset anyway.
Falsified as the trigger.

Standing hypothesis: the diag cmdline environment itself
(pd_ignore_unused, clk_ignore_unused, suppressed regulator/genpd late
init, fw_devlink=off) — every S1J conviction ran under it; no sibling
ever powers this radio under such a configuration. Test in flight:
release kernel rebuilt with 0003+0004+0005, RAM-booted (nothing
flashed), chain completed over ssh in the normal environment. Dying
diag boots leave no journal of the death (first-second flush only)
and no serial bytes — the reset outruns all I/O; this is expected,
not missing evidence.

Patches now permanent: 0003 (0167 DT supplies), 0004 (vendor 7860
role list), 0005 (S1J 892 mV floor). The preserved flashed image:
bundle/boot-e362bcf4-flashed-b5.img.

## 2026-11-01 — WIFI WORKS: hypothesis 2 confirmed, chain complete

Flight R2: release kernel #31 (bundle dd3de7d0…, patches 0001-0005),
RAM-booted, normal environment. modprobe pwrseq_qcom_wcn over ssh:
SURVIVED. The parked pwrctrl completed the chain: PCIe trained, WCN7860
enumerated, staged firmware booted (WLAN.GNG.2.0-01536, fw 0x200b7fff),
MHI mission mode, wlan0→wlp1s0. Scan saw the neighborhood (AP at 99%),
explicit NM profile associated (nmcli inline-password over ssh needs
the con-add form — no tty to prompt), DHCP 192.168.1.250, wifi default
route (metric 600) beat usb0 (1024) by design, internet over air at
22 ms, and ssh INTO the tablet over wifi works.

Resolution: the diag cmdline WAS the killer context — the identical
power-on that hard-reset four diag flights runs clean under the normal
boot. The S1J-vote discriminator was real but environment-bound
(pd/clk_ignore_unused + suppressed late regulator/genpd init turn a
legal RPMh sequence lethal; exact interaction left as a documented
open question — we ship the normal environment). Patches 0003-0005
remain: correct supplies, correct roles, correct floor.

Surfaced in the same flight: BT half now powers up and requests its
firmware (gngbtfw20.mbn) — the known naming debt, queued; ath12k
country-code warnings (sibling queue has fixes); wifi powersave is
real on this firmware (pin tip commit) — inbound latency until tuned;
iw not installed.

CRITICAL SEQUENCING RULE until the new kernel is flashed: the rootfs
blacklist MUST keep pwrseq_qcom_wcn — the flashed boot_b still runs
the old #17 kernel whose DT would power the radio wrong at coldplug.
Order: flash the new bundle to boot_b (after soak) → only then ship
0.2.15 dropping the pwrseq blacklist for automatic wifi every boot.

## 2026-11-01 — C3 COMPLETE: radios flashed, automatic, wireless

boot_b flashed with the R2-gated bundle (dd3de7d0…, kernel #31,
patches 0001-0005; verified five ways pre-flash — operator lesson:
`fastboot boot` from shell history is not `fastboot flash boot_b`;
the "Writing" line is the tell). 0.2.15 installed: pwrseq freed from
the blacklist (nt36536_ts alone remains, with the pwrseq tombstone
comment), NM wifi.powersave=2 shipped as policy. Finale reboot,
hands off: kernel #31 from flash, all three radio modules coldplugged
automatically, wifi self-connected (sloth, 192.168.1.250), BT
controller registered, zero failed units. The tablet is now a
self-booting, self-connecting wireless Ubuntu device.

Next: C2 touch per docs/touch-plan.md (T0 firmware verify, T1
unpatched modprobe on the live desktop, then the 0007/0008 ordering
patches). Queued behind it: ath12k patch-queue adoption at the next
kernel refresh (regdomain + RX-burst + power-save set), per-unit BT
MAC from persist, formal iperf, the DSI census, backlight sweep.

C4 doorbell, observed post-C3: with the audio modules coldplugging,
qcom-apm requests qcom/kaanapali/OnePlus-Pad4-tplg.bin and the
snd-sc8280xp card cleanly fails to instantiate (-2). The topology is
in NO local source (not in the Fedora clone, not in stock — Android
does not use ALSA topology): C4 starts by building it from the
audioreach-topology project or a newer sibling drop. First ops over
wifi today: dmesg pulled via 192.168.1.250.

## 2026-11-01 — C2 session one: the probe is tamed, the INT line is the war

T0 green (firmware hash on device, blacklist, panel, tools). T1: the
v17 ghost is exorcised — unpatched modprobe on the live mainline panel
registered NVTCapacitiveTouchScreen + NVTCapacitivePen and the panel
survived; but zero touch events, zero IRQs. Analysis per the plan's
stop-and-analyze branch, in order of elimination:
- Probe-time download skipped (panel already prepared at registration)
  → the 0007/0008 fix pair built, module-swapped, verified: download
  now runs at panel-enabled time ("Update firmware success", fw_ver
  0x15, PID 0x5F9A) — the fix works as designed.
- INT line (gpio158): pull-down in TLMM, parked low. Live pull-up via
  devmem: still low — actively held, not floating.
- Trigger experiment (level-low test module): 2.4 kHz interrupt storm,
  IC never releases, and the decisive twist — the storm is a free
  polling mode, and evtest during 43k polls while tapping produced
  NOTHING. The IC's touch engine is not running, despite healthy
  firmware dialogue over SPI.
- Eliminated against the working Fedora stack: firmware (hash), DT
  node/pins (downstream dtbo), pin bias (tested), panel reset sequence
  (absorbed upstream), panel DSI init tables (byte-identical, 114
  sequences), driver patches (0174/0180 adopted as 0007/0008).
- Found and adopted: their 0103 — our 144 Hz front porch is 68 (their
  pre-fix arithmetic slip); stock is 64. Ported as 0009 (panel is
  builtin → kernel+bundle rebuild in flight). Long shot for the
  symptom, correct regardless; fbcon likely runs the 144 Hz mode.
Rails held throughout: no rmmod ever (UAF), reboots swap modules,
hash-verified installs, one variable per flight. Rootfs currently
carries the LEVEL-LOW TEST module — restore the edge build before the
next flight.

## 2026-11-01 — TOUCH WORKS: the bonded-DSI orientation was the wall

P1 (porch fix): eliminated — correct timing, fresh verified download,
engine still dead (0009 kept; stock-correct). P2 (audit's #2): revert
perpetua's sync-on-DSI0 cherry-pick (5892773b169d) + panel primary
context dsi[0]→dsi[1] = the Fedora/upstream orientation, one variable.
Display survived the flip; boot-time probe download still left the
engine dormant — but the first panel cycle's enabled-time download
LIT IT: IRQ line pulsing (hundreds then 661+), full multitouch:
four corners at the four coordinate extremes (X 0..33920,
Y 0..24000), a mid-line horizontal drag tracking at 60 Hz reports,
slots and touch-major sane. Promoted as permanent 0010.

The TDDI moral: both ICs must hear their broadcast commands in the
order the firmware expects — the display tolerated either
orientation, the touch engine only starts under upstream's. Credit:
the parity audit's composed-tree diff found it (their port-log had
deliberately dropped the cherry-pick); the porch red herring fell to
the same method.

Boot-time-dormant quirk noted for T5: a modprobe-time download on an
already-enabled panel leaves the engine dormant until one panel
cycle; coldplug's deferral path (0007) should take the clean
enabled-time route naturally — T5 verifies, else a one-shot fix.
Next: T4 soak, T5 coldplug 3/3, T6 flash + 0.2.16 retiring the final
blacklist line.

## 2026-11-01 (night) — T6 flashed. C2 closed; the tablet is self-contained

Session-restart interlude first: the desktop session died mid
ship-build (background task orphaned), and a forked session's rerun
truncated build-ship.log before being killed in turn. The 18:51:59 PST
bundle survived intact (boot.img 7fa88c2e…, payload dc42b125…,
metadata + evidence self-verified). Provenance was re-established two
independent ways: the tablet was found *running* that exact kernel
(#33, build-stamp 18:47:09 PST — a fastboot RAM boot from the fork's
testing), while boot_b still hashed to the radio-era image
(dd3de7d0…). That settled "RAM or flashed?" decisively: RAM. The
worktree was left with all ten patches applied (seven files modified);
the build-dir Image of 20:10 is the killed rerun's orphan — the bundle
is the artifact of record.

Auditing that RAM boot caught a false T5: the journal showed the touch
module hand-modprobed at t=22.9s, and the #T5# blacklist comment
postdated the boot — udev auto-load had never actually been exercised.
Aliases verified matching (spi:NVT-ts-spi ↔ modules.alias), so the
first flashed boot became the real coldplug test.

T6 flight: fastboot flash boot_b — a real "Writing 'boot_b' OKAY" this
time (the fastboot-boot-vs-flash tell earns its keep again) — then
reboot. Verified: partition sha == bundle sha (7fa88c2e…); kernel
#33/18:47; touch AUTO-loaded at t=2.06s with zero manual modprobes;
wifi self-joined (predictable naming renamed wlan0 → wlp1s0;
192.168.1.250); BT UP; backlight 2047; qbootctl re-marked slot B
bootable+successful. User taps: IRQ 0 → 689 edges. The
boot-time-dormant worry dissolved exactly as 0007 predicted: at t≈2s
the panel is not yet enabled, so probe defers the download to
panel-enable time and the engine comes up live — no extra panel cycle
needed.

0.2.16 installed (blacklist file now tombstones only). Its postinst
triggered an initramfs regen (→ ac042cf4…), staged host-side at
out/initrd.img-7.3.0+.post-0.2.16 pending a sudo cp into rootfs/boot:
the flashed boot.img carries the old initrd (inert — real-root udev
governs), but the NEXT bundle must embed the clean one. depmod warned
modules.builtin.modinfo missing from the hand-installed module tree —
cosmetic; copy it from the build dir at the next modules_install.

Finale reboot: everything automatic from cold storage — kernel, panel,
touch (t=2.08s, zero manual), wifi + IP, BT, serial getty, slot flags
intact. C2 ledger: coldplug 2/2 on the flashed kernel (the plan's
3/3 RAM rehearsal was superseded by the flash-first reality; taps
verified on boot 1; every future boot extends the census). C2 CLOSED.
Cold power-on now yields a ten-patch Ubuntu with display, GPU,
10-point touch, wifi, BT, battery telemetry and dual consoles — no PC
in the loop.

Known-benign, filed for polish: one-shot WARN
"dsi0_phy_pll_out_dsiclk already disabled" (clk refcount in the
splash→DPU handoff, t=0.39s, taints 512/W); arm-smmu context faults
SID 0x800 in the same handoff window; ath12k regulatory grumbles;
OnePlus-Pad4-tplg.bin request (that one is C4's whole job).

## 2026-11-01 (later night) — C4 opens: topology built (A0), card instantiates (A1), TDM chain ported (A2 build)

Three research agents landed plans for every outstanding subsystem
(docs/audio-plan.md, sensors-plan.md, media-misc-plan.md — each checked
file-by-file against the Fedora port). Headlines beyond audio: the
IMU/sensors live behind the ADSP sensor hub (BMI3x0+AK09919+STK36C01+
hall, factory cal in persist; fastrpc/libssc/iio-sensor-proxy-3.9
route, /sys/bus/iio stays empty by design); VPU is near-free (~8
patches, our vpu40_2v.mbn byte-identical to Fedora's); haptics and
GNSS are NOT FITTED (no motor, modemless SoC — both close as paper);
suspend is a de-risked C6 (Fedora ships s2idle at 0.35%/h; our DTS
carries their known instant-wake wake-gpios bug).

A0: OnePlus-Pad4-tplg.bin BUILT on the host — linux-msm/
audioreach-topology @993a17d + the Fedora Pad-4 overlay (vendored
verbatim in configs/audio/topology/), VOL_CTRL_MAX forced to 2056
(-12 dB bring-up cap) at build time by scripts/build-audio-topology.sh.
Bit-reproducible: f9bfb173…; 8192 reference d8f4b5f3… (≠ phonewave's
prebuilt 11b78ff1 — their provenance still open). Banked in overlay +
manifest row.

A1 (one variable: the file appears): staged to /lib/firmware/qcom/
kaanapali/, asound.state wiped, reboot. GATE PASSED — card 0
"OnePlus-Pad4" registers, zero tplg errors, kernel-side PCMs all
present (MM1/2 playback, MM3/4 capture, MM6 DP, compr4); the only
ASoC line is a benign bind deferral at 7.7s. aplay absent = alsa-utils
not on the minimal rootfs (now installed). No regressions (touch/
wifi/BT clean).

A2 port: Fedora's TDM speaker chain adopted as kernel/patches/
0011-0024 (14 patches; their 0041/0042/0045/0048/0044/0049/0046/0047/
0104/0290/0051 + DT 0038/0043/0050, authorship preserved). Their 0059
(tx-macro ADPT disable) turned out FULLY absorbed in perpetua already
(POST_PMU write included, lpass-tx-macro.c:1066) — the parity table's
"partial" was stale; skipped. One real conflict: 0041's GRAPH_OPEN
error hunk collided with perpetua's superset handling (cleanup +
ERR_PTR); kept ours, folded their dev_err into the existing error
path. tfa9865.c verified BYTE-IDENTICAL to Fedora's final after the
four amp patches (plan's transcription rule). Port method: git am
onto a scratch worktree over our 0001-0010 baseline, then format-patch
regenerated — all 24 apply clean under build-mainline-kernel.sh's own
git apply --index. Rebuild running (build-a2.log); bundle will embed
the post-0.2.16 initrd (ac042cf4) directly from out/ — the canonical
rootfs/boot copy still awaits the user's sudo cp.

Flight plan next (plan §4): A2 bundle = RAM boot + hand-installed
modules, SILENT gate (six "Found TFA9865", EINVAL above 2056 on the
stream volume, routes read 0). First sound only at A3: 1 s, -30 dBFS,
440 Hz, hand on chassis, MANSTATE operating on all six.

## 2026-11-01 (23:00) — A2 flew clean; A3: FIRST SOUND

A2 bundle (kernel #35, 22:05 PST, patches 0001-0024, post-0.2.16
initrd ac042cf4) RAM-booted after rsync'ing the full stripped module
tree (audio set sha-verified against modules.sha256; depmod clean —
also retired the modules.builtin.modinfo warning). G-A2 all green,
silent: card up on the TDM DT, SIX "Found TFA9865 MN1" (right bank
enumerates as i2c bus 4, not downstream's 22 — cosmetic), speaker
route off, control ceiling hard at max=2056 (an attempted 8192 pins
to 2056; amixer clamps client-side so the EINVAL leg of 0021 goes
unexercised — the ceiling itself is proven). No regressions.

A3 (guarded): 1.0 s, 440 Hz, -30 dBFS stereo tone via
plughw:OnePlusPad4,0 with the MM1→PRIMARY_TDM_RX_0 route armed only
for the burst. Mid-play regmap reads: ALL SIX amps reg12=0x0929 —
MANSTATE 9, operating. Zero new dmesg lines across the window, route
verified off after. Replayed once; USER CONFIRMS AUDIBLE. First sound
on the port, at the bring-up cap. Per-side formal check rides A4's
channel test (GNOME part deferred to C5).

## 2026-11-02 — A3 speakers CONFIRMED; A4 up; A5 mic capture blocked (precise signature)

A3: user confirmed audible tone from the speakers on the A2 bundle
(kernel #35/#36). Speaker chain proven end to end at the -12 dB cap,
all six amps MANSTATE 9. This is the hardware-risk gate and it is
PASSED.

A4: device package 0.2.17 ships the Fedora UCM2 profile (speaker pin
held at the 2056 bring-up cap, not their 8192) + the phonewave
WirePlumber soft-mixer rule + pipewire/wireplumber/alsa-ucm-conf
deps. UCM loads (our card longname is "OnePlus-Pad4", so it needs its
own conf.d/kaanapali/OnePlus-Pad4.conf symlink beside Fedora's
oneplus-OnePlusPad4.conf). WirePlumber builds the Speaker sink and
"Internal microphones" source; soft-mixer active; playback through
PipeWire works.

GPR pair 0025/0026 (infiniti 0109 callback-before-probe + 0131
1024-byte intents) built into kernel #36. The boot-time "CMD timeout
for [1001021]" persists once (cosmetic, does not block the tplg).

A5 BLOCKED — mic capture returns EIO, zero frames, no hardware risk.
Signature, fully isolated:
 - FE "MultiMedia3 Capture" (hw:0,2) opens then fails: debugfs state
   = "No active DSP links" — the DPCM core attaches NO back end.
 - The whole capture DAPM chain stays Off even mid-arecord:
   TX_AIF1 Capture, ADC1 REQ, MIC BIAS1, TX SWR_INPUT0, TX_SWR_CLK.
 - tx-macro decimator path-ctl (reg 0x400 on 6ae0000.codec-tx_macro)
   never asserts CLK_EN; the POST_PMU unmute dwork never runs because
   the decimator widget never powers.
 - The routing mixer "MultiMedia3 Mixer TX_CODEC_DMA_TX_3" is a
   2-channel BOOLEAN reading on,off and refusing on,on — but the
   playback mixer "PRIMARY_TDM_RX_0 Audio Mixer MultiMedia1" is also
   on,off and playback links fine, so the single enabled channel is
   not the blocker.
 - The BE widget "TX_CODEC_DMA_TX_3 Capture" EXISTS (dai_out, in 2
   out 0), statically wired from BOTH "TX_AIF1 Capture" (6ae0000
   tx-macro) and "WCD AIF1 Capture" (audio-codec) and out to
   device120.codec_dma_tx1 on the GPR service. All routes present;
   the link simply never activates.
 - Controls verified at stock: ADC1/2 Volume 14, TX_DEC0/1 84,
   muxes/switches on. Mic volumes and switches are not the cause.
So: a capture-only FE->BE DSP-link-formation failure in
q6routing/q6apm (or a topology capture-graph gap), distinct from the
working playback path. Handed to a focused debug pass against the
Fedora tree (which captures cleanly on this exact ADSP image).

## 2026-11-02 (cont.) — A5 round 2: latch DISPROVEN on-device; refined to a TX capture-path data-starvation bug

Tested the debug pass's #1 root cause (perpetua-only topology_uncertain
graph-open latch) empirically before patching. DISPROVEN for our
failure. With dynamic debug on soc-pcm + q6apm + q6apm-lpass-dais, an
`arecord -D hw:0,2` shows the FULL DPCM capture lifecycle SUCCEEDING:
"connected new DPCM Capture path MultiMedia3 Capture <- WCD Capture",
BE open, FE open, hw_params (48000/2), prepare, "trigger BE WCD
Capture cmd 1" then ~0.6s later "cmd 0"/hw_free/close. ZERO
occurrences of "Failed to open graph", "APM_CMD_GRAPH_OPEN failed",
EUCLEAN or EBUSY. The q6apm graph opens cleanly; the gate (confirmed
present at q6apm.c:52-55 etc., absent in v7.3) simply never fires
here. EIO surfaces at pcm_read = DATA STARVATION, not a setup error.

Refined diagnosis: the capture DSP graph starts but the LPASS TX
analog/SoundWire leg never powers. Mid-capture: tx-macro decimator
path-ctl reg 0x400 (6ae0000.codec-tx_macro) never asserts CLK_EN; DAPM
"TX_AIF1 Capture" = in 2 out 0 Off, "TX SWR_INPUT0" Off, "TX_SWR_CLK"
Off; the POST_PMU unmute dwork never runs. clk_summary shows no
tx-macro/swr2 TX mclk enabled during capture (PRI_TDM_IBIT 12.288MHz
is up = speakers).

Discriminator (SoundWire-wide vs TX-specific): WCD RX playback on swr1
(MultiMedia2 -> RX_CODEC_DMA_RX_0) links and clocks fine (lpass-rx-mclk
powers 6ad0000.soundwire). So the SoundWire framework + WCD + macros
work; the fault is TX-capture-specific (swr2 @7630000 / lpass-tx-macro).
Prime suspect: the perpetua-only ~180-line tx-macro rework
(capture_mute/stream_mute/dec_active + mute_lock; dec_active set true
only in the POST_PMU-queued unmute dwork). Handed back to the loaded
debug context to pin the exact source edit.

Fix-test loop confirmed: audio set is all =m but tx-macro is locked
under snd_soc_core (16 users) so no hot-swap; a tx-macro-only fix =
make modules + rsync + RAM-boot the existing #36 bundle (no Image
rebuild). DT/core fix = full bundle rebuild. Device held booted +
instrumented for a one-shot test when the fix lands.

## 2026-11-02 — A5 fix (0027) CONFIRMED at the analog layer; a second DSP-capture-DMA stall now isolated

Flew the tx-macro revert (patch 0027, module rebuilt sha 5425c7e0,
kernel #37 RAM boot). CONFIRMED it fixes the layer the debug pass
identified: via the UCM/PipeWire capture path the tx-macro chain now
fully powers (it never did before) — reg 0x400 = 0x24 (CLK_EN
asserted, was 0x14), DAPM "TX_AIF1 Capture"/"TX DEC0 MUX"/"ADC1" all
On with the WCD-direct leg correctly dark, and lpass-tx-mclk enabled
(9.6MHz) clocking swr2. The compose-capture-mutes abort was the
analog-path bug; 0027 resolves it.

Remaining (new, distinct layer): the capture PCM reaches state
RUNNING but hw_ptr is frozen at 0 (avail_max 0, delay 0) for the whole
capture — the DSP AudioReach capture graph runs but DMAs no data into
the ring; wav is header-only; no kernel errors. Selecting the real
tx-macro leg (the fix) exposed this: pre-fix, pw-record delivered
~215040 silent frames (ring advancing on the degenerate WCD-direct/
decimator-off path); post-fix the ring is frozen. So the analog
samples now reach the LPASS codec-DMA but the q6apm capture read path
(RD_SHARED_MEM / period completion) isn't filling userspace. Handed to
the loaded debug context (round 3) to pin the q6apm/q6apm-dai capture
data-delivery cause vs v7.3/Fedora. Device held on #37 for testing.

## 2026-11-02 — #37 FLASHED (speakers + analog mic fix permanent); mic capture narrowed to LPASS codec-DMA (everything else matches Fedora)

Flashed boot_b with the #37 bundle (891fcb6e, patches 0001-0027:
touch+wifi+BT+speakers+GPR pair+tx-macro revert). Verified: boot_b sha
== bundle, slot re-marked bootable+successful, flashed kernel carries
the fixed tx-macro (5425c7e0), touch/wifi/BT all coldplug, card
OnePlus-Pad4 registers. Speakers + the analog mic-path fix are now the
on-storage default (survive power-cycle). Decision (user): flash now,
keep pushing mics.

Mic capture — further narrowed. On the fixed+flashed kernel the FULL
2-channel analog chain powers and clocks during capture: BOTH
decimators (reg 0x400 DEC0 = 0x24 AND reg 0x480 DEC1 = 0x24, CLK_EN on
both), ADC1/ADC2/ADC1 REQ/ADC2 REQ/TX DEC0&1 MUX/TX SWR_INPUT0&1 all
On, lpass-tx-mclk clocking swr2. The one-decimator/channel-count
hypothesis is DISPROVEN. DT confirmed identical to Fedora (wcd_tx
tx-port-mapping <2 2 3 4>, &swr2 override, base-dtsi port framing).
Yet capture PCM = RUNNING with hw_ptr frozen at 0, zero read-done, no
errors. So C source + DT + firmware (adsp.mbn byte-identical) + the
live analog chain ALL match the working Fedora port; the remaining
difference must be the LPASS TX codec-DMA transfer, a kernel CONFIG,
or a runtime/userspace detail. Handed to the loaded debug context
(round 4) to deep-dive those against Fedora. Device flashed on #37,
held for testing.

## 2026-11-02 — SCOPE CHANGE: the bug is the LPASS codec-DMA (both directions), not mic-specific. Speakers (TDM) unaffected.

Round-4 decisive test: WCD HEADPHONE playback via RX_CODEC_DMA_RX_0
(hw:0,1) FAILS with the identical write EIO as mic capture. So the
LPASS codec-DMA transfer is broken in BOTH directions (playback +
capture). The "playback works" result was the TDM SPEAKER path only
(PRIMARY_TDM_RX_0 -> q6afe/PRM -> TFA amps), a DIFFERENT LPASS
interface that does NOT use codec-DMA. Consequences: built-in speakers
work (flashed, permanent); WCD headphone-out AND both mics (all
codec-DMA) do not.

Concrete lead: during an active codec-DMA stream, LPASS_CLK_ID_TX_CORE_
MCLK is enabled (4/4, held by codec@6ae0000 tx-macro) but
LPASS_CLK_ID_TX_CORE_NPL_MCLK is DISABLED (0/0, deviceless) — likewise
RX_CORE_NPL and VA_CORE_MCLK/2X are 0. LPASS_HW_MACRO + LPASS_HW_DCODEC
votes are held (6/6). Bit clock present, frame/word (NPL) clock absent
= codec-DMA periods never complete (hw_ptr frozen, EIO), matching the
observed stall in both directions.

Status of comparison vs Fedora: round 4 excluded CONFIG (our .config
has SND_SOC_LPASS_CDC_DMA=m, QDSP6 APM/PRM/LPASS set, etc.; Fedora
required.config forces only TFA9865=m), unadopted patches (none for
q6afe/codec-dma/capture), and q6prm clock-ID bugs (our 0012 is additive
TDM IDs only). Source (q6apm*, q6apm-lpass-dais, audioreach codec-dma,
soundwire/qcom, wcd939x, tx-macro post-0027), DT, and firmware
(adsp.mbn) all byte/functionally identical to v7.3/Fedora. So the
NPL-not-voted is a RUNTIME clock-tree behaviour, not a diffable source
regression — and we have NO working codec-DMA path on our own device to
diff against (only TDM works). Cracking it likely needs Fedora booted
on this unit for a live clk_summary/codec-dma register reference, or a
deep LPASS macro/q6prm clock-tree investigation. Precise known-issue;
speakers + everything else unaffected.

## 2026-11-02 — codec-DMA root cause = live SoundWire-bus transfer; static analysis exhausted (5 agent rounds). NPL was a red herring.

Round 5 (definitive negatives): there is NO missing codec-DMA init or
clock vote. sm8550/kaanapali tx-macro binds lpass_ver_11 (flags =
RESET_SWR only, NO HAS_NPL_CLOCK), so TX_CORE_NPL_MCLK / RX_CORE_NPL /
VA_CORE_MCLK being deviceless/0 is the CORRECT expected state (v9/sm8250
artifact, gone on v11). codec-DMA needs only TX/RX_CORE_MCLK (voted) +
LPASS_HW_MACRO/DCODEC (held 6/6) — all present. The SoundWire stream
IS prepared+enabled (sdw_prepare_stream + sdw_enable_stream,
sc8280xp.c:353-385 / sdw.c, byte-identical to v7.3). audioreach
codec-dma media-format/intf-cfg (audioreach.c:1018-1076) identical.
q6prm 0012 (additive TDM IDs) exonerated. flat-cache warning benign
(regmap touched while runtime-suspended). The Srinivas q6apm hw-pointer
fix is already in our tree. So kernel+clock+config+DT+firmware are all
exhaustively Fedora-identical and internally correct.

Localization: the two DEAD paths (RX codec-DMA via swr1, TX codec-DMA
via swr2) are exactly the two that ride SoundWire; the WORKING path
(TDM speakers) does not. Device evidence: WCD SDW slaves —
wcd_rx(sdw:2...:4)=Attached, wcd_tx(sdw:3...:3)=ALERT (persists during
capture); swr2 SWRM regs during capture show 0x010=0x40e 0x014=0x100001
but data-port regs 0x030/0x034=0x00 (no port transfer); bus clocks run
(lpass-tx-mclk->swr2 9.6MHz). No kernel errors (silent). BUT: RX
playback ALSO fails though wcd_rx is Attached — so it is NOT simply
"wcd_tx stuck in Alert"; the codec-DMA<->SoundWire port transfer fails
even with an attached slave. This is a live-bus / WCD-SDW-streaming or
DSP-codec-DMA-transfer condition.

Conclusion: static analysis is exhausted; every diffable input matches
the working Fedora port. The decisive next evidence requires a LIVE
reference we don't have on our own device (only TDM works). Paths
forward: (a) boot the Fedora iceland image on this unit once and diff
the running soundwire-device status + swr2 SWRM regs + GPR codec-DMA
graph trace during a working capture; (b) a GPR/DSP trace of the
codec-DMA graph on our side to see if the DSP faults the transfer; (c)
investigate the wcd_tx persistent-Alert (WCD-SDW interrupt/enumeration)
though it doesn't alone explain the RX failure. Tracked known-issue.
Built-in speakers + all other subsystems unaffected and working.

## 2026-11-02 — BREAKTHROUGH: codec-DMA regression identified w/ external corroboration; sdw.c revert (0028) built

Round-6 external research (the "SWR read FIFO underflow" lead) found
the answer OUTSIDE our tree. The denialwm/phonewave project's own
FEATURES.md documents this EXACT bug as a REGRESSION on THREE devices:
 - iceland (ours): "Microphones | broken | Capture starts but no data
   arrives; aston too. Suspect 7c8cc30d7fc4"
 - aston (OnePlus 13) + nx809j: same "capture stalls now", worked
   ~Oct-22 (devices-73) -> broken ~Oct-28 (devices-139).
Commit 7c8cc30d7fc4 ("ASoC: qcom: hostless modem voice through q6apm",
Doctor Logix, Oct 24) is denialwm-ONLY — Fedora/mzakamin never carried
it. THAT is why 5 rounds of "everything matches Fedora" found nothing:
the regression is in a denialwm-exclusive commit, not a Fedora-vs-us
diff. (Same commit added the topology_uncertain latch we cleared in
round 2 and the GRAPH_OPEN handling; its codec-DMA-breaking part is the
sdw.c stream-lifecycle hunks.)

Root-cause hunk: 7c8cc30's additions to sound/soc/qcom/sdw.c — an
-EBUSY guard in qcom_snd_sdw_startup (aborts if a codec DAI stream is
already active), an err-path set_stream(NULL) clear loop, and a
set_stream(NULL) clear loop in qcom_snd_sdw_shutdown. This is the ONLY
part of 7c8cc30 in the SoundWire/codec-DMA path but NOT the (working)
TDM path. It wedges the WCD SoundWire stream -> both codec-DMA
directions starve (mic swr2 + headphone swr1), matching our Test-1
both-directions-dead finding, the wcd_tx ALERT, and the read-FIFO
underflow.

Fix: patch 0028 reverts ONLY the sdw.c hunks (voice frontend files left
in place, gated off on iceland). Verified the result == upstream v7.3
sdw.c (qcom_snd_sdw_startup + shutdown, diff-clean). All 28 patches
apply clean; sdw.c builds into snd-soc-qcom-common.ko (module-level
test loop). Bundle building; flight #38 next: expect arecord to deliver
real frames AND WCD headphone playback to return. First fix with direct
external corroboration (the denialwm devs' own open bug + suspect)
rather than inference. NOTE: denialwm may land their own fix upstream —
watch denialwm/linux-perpetua.

## 2026-11-02 — codec-DMA: root cause CONFIRMED but fix is upstream's to make; sdw.c revert insufficient; 0028 dropped, tracked.

Flew 0028 (sdw.c-hunks revert of 7c8cc30) as #38 RAM boot. Result:
did NOT fix codec-DMA capture. Behaviour is intermittent/racy —
PipeWire capture still freezes (decimator powers, reg 0x400=0x24, but
hw_ptr stuck at 0); raw arecord flips between 144000 silent frames and
pcm_read EIO run-to-run. So the sdw.c stream-lifecycle hunks were not
the whole regression.

Checked the other 7c8cc30 hunks for a next revert target: the
q6apm-lpass-dais.c (+13), sc8280xp.c (+68 voice links) and
audioreach.c (+361) hunks are ALL voice-gated — q6apm_voice_backend_link()
and q6apm_voice_board() return NULL/false on iceland (we are not
oneplus,aston), so they are inert here and reverting them changes
nothing. The q6apm.c latch does not fire (round 2). apr.c (+22, GPR
callback order) is shared with the WORKING TDM path. So sdw.c was the
only non-gated codec-DMA-path hunk, and it was insufficient — the
regression is a subtler interaction not isolatable to one cleanly-
revertable hunk on our tree, and a full revert of 7c8cc30 conflicts
with our speaker patches 0011-0024 (which were written on top of its
code in q6apm.c/audioreach.c/sc8280xp.c/topology.c).

Upstream status: fetched denialwm/linux-perpetua — 90 commits past our
pin, 7c8cc30 STILL present (not reverted), NO SoundWire/codec-DMA fix
among them. The denialwm devs have this open (FEATURES.md: iceland+
aston+nx809j broken, suspect 7c8cc30) with no fix yet. So nobody has
fixed it anywhere; it is genuinely an open upstream regression.

DECISION: dropped patch 0028 (verified-correct restore of upstream
sdw.c, but insufficient and could conflict with the eventual
authoritative fix; recoverable from git b2b11bf). Patch series back to
0001-0027 = exactly what is flashed on #37. codec-DMA audio (WCD
headphone-out + both mics) tracked as a precise known-issue pinned to
upstream regression 7c8cc30; the clean fix will come from the denialwm
project's own patch (watch perpetua/v7.3) or a kernel rebase past it.
Built-in SPEAKERS (TDM, confirmed + flashed) and every other subsystem
are unaffected. Net audio result: speakers work; mic/headphone await
the upstream fix. This closes the active audio push; next is the port's
other subsystems (VPU cheap next, then sensors/GNOME).

## 2026-11-02 — ROOT CAUSE PROVEN BY MEASUREMENT: perpetua 7c8cc30's READ_DONE payload-size check rejects the DSP's 56-byte completions

The double-check overturned the "live SoundWire/DSP starvation" verdict
with direct evidence. First, the initramfs carries ZERO audio modules
and the perpetua-only "TX_AIF1 Capture Switch" control is ABSENT on the
running system, so our module-level tests were valid (0027 really did
load; 0028-sdw really did load and really did not fix it). Then ftrace
on the capture event path during a 3 s capture: q6apm_graph_start 8,
q6apm_read 26, graph_callback 29, event_handler 0, snd_pcm_period_
elapsed 0. A kprobe on graph_callback decoding the GPR header showed ALL
16 packets are opcode 0x05001005 = DATA_CMD_RSP_RD_SH_MEM_EP_DATA_
BUFFER_V2 (READ_DONE) with clean tokens 0-7 — the DSP captures audio,
fills every buffer and reports each one; the kernel discards every
report before the client callback. Dumping the q6apm_graph object on
READ_DONE: cb == event_handler (kallsyms match), tx_data.buf non-NULL,
num_periods 8, ar_graph non-NULL — every guard passes except one: the
DSP's payload_size is 56 bytes while sizeof(struct data_cmd_rsp_rd_sh_
mem_ep_data_buffer_done_v2) is 15 x u32 = 60 (five trailing md_*
metadata words the firmware does not send). perpetua 7c8cc30d7fc4 added
"if (... data->payload_size < (int)sizeof(*rd_done)) break;" (git log
-S confirms) -> 56 < 60 -> silent drop of every READ_DONE. Upstream v7.3
has the identical 60-byte struct but NO size check (only !ar_graph) and
reads just status/buf_addr_lsw/msw — hence Fedora (no 7c8cc30) captures.
The WRITE_DONE case got the same check against a 32-byte struct with
an md_* tail -> WCD headphone playback dead the same way. This exactly
matches denialwm's fleet-wide "capture starts but no data arrives"
regression (iceland/aston/nx809j, suspect 7c8cc30). Earlier chain
summary stands: 0027 (tx-macro) fixed the analog/DAPM layer; the
"SoundWire slave Alert / read-FIFO underflow / data-port regs 0" were
side-effects of the stalled stream, not the cause; the NPL clock was a
red herring; the sdw.c hunks were not it.

Fix = patch 0028 (NEW, replaces the dropped sdw.c attempt): validate
READ/WRITE_DONE by the bytes actually dereferenced —
offsetofend(rd_done, buf_addr_msw) and offsetofend(done, status) —
keeping the NULL/bounds intent. One-hunk-pair change to
sound/soc/qcom/qdsp6/q6apm.c (snd_q6apm.ko, module-level test loop).
All 28 patches apply clean. Flight #39 next: expect READ_DONE ->
event_handler -> period_elapsed, hw_ptr advancing, real mic samples,
and WCD headphone playback restored.

## 2026-11-02 — CORRECTION to the #38 entry (test-validity audit)

The adversarial re-check found the #38 "sdw.c revert" flight was not a
proven test: sound/soc/qcom/sdw.c builds into snd-soc-qcom-SDW.ko
(Makefile: snd-soc-qcom-sdw-y := sdw.o; sc8280xp imports
qcom_snd_sdw_startup/shutdown from it), NOT snd-soc-qcom-common.ko as
the #38 entry stated. The on-tablet sha I verified (qcom-common
73c82991) is byte-identical across every build since Oct 30 because
common.c never changed — it proved nothing. The full-tree
rsync --checksum very likely did carry the changed snd-soc-qcom-sdw.ko
(211cab73 vs the pre-revert cbb4ccd8), but that was never verified on
the device, so #38's negative result is unproven. The verifier also
showed those sdw.c hunks mechanically cannot cause a silent
RUNNING/hw_ptr=0 stall (the -EBUSY guard runs in link startup before
the stream is active; the clear loops only on failed open/close), so
even a valid #38 would have been negative — consistent with the later
kprobe root cause (q6apm READ_DONE payload-size check). Lesson for the
runbook: after a module-level fix, verify the sha of the .ko that the
patched FILE builds into (check the Makefile), on the device, after
the boot — and that it is actually loaded (lsmod). 0027's #37 test was
valid (lpass-tx-macro.c -> snd-soc-lpass-tx-macro.ko, sha 5425c7e0 !=
pre-fix 5a1bf38a, behaviour changed). Initramfs shadowing excluded
(initrd carries only gpio-sbu-mux + qrtr).

Addendum (same day): on-tablet sha of snd-soc-qcom-sdw.ko.zst reads
211cab73 = the REVERTED build, so the full-tree rsync did carry the
#38 fix and #38 WAS a valid negative test (only my hash check looked
at the wrong file). Consistent with the real cause. Corroboration for
0028: Reixo0's nx809j kernel commit fcabe5fd25c7 "ASoC: qcom: q6apm:
accept read-done replies without metadata" is the IDENTICAL one-line
fix (offsetofend(typeof(*rd_done), buf_addr_msw)); the AudioReach SPF
engine source (rd_sh_mem_ep_api.h) defines READ_DONE v2 as 14 x u32 =
56 bytes with no "offset" word, i.e. the kernel struct carries a
spurious field. Pre-fix on-tablet snd-q6apm.ko.zst = dcb101ed (the
#39 flight must show a different, loaded sha).

## 2026-11-02 — FLIGHT #39: MIC CAPTURE FIXED AT THE KERNEL (0028 PROVEN)

Kernel #39 (0001-0028, bundle a4060fbb) RAM-booted; fixed snd_q6apm.ko
(76954e7e, != pre-fix dcb101ed) verified on disk AND loaded. Raw
`arecord -D hw:0,2 -f S16_LE -r48000 -c2 -d4` with the UCM Mic device
enabled: READ_DONE packets 36, ALL payload_size 56; event_handler 36;
snd_pcm_period_elapsed 36 — every DSP completion now reaches the client
(was 0/0). pcm2c state RUNNING, hw_ptr 93599 and advancing (was frozen
at 0). arecord exit 0, no EIO. Mid-capture HW: DEC0/DEC1 reg 0x400/
0x480 = 0x24 (CLK_EN, unmuted), MIC BIAS1 On, ADC1 On, TX SWR_INPUT0
On, TX DEC0 MUX On, TX_AIF1 Capture On. Captured content: 374882 of
384000 samples nonzero, max|x| 2543 = REAL room audio through the
mics. A5 (mic capture) is RESOLVED at the kernel level by 0028.

Correction from the same flight: the first "mic" run on this boot
targeted node 50 by cached id; on THIS boot node 50 is still listed as
"Internal microphones" but pw-record against it produced 399
WRITE_DONEs (playback), pcm2c never opened, decimators 0x04, zeros —
i.e. PipeWire's UCM-derived source node does NOT open hw:0,2. So the
remaining mic item is PURELY USERSPACE (WirePlumber/UCM source
wiring), not kernel. Headphone (hw:0,1): WRITE_DONE arrives at
plsz=32 (passes even the old check — write-done size was never the
headphone cause); plays 4 periods then pcm_write EIO — a separate RX
issue, parked behind mic userspace wiring.

Node-id lesson: PipeWire node ids are per-boot; find the source BY
NAME ("Internal microphones"), never by a cached number.

## 2026-11-02 — PipeWire mic capture WORKS; A5 CLOSED end to end

pw-dump: node 50 = alsa_input.platform-sound.HiFi__Mic__source
(Audio/Source, api.alsa.path hw:OnePlusPad4,2 — correct) and it was
ALREADY the default source. The earlier zero-captures were a tooling
artefact: `pw-record --target 50` (numeric) was not honoured and
pw-link showed the stream linked to HiFi__Speaker__sink:monitor_FL/FR
(hence WRITE_DONEs + silence). `pw-record --target
alsa_input.platform-sound.HiFi__Mic__source` (by NAME) links to
Mic__source:capture_FL/FR. Result: DEC0/DEC1 0x24, MIC BIAS1/ADC1/
TX_AIF1 Capture On, pcm2c RUNNING hw_ptr 109439, READ_DONE 120 ->
event_handler 120 -> period_elapsed 120, capture 228352 frames
(4.76 s), 417061 nonzero samples, max 2287, RMS -42.4 dBFS = real
room audio through the desktop path. Apps using the default source
get the mics. Mic capture is DONE (kernel 0028 + existing 0.2.17 UCM/
WirePlumber userspace). Kernel #39 (0001-0028) is RAM-booted, NOT yet
flashed — flash to make the mic fix permanent. Remaining audio item:
WCD headphone-out (hw:0,1) plays 4 periods then EIO with a guessed
manual route and NO headset plugged in; needs a headset + a proper
Headphones UCM device to test for real. Audio ladder A6 (PipeWire
limiter chain) and A7 (gain raise to 8192) remain as planned.

## 2026-11-02 — #39 FLASHED: microphones permanent; voice loopback confirmed. C4 core audio complete (speakers + mics).

Flashed boot_b with the #39 bundle (a4060fbb, patches 0001-0028). On
the fresh storage boot: boot_b sha == bundle, slot B re-marked
bootable+successful, kernel #39, fixed snd-q6apm (76954e7e) loaded,
card OnePlus-Pad4 registered, touch/wifi/BT coldplug — no regressions.
Voice loopback on that same cold boot: pw-record from
alsa_input.platform-sound.HiFi__Mic__source for 5.18 s captured the
owner speaking at peaks 4961/5317 (ch0/ch1), RMS -35.0/-33.7 dBFS
(ambient earlier ~2300 peak / -42 dBFS), then pw-play rendered it
through the TDM speakers at the bring-up cap. The complete chain —
mics -> WCD9395 -> SoundWire -> tx-macro -> codec-DMA -> ADSP ->
q6apm (0028) -> PipeWire -> speakers — works from storage with no PC
in the loop.

Audio status: SPEAKERS working + flashed; MICROPHONES working +
flashed (kernel 0028 + 0.2.17 UCM/WirePlumber). Remaining audio
ladder: A6 PipeWire speaker-protection chain (swh-plugins limiter,
raw-sink demotion), A7 raise VOL_CTRL_MAX 2056 -> 8192 (stock
ceiling) only after A6 is default, wired headphones (hw:0,1 plays 4
periods then EIO; needs a headset + a Headphones UCM device), BT
pairing test, mic noise-floor check vs Fedora's -64 dBFS (ADPT
disable 0059 is in). Upstream: 0028 should be offered to denialwm
(their open iceland/aston/nx809j regression; Reixo0 carries the same
fix as fcabe5fd25c7).

## 2026-11-02 — A6 speaker-protection chain (0.2.18) + A7 prepped

Interim lever: the PipeWire speaker sink soft volume was 0.40 (plus
the -12 dB DSP cap) — the owner heard playback "like 25%". Raised the
soft volume to 1.0 (wpctl; WirePlumber persists it) — safe, the 2056
DSP cap still bounds everything. Owner-confirmed louder replay.

A6 (0.2.18): ported the Fedora chain verbatim — /usr/share/pipewire/
pipewire.conf.d/62-iceland-speakers.conf (filter-chain sink "Speakers"
= effect_input.speakers: 4th-order 150 Hz HPF -> stock-tone EQ cuts ->
sc4 compressor 2.5:1 over -24 dBFS +9 dB make-up -> fast_lookahead_
limiter at -1 dBFS; flags ifexists+nofail; target.object = our
alsa_output.platform-sound.HiFi__Speaker__sink), /usr/share/wireplumber/
wireplumber.conf.d/62-iceland-speaker-raw.conf (raw sink -> "Speakers
(raw, unprotected)", priority.session 100), /usr/libexec/iceland/
iceland-speaker-default + user unit (WantedBy wireplumber.service,
enabled --global in postinst) which sets effect_input.speakers as the
CONFIGURED default (WirePlumber 0.5 lists filter sinks under Filters
and never picks them by priority). Depends += swh-plugins 0.4.17
(LADSPA sc4_1882 + fast_lookahead_limiter_1913 in /usr/lib/ladspa).
On-device: chain nodes present (plugins loaded), raw sink demoted,
effect_output.speakers -> raw sink linked, voice recording played
through the chain. Packaging bug found + fixed: build-device-package.sh
restored exec bits with a non-recursive chmod usr/libexec/* so the
promoter in usr/libexec/iceland/ shipped 0644 ("Permission denied");
now `find usr/libexec -type f -exec chmod 0755`. Promoter verified
manually: "configured default output effect_input.speakers",
wpctl @DEFAULT_AUDIO_SINK@ = Speakers.

A7 prepped (not deployed): topology rebuilt at VOL_CTRL_MAX=8192 into
out/tplg-8192/ (sha d8f4b5f3, == the earlier reference build —
reproducible); 0.2.19 with the UCM Speaker pin AND FixedBootSequence at
8192. Deploy = stage the 8192 tplg to /lib/firmware/qcom/kaanapali/ +
install 0.2.19 + reboot (rootfs-only; the flashed #39 kernel is
untouched), then verify control max 8192, chain default, listening.

## 2026-11-02 — A7 deploy hit an unrelated boot race: audio stack deferred when the ADSP GPR services never registered

A7 deployed (8192 tplg d8f4b5f3 staged + 0.2.19 UCM pin 8192, asound.
state wiped, `sudo reboot`). On that boot: "--- no soundcards ---".
NOT the display lottery (fb0 up, backlight 2047) and NOT A7 (the 8192
topology is structurally identical to the proven 2056 one — the
generated conf differs in exactly three `max` lines; binary
reproduces). /sys/kernel/debug/devices_deferred told the story:
7660000.codec (va_macro) "unable to get macro clock" -> 6ae0000/6aa0000/
6b00000/6ac0000.codec "supplier 7660000.codec not ready" -> 6ad0000/
7630000.soundwire "wait for supplier pinctrl@7760000 rx/tx-swr-active-
state" (7760000.pinctrl itself deferred) -> sound "snd-sc8280xp:
Primary TDM Playback: error getting cpu dai name". Root: the macro
clock comes from q6prm (DSP PRM clock service over GPR); dmesg on that
boot had NO "gprsvc:service" registrations at all although remoteproc
adsp was "running" — the ADSP GPR/APR services did not come up, so
q6prm never probed and everything audio stayed deferred past the
deferred-probe window. A plain reboot: card registered at 0 minutes,
deferred list clean. => intermittent ADSP GPR-registration race.
TRACKED (A8 hardening): adopt Fedora 0130 (ADSP reserved memory
0x4c00000 -> 0x5000000, "the signed ADSP image spans 0x5000000") and
0194 (ADSP remote-heap no-map) — the most plausible fixes for a flaky
ADSP bring-up; census how often it recurs. Runbook: after any reboot,
confirm /proc/asound/cards before audio tests; if empty, check
devices_deferred, then reboot.

## 2026-11-02 — A7 PASSED: speakers at the STOCK ceiling behind the protection chain. Audio ladder A0-A7 COMPLETE.

On a good boot (card at 0 min, deferred list clean): control
"stream0.vol_ctrl0 MultiMedia1 Playback Volu" max=8192, value 8192
(0.2.19 UCM FixedBootSequence + Speaker pin); a write of 9999 pins at
8192 (amixer client clamp + kernel 0021 clamp). iceland-speaker-default
active on the fresh boot, @DEFAULT_AUDIO_SINK@ = effect_input.speakers.
3 s -20 dBFS tone through the chain at the stock ceiling: effect_output
-> raw sink linked, ALL SIX TFA9865 reg 0x12 = 0x0929 (MANSTATE 9,
operating), zero new dmesg. Mic sanity on the 8192 topology: DEC0 0x24,
151552 frames, 266098 nonzero, max 2742. Banked: 8192 tplg into
out/rootfs-overlay (d8f4b5f3), build-audio-topology.sh default 8192,
manifest updated. A7 is rootfs-only (firmware file + 0.2.19) — already
permanent on the tablet; kernel #39 flashed unchanged.

AUDIO STATUS: speakers at stock loudness with HPF/EQ/compressor/-1 dBFS
limiter protection as the default sink; microphones working (kernel
0028 + UCM); all permanent. Open audio items: (1) ADSP GPR-registration
boot race -> whole audio stack deferred, seen once (hardening: Fedora
0130/0194 ADSP memory patches, a kernel/DT flight); (2) wired
headphones (hw:0,1 plays 4 periods then EIO; needs a headset + a
Headphones UCM device); (3) BT audio pairing test; (4) mic noise-floor
check vs Fedora's -64 dBFS; (5) offer 0028 upstream to denialwm.

## 2026-11-02 — ADSP boot-race hardening prepped: patch 0029 (Fedora/infiniti 0130, ADSP reserved memory 0x4c00000 -> 0x5000000)

Rationale: "the signed ADSP image spans 0x5000000 bytes" but our
kaanapali.dtsi reserves 0x4c00000 at 0xa1400000 — the last 4 MiB of
the signed image lie outside the carveout, so Linux can allocate those
pages and corrupt the DSP: a textbook cause of an INTERMITTENT ADSP/
GPR bring-up failure (works until the overlap is touched), matching the
once-seen "no gprsvc registrations -> q6prm never probes -> whole audio
stack deferred" boot. Applies cleanly as 0029 (one-line DT change ->
Image/DTB rebuild, bundle flight, flash). Fedora 0194 (ADSP remote-heap
no-map) is NOT adopted: it conflicts and is a prerequisite for a
linux-next fastrpc backport we do not carry. Proof of the race fix is
statistical (census boots); 0029 is correct on its own merits.

## 2026-11-02 — CORRECTION: 0029 was a no-op; the real audio boot race was the userspace pd-mapper. FIXED (rootfs-only, 0.2.20), 10/10 reboots clean.

0029 withdrawn. The claim behind it ("the signed ADSP image spans 0x5000000
but the carveout is 0x4c00000") is true of kaanapali.dtsi — measured: the
loadable ELF span of qcom/kaanapali/iceland/adsp.mbn is exactly 0x5000000
(0x9f300000..0xa4300000, 80.0 MiB; ph51 is real code/data ending 1.3 MiB
past the old boundary) — but it does not apply to this device: the board
file kaanapali-oneplus-iceland.dts:21 does `/delete-node/ &adspslpi_mem;`
and redefines adspslpi@a1400000 at :223 with `0x5000000`. The live DT on
kernel #39 already reads `00 00 00 00 a1 40 00 00 00 00 00 00 05 00 00 00`
and /proc/iomem starts System RAM at 0xa6400000. The DTB with and without
0029 is identical for iceland, so the "hardening flight" would have tested
nothing. Removed from the series (28 patches, 0001-0028); the mdt_loader
bounds check (drivers/soc/qcom/mdt_loader.c:397 "segment outside memory
range") would have refused the image outright had the carveout been short,
which is the tell I should have checked first. Lesson, again: measure the
live device before adopting a sibling's fix.

The actual race, from the persistent journal (41 boots on this rootfs):
three boots (-33, -22, -1) had "no soundcards". Signature in every one:
ADSP "is now up" at ~2.3 s as always, then

    PDR: service lookup for avs/audio failed: -6

and never a single "Adding APR/GPR dev". -6 = -ENXIO = the ADSP's service
locator answered but did not list avs/audio in msm/adsp/audio_pd.
pdr_interface.c:448 returns without clearing need_locator_lookup, and
pdr_locator_work only re-runs when a locator server (re)appears — so one
wrong answer leaves audio dead until the next reboot (q6prm never probes,
va_macro "unable to get macro clock", every macro/swr/card deferred).

Why the ADSP sometimes did not list it: two protection-domain mappers were
answering the DSP's domain query. The kernel's qcom_pd_mapper (=m,
autoloaded on the qcom_common.pd-mapper auxiliary device) carries the
kaanapali table (qcom_pd_mapper.c:394 kaanapali_domains = adsp audio, ois,
root, sensor + cdsp root). Ubuntu's protection-domain-mapper package also
runs pd-mapper.service, which reads JSON service lists from /lib/firmware
— and the only one present is adspr.jsn (the ADSP root PD). Census of all
41 boots, "Started pd-mapper.service" time vs the PDR outcome line:
every failure had the userspace mapper up BEFORE the lookup (3 failures in
8 such boots: -1 by 60 ms, -22 by 91 ms, -33 by 77 ms); 0 failures in the
22 boots where it came up after. qrtr-ns.service is the kernel name
service's dormant twin ("nameserver already running, going dormant").

Fix: mask pd-mapper.service and qrtr-ns.service (device package 0.2.20
postinst; postrm unmasks on purge). Rootfs-only — no kernel change, no
flash. Applied live first (`systemctl mask --now`, mic still capturing),
then an automatic 10-cycle reboot census over usb0: 10/10 boots published
the audio PD at 2.29-2.38 s ("PDR: Indication received from
msm/adsp/audio_pd"), card present, 2 GPR services each time. Not added:
early loading of qrtr_smd/qcom_pd_mapper via modules-load.d — no evidence
the kernel mapper was ever late (0/22), so it stays one variable per flight.

Also measured on the way: adsp.mbn loadable span 0x5000000 (the board DT
is right); CoreSight TNOC `111b8000.tn` is the only entry in
devices_deferred (clock from aoss_qmp; harmless, not audio).

## 2026-11-02 — Repository published: github.com/jstockdale/ubuntu-oneplus-pad-4

Before the first push: history rewritten to drop out/kernel (a 39 MiB
Image committed with the 2026-10-30 gadget-serial work) and out/ramdisk —
148 commits kept, pack 424 KiB; full-history scan for credentials (none;
the Wi-Fi profile was only ever applied by hand on the device) and device
identifiers (only the fastboot serial in four provenance notes, kept on
purpose then — superseded 2026-11-03: the serial leaves current text, `<serial>` in file names and "the owner's tablet" in prose; git history keeps it). Licensing made explicit: BSD-3-Clause for everything this port
wrote (SPDX headers on every script and config that takes a comment),
GPL-2.0-only for kernel/patches (From/Signed-off-by completed on our
own patches), MIT inherited by the three PipeWire speaker files from
tb323fu-linux and acknowledged for the four scripts derived from the gts9u
port; the Fedora iceland port's userspace (UCM, chain adaptation) carries
attribution and a note that that repository declares no license. 0028 is
prepared for Perpetua in docs/upstreaming.md. README rewritten with the
"heavy development" banner at the top and the verified status table;
hardware-status.md brought up to date.

## 2026-11-02 — 0028 upstream status: Perpetua fixed READ_DONE itself today

While preparing the submission (upstream head 5c1eafa7b755 still had both
strict checks), perpetua/v7.3 moved to b7d639cfb282 and gained
9ba37ef1db70 "ASoC: qcom: q6apm: accept short read-done responses"
(Doctor Logix, 2026-11-02): READ_DONE now requires
offsetofend(typeof(*rd_done), buf_addr_msw) — our 0028 READ_DONE hunk,
with the comment "Kaanapali's DSP sends 56 bytes, short of the metadata
fields at the end". So the microphone regression is fixed upstream
independently (third implementation of the same fix: ours, Reixo0's
fcabe5fd25c7, theirs). Consequences: 0028's READ_DONE hunk is dropped at
the next pin bump (pin must pass 9ba37ef1db70); the WRITE_DONE hunk,
which upstream still lacks, has no observed failure behind it on this
device (its DSP sends the full 32 bytes) and is prepared as a one-line
consistency patch (branch q6apm-write-done-payload-size in the local
clone, docs/upstreaming.md) for the owner to open if wanted.

Also seen on the branch since our pin, worth the next pin bump: kaanapali
CPU passive cooling for every board (8bd03159587a), qcom_battmgr asking
Oplus PD sources for 9 V (006b67a31bae), ath12k PCIe DRV wake knobs
(476ac2f9e476), dpu/dp fixes for DisplayPort over USB-C.

Bundle note: the 29-patch build kicked before 0029 was withdrawn did NOT
produce a bundle. Its compile completed (every module linked), but the
script's staging steps failed with exit 127: bash reads a script by byte
offset as it runs, and three header lines (the SPDX/MIT notice) were
inserted at the top of scripts/build-mainline-kernel.sh while it sat in
the long make; on return bash resumed mid-comment and executed "------"
as a command. Self-inflicted; the kernel is fine. out/ is unchanged
(Image c242a7ed, DTB 7a366caa, 938 modules, bundle a4060fbb = #39, all
re-hashed). The compiled 29-patch DTB left in the build directory is
byte-identical to #39's (cmp, 7a366caa) — the build-level proof that
0029 changed nothing for this board. Nothing to fly or flash; #39 stays
on boot_b. Rule, added to the runbook: never edit a script while it is
running. The tablet's initramfs regenerated by 0.2.20 (0e12c8cf) is
staged at out/initrd.img-7.3.0+.post-0.2.20 for the next bundle build.

## 2026-11-02 — Readiness review integrated: plan revised; C5 guards shipped (0.2.21); T2 passed; VPU series imported (0029–0036) and building

Five readers (VPU, sensors, desktop, suspend, remaining audio) checked the
plans against the pinned tree, the build config, the overlay, the archives
and the live tablet; their corrections are folded into bringup-plan.md
(rewritten), media-misc-plan.md and sensors-plan.md (correction blocks at
the top), hardware-status.md and runbook.md. Load-bearing findings:

- Display: 20/20 of the last boots (kernels #36–#39) bring up fbcon, msm
  and the GMU; the 8 "DSI PLL(0) lock failed" + 1 "phy driver is not
  ready" lines are on every boot. The "lottery" is retired.
- VPU: driver (VPU4x) present at the pin, no kaanapali compatible; DT
  consumers (video_mem, videocc + 5 GDSCs, GCC AXI, icc, OPP labels, IRQ
  174, SIDs 0x1940/0x1943/0x1944/0x1a20) all present and free; config
  complete; vpu40_2v.mbn (69d4e215…) on tablet/overlay/manifest; Perpetua
  head has no iris work. Imported from /srv/ubuntu-iceland/ref/
  iceland-linux (Fedora queue, Qualcomm authorship kept): 0029 platform
  data, 0030 dtsi node (applies at +109 lines), 0031 OUR board enable
  (made as a real commit on a scratch worktree, 4 lines), 0032–0035 the
  VPU4x buffer-size fixes, 0036 bus_info. All 36 apply in order; iris
  node at kaanapali.dtsi:2775 and the compatible at iris_probe.c:388 on
  the scratch tree. Build kicked (build-vp0.log) — scripts untouched
  while it runs.
- Desktop gates: Gate 0 = 0.2.21 (fwupd pin -1 + masked units, sleep/
  suspend/hibernate/hybrid-sleep masked, logind HandlePowerKey=ignore +
  LongPress=poweroff, dconf user db and GDM greeter drop-in: no idle
  suspend, power button interactive, mutter experimental-features []).
  Measured after install: apt -s ubuntu-desktop-minimal = 844 packages,
  0 fwupd; all masks hold; logind shows both keys. Gate 1 = touch-plan T2
  (never run before): fb0 blank 4 / unblank 0 ×3 on #39 — backlight
  bl_power followed 4→0 each cycle, zero kernel messages, touch and pen
  devices still registered (event3/event4); tap confirmation pending
  (IRQ 254 msmgpio counter at 84 before). No orientation transform needed
  for GNOME (no DT rotation, landscape-native, touch swapped/inverted in
  DT); integer scaling pinned by default (tb323fu's 2.2857× pitfall).
- Sensors: kernel side complete on #39 (fastrpc/qrtr/pd_mapper loaded;
  SSC service 400 already on QRTR — the plan's S0 baseline was wrong);
  only /dev/fastrpc-adsp (non-secure node, Fedora 0061) is missing; all
  DSP-tree inputs on the host; NOTHING of the userspace stack exists in
  Ubuntu 26.04 (libssc absent, iio-sensor-proxy 3.8 without SSC,
  hexagonrpcd 0.4.0 too old) → S1 is a host packaging day before any
  flight. Archive facts updated (libssc 0.4.4-2 sid, hexagonrpc 0.5.0-1
  experimental, iio-sensor-proxy 3.9-1).
- Audio: mic noise floor measured −61.5/−60.5 dBFS RMS (peaks 322/144)
  vs Fedora's −64 dBFS quiet room — parity, item closed.
- mem_sleep default is "deep" on this kernel: an accidental suspend today
  would be PSCI deep, hence the masked sleep targets in 0.2.21.

## 2026-11-02 — VP0 build attempt 1 failed on 0031 (my error); regenerated

The first 0031 was generated with `git format-patch -1` on a scratch
worktree where 0001–0030 were only STAGED (git apply --index), so the
commit — and the patch file — contained the whole series plus the four
new lines; the build script, which applies each file on the pristine pin,
died on it ("patch failed: kaanapali-oneplus-iceland.dts:39 …"), and my
own apply-check had never re-applied 0031 as a file. Regenerated from a
committed baseline: 0031 is now one file, +4 lines; all 36 patch FILES
apply in order on a fresh worktree (checked the way the build does it).
Rule: apply-checks test the patch files, never the worktree they were
made from. Build re-kicked (build-vp0.log) with the 0.2.21 initramfs.

## 2026-11-02 — Suspend and polish findings integrated; C5 desktop install started

Suspend reader (C6), all verified on the live tree/tablet: never suspended
(suspend_stats 0/0); mem_sleep "s2idle [deep]"; PCIe WAKE# armed as a
level-high dedicated wake IRQ (IRQ 256, gpio104 pull-up) = instant wake,
disarmable via power/wakeup=disabled on 0000:00:00.0; the pin lacks
Perpetua ebe4aed7e940 (GDSCs OFF_ON→RET_ON; "on resume gcc_pcie_0_gdsc
stays stuck off and the phone resets") — mandatory before any flashed
suspend; CONFIG_PM_DEBUG unset; no MCQ on our UFS DT (the "MCQ suspend
fix" was a misreading); pciehp (CONFIG_HOTPLUG_PCI_PCIE=y) is Perpetua's
route for root-port D3; rpmh-stats/two-cluster PM domains (d68240c6e4bb)
gate the drain rung. The serial console is the gadget and drops across
sleep. Plan C6 rewritten around F1 = rtcwake -m freeze on #39 with Wi-Fi
off and WAKE# disarmed, in a transient unit, after one hard-reset drill.

Remaining-audio reader: headphone "4 periods then EIO" = starvation with
no jack detected (HPH DAPM endpoint gated by the jack), not a bug; the Pad
4 has no 3.5 mm jack → needs a USB-C analog headset (owner question).
Fedora 0186–0192 are already in the pin (audio-plan corrected); 0059 is
complete; mic floor at parity. BT broadcasts the board file's placeholder
AD:5A:00:00:00:25 and the WLAN MAC is the firmware default — persist on
this unit has no bluetooth dir, so identity will be owner-supplied or
derived from the SoC serial (phonewave method) in 0.2.22. Pen: Fedora 0036
hunk 5 needs rewriting for our probe, plus a pen touchscreen_report_pos
fix nobody carries. Thermal: kernel loops fine; NTC/skin zones need the
ADC pin-bump work before any daemon. Licensing nuance: some Fedora files
DO carry SPDX (GPL-2.0-or-later helpers) — README caveat refined.

C5 flight started: `ubuntu-desktop-minimal` installing on the tablet as a
transient systemd unit (iceland-desktop-install.service, log in
/var/log/iceland-desktop-install.log), detached from ssh; 844 packages.
VP0 build running in parallel on the host (36 patches, build-vp0.log).

## 2026-11-02 — C5 flight: desktop installed; one self-inflicted dpkg error (dconf key syntax), fixed in 0.2.22

`ubuntu-desktop-minimal` (844 packages) installed on the dev rootfs as a
transient unit. apt exited 100: `dpkg: error processing package ibus` and
`ibus-table` (configure). Cause: the 0.2.21 dconf keyfile wrote
`[org/gnome/mutter] experimental-features=[]`; dconf cannot type an empty
`[]` ("unable to infer type"), so the dconf trigger those packages' postinst
runs failed — on the minimal rootfs there had been no dconf binary, so the
file was never compiled before the desktop install. Fix: the GVariant-typed
`@as []`; `dconf update` then compiled (584 B), `dpkg --configure -a`
finished, `dpkg --audit` empty, `apt -f install` nothing to do. The system
db reads back as intended: sleep-inactive-battery-type 'nothing',
power-button-action 'interactive', experimental-features @as []. fwupd
still absent (the pin held through 844 packages), suspend.target masked.
Shipped as 0.2.22. Lesson: compile every dconf keyfile on the host
(`dconf compile`) before it ships.

Critic verdict (readiness workflow, 6 agents, 278 tool uses): the executed
order is the recommended one — C5 (rootfs-only) first, the VP build gate in
parallel, VP1 RAM boot with the owner at the device, VP2 then flash,
sensors S1 as a host-side track, C6 suspend last (can hang/reset; the
hard-reset gesture is undrilled). Its own re-checks caught my broken first
0031 (already fixed) and three stale statements, now corrected: GStreamer
and clips are staged, the dconf db needed compiling, "tmux" is not on the
tablet. Also noted: the build's `rm -rf out/kernel-iceland` discards the
host copy of #39's modules — the tablet's tree is backed up
(backups/tablet-modules-7.3.0+-kernel39-20261102-1712.tar.gz, 938 .ko).

Fedora firmware repo sparse-cloned (ref/iceland-firmware): socinfo values
family=Snapdragon hw_platform=MTP machine=CANOEP platform_subtype=Unknown
platform_subtype_id=0 platform_version=65536 revision=2.0 soc_id=661 (the
three the sensors plan lacked). Its README grants only the right to use
the files with a Pad 4 ("all rights remain with their owners") — the
thermal-model.json there is NOT redistributable under our license; the
thermal daemon rung must either get permission or re-derive the model.

## 2026-11-02 — VP0 build gate PASSED: kernel #41 (0001–0036), bundle aa88f542

build-vp0.log attempt 2: 36/36 applied, 0 errors, built 01:49:59Z. Image
bae96cc8, DTB 045498a9 (differs from #39's 7a366caa by the iris node),
initramfs 812ed6c3 (post-0.2.21), bundle boot.img aa88f542 (96 MiB).
Gate: `modinfo qcom-iris.ko.zst` → 2 × qcom,kaanapali-iris aliases;
`dtc -I dtb` → video-codec@2000000 compatible qcom,kaanapali-iris, reg
0x2000000/0xf0000, IRQ 174, iommus SIDs 0x1940/0x1943/0x1944/0x1a20,
status okay, firmware-name qcom/kaanapali/iceland/vpu40_2v.mbn. Module
diff vs #39 (938 .ko): exactly one — qcom-iris.ko.zst — so the RAM flight
is one variable. The tablet's #39 module tree was backed up before the
single module was pushed and depmod re-run. VP1 = `fastboot boot
out/bundle/boot.img` (RAM only), then scratchpad/flight-vp1.sh.

## 2026-11-02 — C5 on glass: greeter seen by the owner; T2 tap gate CLOSED

Owner at the device: GDM greeter visible on the panel; logging in through
the on-screen keyboard. The touch interrupt counter (IRQ 254, NVT-ts-spi
on msmgpio) moved 84 → 456 with those taps, on the same boot as the three
blank/unblank cycles — touch-plan T2 is closed: touch survives panel
power-down/up with the 0007/0008 panel-follower patches. Greeter facts
from mutter over its session bus: DSI-1 3392×2400@120 (DRM-preferred;
144 available), preferred scale 2.0, "Unknown experimental feature
'scale-monitor-framebuffer'" is GNOME 50's harmless note about a retired
key.

## 2026-11-02 — C5 on glass: password accepted, session died at Xwayland (/tmp/.X11-unix owned by the greeter) — fixed live; GDM-started-by-hand artifact

Owner reports: touchscreen, on-screen keyboard and the greeter all work,
login bounces back. Journal: pam_unix(gdm-password:session) opened the
session and the keyring unlocked each time, then 1.2 s later
`org.gnome.Shell@ubuntu.service: Main process exited, code=killed,
status=6/ABRT` and `GdmDisplay: Session never registered, failing`. The
shell's own line: `Failed to start X Wayland: Wrong ownership for
directory "/tmp/.X11-unix", owned by 60578 but should be same as /tmp
(owned by 0) or 1000`. Cause: systemd-tmpfiles creates /tmp/.X11-unix
root:root 1777 at BOOT (x11.conf `D!`), the minimal rootfs never had it,
and GDM was started by hand after the in-place install, so the greeter's
Xwayland (uid 60578) created it; mutter's ownership check then aborts
every user session. Fix: chown root:root + chmod 1777 on
/tmp/.X11-unix and siblings; a reboot would have done the same. Not a
port bug; noted in the C5 procedure (after an in-place desktop install,
run `systemd-tmpfiles --create` or reboot before the first login).
Also seen in the same attempt, as predicted by the polish reader:
`libinput error: event4 - NVTCapacitivePen: missing tablet capabilities:
btn-stylus resolution. Ignoring this device` — the pen patch rung (A.3).

## 2026-11-02 — MILESTONE: GNOME desktop login on glass. C5 flight PASSED.

After the /tmp/.X11-unix fix the owner logged in through the on-screen
keyboard: "It works!!!". Verified over ssh: session 86 Type=wayland
Class=user Seat=seat0 VT=2, XDG_CURRENT_DESKTOP=ubuntu:GNOME, mutter
current mode 3392x2400@120 with preferred scale 2.0, gsettings
sleep-inactive-{ac,battery}-type 'nothing' and power-button-action
'interactive' in effect, fwupd 0 processes, mem_sleep still "[deep]"
behind the masked sleep targets, PipeWire default sink
effect_input.speakers (filter-chain sinks appear under Filters in
WirePlumber 0.5, hence no star in the Sinks list) with a 1 s tone played
through it, default source the internal microphones, CPU zones at 41 °C
idle, touch IRQ 254 at 1307 and rising. Shell errors this boot: only the
two pre-fix Xwayland aborts. Pen ignored by libinput (A.3). Owed for the
C5 gate: a cold-boot census with GDM (the next reboot), the 25-min idle
observation, the power-press dialog, four-corner taps under the
compositor. The clean-image path (guards folded into the desktop
profile) and the 24 h soak follow. Phase order so far today: C4 closed,
0029 withdrawn, pd-mapper race fixed, repo published, VP0 built, C5
landed.
Owner confirmed the in-session tone through the protected Speakers sink
("good speaker output") — audio in the GNOME session closed as well.

## 2026-11-02 — Google Chrome (arm64) installed on request

Google now publishes Linux arm64 builds: google-chrome-stable
156.0.8078.79-1, 137 MB. Provenance verified on the host before anything
touched the tablet: Google's linux_signing_key.pub → good signature on
dists/stable/Release → Packages (binary-arm64) sha256 matches Release →
the exact pool file the index names, sha256
dc66f2d96853153e350c4a0944da4503cae39c2fcbcdb4e0057c64f6c49202ff,
matches. Installed with `apt install ./deb` (dependencies from the
archive; the package adds google-chrome.sources + key so it updates via
apt), dpkg --audit clean, fwupd still absent. Headless sanity as the
ubuntu user renders a data: URL and exits 0; `google-chrome --version` =
156.0.8078.79. Kept outside the repo at /srv/ubuntu-iceland/out/chrome/.

## 2026-11-02 — VP1 FIRST LIGHT PASSED: iris VPU probes on kernel #41 (RAM boot)

Owner `fastboot boot`ed bundle aa88f542 (kernel #41 = 0001–0036). At 21 s
uptime: live DT has soc@0/video-codec@2000000 status okay, firmware-name
qcom/kaanapali/iceland/vpu40_2v.mbn; `platform 2000000.video-codec:
Adding to iommu group 12` at 0.24 s; driver qcom-iris bound; /dev/video0
= "Iris Decoder" (OUT: H264, HEVC, VP90, AV01; CAP: NV12, Q08C, P010,
Q10C), /dev/video1 = "Iris Encoder" (OUT: NV12, Q08C; CAP: H264, HEVC);
zero iris error lines; SMMU: only the baseline cbfrsynra=0x800 lines,
none on 0x1940/0x1943/0x1944/0x1a20; audio card, ADSP/CDSP, touch, the
single deferred TNOC entry all as on #39. Firmware/PAS happens at the
first session open — VP2 (decode) is the proof.

## 2026-11-02 — VP2 on kernel #41: firmware system error on the first real session; the iris fix set (13 patches) goes in as 0043–0055; build #42

GStreamer registered v4l2{h264,h265,vp9,av1}dec and v4l2{h264,h265}enc on
the new nodes. H.264 and HEVC pipelines died at 0.02 s — NOT the decoder:
`failed delayed linking some pad of GstQTDemux to GstH264Parse` (a caps
problem between the test clip's container and the parser/decoder; the
device opened, and `v4l2-ctl --set-fmt-video-out H264` +
`--try-fmt-video NV12 1920x1080` are accepted). The VP9 pipeline
(matroskademux → vp9parse → v4l2vp9dec) was the first to reach the
firmware: 9 s in, `qcom-iris 2000000.video-codec: received system error
of type 0x5000003`, and the pipeline hung (killed). No SMMU faults on the
video SIDs; nothing else on the system affected (ssh, GDM, audio alive).
My diagnostic ssh died once because `pkill -f` matched its own command
line — the runbook rule, re-learned; use `pkill -x`.

The 13 iris patches the plan had deferred as "VP4 hardening" describe
this failure: infiniti 0069 "Release the MVP NoC low-power request on
vpu4x — otherwise the next session after a power collapse hangs the
firmware", 0070 (kaanapali firmware crashes on B-frames without
hierarchical-B), 0071 (error flags on input buffers make GStreamer drop
frames); iceland 0157 (iova allocation from the restrict region — DMA
addressing per SMMU stream), 0158 (bit-depth validation of capture
formats), 0159/0160 (hfi_sys_ops NULL guard, invalid uc_region boot
failure), 0246 (reset the AHB bridge before HW-controlled power mode),
0247 (power-off ordering), 0248–0250 (core lock, open limit, instance
refcount), 0292 (SMPTE 170M signalling). All 13 apply on 0001–0036;
imported as 0043–0055 (0037–0042 are reserved for the stylus patches in
preparation), authorship kept. Build #42 = 49 patches kicked
(build-vp1b.log). The tablet stays on the #41 RAM boot meanwhile.
Addendum: the H.264/HEVC "instant failures" were the test clips. gst-
discoverer on the tablet: the host-made H.264 file is High 4:4:4 Profile,
10-bit (x264enc took the test source's native format); the decoder
advertises baseline/main/high/constrained-high at 8-bit 4:2:0 only, so
GStreamer's refusal to link qtdemux→h264parse→v4l2h264dec was correct.
Clips regenerated with explicit I420 (H.264 high, HEVC main, VP9
profile 0), caps verified before use. Rule for the media plan: verify a
test clip's profile/chroma/bit depth with gst-discoverer before blaming
a decoder. Only the VP9 run exercised the firmware (→ system error).

## 2026-11-02 — VP2 DECODE PASSED on kernel #41 (RAM boot) with correct clips

With 8-bit 4:2:0 clips (profiles verified by gst-discoverer), on the same
#41 boot that had logged the VP9 system error: H.264 1080p30 → NV12,
302/302 frames, two runs bit-identical (md5 bfd227becf56), 0.38 s wall
for 10 s of video, 0.06 s user + 0.23 s sys (hardware, ~800 fps
throughput, frame 0 luma min 0 / max 254 / mean 120.9 = real SMPTE
bars); HEVC 302 frames in 0.30 s; VP9 302 frames in 0.29 s with NO
system error. Zero SMMU faults on the video SIDs, no new kernel errors,
audio card untouched. Conclusion: the earlier system error was provoked
by the defective VP9 clip (a 4:4:4/10-bit profile the hardware does not
support — the firmware faulted instead of rejecting the stream; the
driver recovered the core on the next session). Tracked for VP4: an
unsupported VP9 profile must be rejected at S_FMT/stream start, not
crash the firmware. Encoder: v4l2h264enc produced 4.2 MB for 60 frames
of 720p in 0.11 s; the decode-back gave 0 frames — under investigation
(SPS/PPS / stream format), not a hardware fault per the kernel log.
Build #42 (0001–0036 + the 13 iris fixes) continues; it is the flashing
candidate once its own RAM-boot battery passes.

## 2026-11-02 — VP3 on #41: hardware H.264 encode produces a valid bitstream; the VUI colour fields need 0292 (in #42)

GStreamer, not the hardware, caused the first encode failure: with no
downstream caps `v4l2h264enc` programmed the first menu entries —
Baseline, level 1.0 — for 720p30 (SPS bytes 42 80 0a; h264parse: "VUI
framerate 30.0 exceeds allowed maximum 0.4"), and that nonsensical
session was the second firmware system error (319 s). Constraining the
caps after the encoder (`video/x-h264,profile=high,level=(string)4.1`)
gives a proper SPS (profile_idc 100, level_idc 41): 60 × 720p30 in
0.36 s, 300 × 1080p30 in 1.06 s wall (0.81 s of it videotestsrc), no
firmware errors. The bitstream is valid: gstreamer1.0-libav's avdec_h264
decodes all 60 frames. The hardware decode-back and mp4mux still fail at
caps negotiation because h264parse derives `colorimetry=2:4:5:4` from the
VUI colour description the encoder writes — exactly what Fedora 0292
("signal SMPTE 170M as 6/6/6 and map decoded …", carried as our 0055)
fixes; re-test on #42. Robustness items for VP4: a nonsensical level or
an unsupported VP9 profile must be rejected, not crash the firmware.
Media-plan rule: always constrain profile/level after v4l2h264enc in
test pipelines (real apps do), and verify clips with gst-discoverer.

## 2026-11-02 — Stylus input patches 0037–0039 adopted (host-verified, not flown)

From the pen-input agent's work (/srv/ubuntu-iceland/build/pen-work): 0037
= Fedora 0036 adapted (its hunk 5 targeted input_set_abs_params lines our
DT-property probe does not have; the resolution helper now runs after
touchscreen_parse_properties and computes DIV_ROUND_CLOSEST(max+1, mm)
per axis from that axis's registered range, swapping the two lengths
under touchscreen-swapped-x-y; BTN_STYLUS/BTN_STYLUS2 declared and fed
from pen_btn1/pen_btn2, released on suspend and pen-out); 0038 =
touchscreen-x-mm 193 / y-mm 274 in the controller's portrait frame
(Fedora's 274/193 pairing is right only for their hard-coded landscape
driver); 0039 = pen position clamped to prop.max_x/max_y and reported
through touchscreen_report_pos with the finger's parsed ranges — the
stock dtbo (entry 00, nt36536@0) gives touchpanel,panel-coords and
touchpanel,pen-panel-coords both 24000×33920, display-coords 2400×3392
(10 units/px), pen-max-pressure 0x4000, pen-max-tilt 60/60, so no
scaling. Resulting resolution: 124 units/mm on ABS_X/ABS_Y and
ABS_MT_POSITION_X/Y alike (libinput will see ~274×194 mm). libinput
1.31's tablet_reject_device() needs x/y + (BTN_TOOL_PEN or BTN_STYLUS) +
a non-zero resolution on both axes — resolution was the actual blocker.
Verified: git am on a committed 0001–0036 baseline, nt36xxx.o compiles
with 0 warnings (W=1: only the pre-existing pen_battery unused), DTB
shows the two properties, all 52 patch files (0001–0039, 0043–0055)
apply in order on the pin. Open for the flight: tilt axes are not
transformed (position only) — record TILT signs per screen edge; which
barrel button is BTN_STYLUS vs BTN_STYLUS2; pressure ceiling actually
reached (stock also lists a 4096-max "other pencil"); the battery byte
stays unreported until a power_supply exists (pen-charger rung).

## 2026-11-02 — Pen charger (MT5806) ported and staged (0056–0062), own flight later

From the pen-charger agent (/srv/ubuntu-iceland/build/pen-charger-work):
Fedora 0091/0092/0093 need three things our tree lacks — found by
grepping every symbol, label and compatible the patches reference across
both Fedora queues and checking the pin + 0001–0036: (1) the pmic_glink
"hboost" auxiliary device (Fedora 0090; adapted so the HBOOST client bit
hangs off oplus,kaanapali-pmic-glink, our board's first compatible, which
battmgr also keys on — Fedora used a new oneplus,iceland-pmic-glink
string); (2) PMH0101 level shifters ls1–ls4 as RPMh XOB regulators (Fedora
0084/0085; the board instantiates ls3/ls4, which gate the I2C hub bus the
charger sits on — without them the rpmh driver silently ignores the nodes
and nothing votes the shifters on); (3) the pmic-gpio include for
PMIC_GPIO_STRENGTH_LOW (Fedora has it from a camera patch we do not
carry). Already present here: i2c_hub_1 / i2c_master_hub with the gpio78/79
pins, pmih0108_e1_gpios, the pmic_glink client API, XOB ops, geni
i2c-master-hub drivers. Not brought in: battmgr OPLUS patches, camera
shifters, pmic_glink early attach. 0062 = Fedora 0179 (first s2idle after
load aborted by the IC's post-start IRQ) included for C6. Verified: the
seven files apply after 0001–0055 and after 0001–0039 (git diff --cached
against the committed tree = 0 lines); mt5806_pen_charger.o, pmic_glink.o,
qcom-rpmh-regulator.o compile with 0 warnings (W=1 too); DTB 154286 B
with wireless-charger@2b (IRQ tlmm 169 edge-falling, gpios 8/2/7/11,
7000000/10000000 µV, five pinctrl phandles resolving, wakeup-source),
i2c@984000 okay at 400 kHz, ls3/ls4 always-on, touchscreen node intact
with 193/274. dt_binding_check skipped (no dt-schema on the host). Staged,
not in the build glob, until stylus-input bundle #43 has flown — the
level-shifter regulator prerequisite could fail the whole PMH0101
rpmh-regulator probe if LS3B_E0/LS4B_E0 were missing from the command
DB (display rails), which must not confound the stylus evaluation.

## 2026-11-02 — Why the tablet charges at ~10 W: the pin predates Denial's charging work

Live on the PD 3.0 adapter (over Wi-Fi; usb0 unplugged): qcom-battmgr-usb
online, voltage_max 5000000, input_current_limit 2000000, 4.898 V ×
1.990 A = 9.75 W at the input; battery Charging at 54 %, 3.999 V ×
1.736 A = 6.94 W; typec power_operation_mode usb_power_delivery, PD 3.0,
partner supports PD; the UCSI source supply reports 0 (no capabilities
surfaced); dmesg: qcom_battmgr "unknown message 0x1000a" — the firmware's
input-event notification our driver drops. Perpetua perpetua/v7.3 since
our pin: eleven qcom_battmgr commits (request matching, errno results,
service-up enable, host-set and type-based input limit with a ramp, wall
chargers to 3 A, input events, status/power derivation, and on Nov 3
"ask Kaanapali Oplus PD sources for 9 V": 500 mA → 9 V PDO → 1.5 A, the
stock 13.5 W) plus SuperVOOC: SC8547D charge-pump driver, oplus_svooc
protocol library, sc8547_svooc session driver, WCD939x D+/D- mux, PMK8850
Gen4 ADC + four thermistors; devices/iceland/charging.md records 51–55 W
from the 80 W adapter with the firmware's overheat trip at 59 °C pumps
and a design target of ~55 W under 70 °C limits. The battmgr series does
not apply standalone on our pin (depends on the five earlier battmgr
commits); cherry-picking ~25 commits is the wrong vehicle → new rung P
(pin bump) in bringup-plan.md, after the VP/stylus flights and flash.

## 2026-11-02 — Pin-bump dry run: 55/59 of our patches apply on Perpetua head

Scratch worktree at origin/perpetua/v7.3 = b7d639cfb282 (100 commits past
7c98a10e6bb7); `git apply --index` of kernel/patches/0001–0055 +
staged/0056–0062 as files: 55 apply, 4 conflict — 0028 (READ_DONE hunk
now upstream), 0031 (board dts tail moved), 0058 (pmic_glink.c +
compatible renamed to oneplus,kaanapali-pmic-glink by 5ff346c547a7),
0061 (board dts gained the charge pumps, thermistors and the cooling
include). Only six head commits touch files our series touches. Owner
confirmed the order: rung P after #44 and its flash.

## 2026-11-02 — Build #42 gate PASSED (0001–0036 + 0043–0055), bundle 82219574

build-vp1b.log: 49 applied, exit 0, 0 errors; built 03:14:45Z. Image
d17b2b02; DTB 045498a9 = #41's (the fix set is driver-only); qcom-iris.ko
44b950d9 with both kaanapali aliases; module diff vs #39 = iris only;
bundle boot.img 82219574 (96 MiB), versioned copy
out/bundles/boot-42-82219574.img (+ metadata). From now on every bundle
gets a versioned copy before the next build, since the build script
rewrites out/bundle and out/kernel-iceland. Iris module staged on the
tablet over Wi-Fi (usb0 unplugged while it charges). Next: owner plugs
usb0, `fastboot boot` the #42 bundle, flight-vp1 + the VP2/VP3 battery
(now expecting the encode round-trip and mp4mux to pass), then flash.

## 2026-11-02 — Audio outage in the GNOME session (no sound, "No Input Devices"): HiFi profile vanished from WirePlumber; restart recovered it

On the #41 RAM boot, about an hour after the login tone had played, Chrome
(YouTube) was silent and GNOME showed no input device. Findings over Wi-Fi:
Chrome's stream existed and was linked to the protected "Speakers" chain
(state active), but the Sinks and Sources lists were empty — the raw ALSA
sink and the mic source were gone while the device object (id 55, "OnePlus
Pad 4") persisted; `pw-play` into the chain failed with I/O error (its
output had nothing to link to); the speaker PCM was closed. PipeWire's
view of the card: active profile "off", and the enumeration listed ONLY
off and pro-audio — the UCM HiFi profile was missing. Kernel side clean:
no sound/DSP errors after the video tests, ADSP running, DSP route and the
8192 volume intact, no jack events (the Headset Jack switch reads 0).
UCM files unchanged since the 0.2.21 install (mtimes 16:07/16:29 PST),
owned by ubuntu-iceland-device; alsa-ucm-conf 1.2.15.3 also ships a
conf.d/kaanapali/Kaanapali-MTP.conf for the MTP board (harmless). The two
unattended-upgrade runs at 02:13 UTC upgraded only ffmpeg/imagemagick
libraries. pactl is not installed (pulseaudio-utils) — use wpctl/pw-dump.
Fix: `systemctl --user restart wireplumber` → profiles off/HiFi/pro-audio
again, active HiFi, raw sink + "Internal microphones" back, chain linked
to the raw sink, tone played (PCM RUNNING), Chrome's node running; owner:
"There it just started working", "Mic is back too". Trigger NOT
identified (WirePlumber had logged nothing). Open watch item: if it
recurs, run WirePlumber with WIREPLUMBER_DEBUG=3 and capture the ACP/UCM
lines around the loss; candidates are an ACP re-probe where UCM failed to
open, or a profile change requested through pipewire-pulse by the Sound
panel. Recovery line added to the runbook. Owner note: "not sure we are
at full volume" — compare chain loudness vs stock at the next audio pass
(the chain is tuned never louder than stock's measured loudness; GNOME's
slider caps at 100 % without over-amplification).

## 2026-11-02 — VP2/VP3 PASSED on kernel #42 (RAM boot): video decode AND encode

RAM boot of bundle 82219574 (0001–0036 + 0043–0055). Flight check at
7.4 s: iris node okay, driver bound, decoder/encoder nodes with all
formats, no SMMU faults on the video SIDs; the "no soundcards" in that
early snapshot was timing — at 46 s: card registered at 8.23 s, PDR
"Indication received from msm/adsp/audio_pd" at 2.79 s, 2 GPR services,
only 111b8000.tn deferred, Wi-Fi connected, GDM active, 0 failed units.
Battery: H.264 1080p30 302/302 frames in 0.38–0.43 s wall (0.08–0.12 s
user), two runs bit-identical with md5 bfd227becf56 — the same digest #41
produced, so the decoder is deterministic across the fix set; HEVC 302
frames in 0.31 s; VP9 302 in 0.34 s. Encode (High/4.1 constrained):
60 × 720p30 in 0.35 s, parsed caps now colorimetry=bt601 (0055 = Fedora
0292, the VUI fix), hardware decode-back 61 frames (60 + one flushed
duplicate at drain), software reference 60; 300 × 1080p30 encoded
straight into an MP4 (24.6 MB) in 1.02 s and decoded back by the hardware:
302 frames. Remaining red line — remuxing a SAVED raw Annex-B file through
h264parse ! mp4mux (flow -5) — is a GStreamer caps quirk on parsed raw
files, not the driver: the encoder → mp4mux path works. Zero firmware
system errors, zero SMMU video faults. Owner: "Green light!" → flashing
boot_b with the same file.

## 2026-11-02 — #42 FLASHED to boot_b: video decode/encode permanent

Owner flashed bundle 82219574 ("Writing 'boot_b' OKAY") and rebooted.
Lock-in at 10 s uptime: boot_b sha256 82219574… == the bundle; boot_a
1f11e2c6… (stock, untouched; recorded as the reference); qbootctl:
current slot _b, bootable, successful, service active; booted 7.3.0+ #42
from storage; iris node okay, qcom-iris bound, /dev/video0+1, H.264
1080p decode 302 frames in 0.43 s; 0 system errors, 0 SMMU video faults;
card registered; ADSP/CDSP running; touch present; GDM active; 0 failed
units; pd-mapper masked; fwupd absent. Flashed series = 0001–0036 +
0043–0055 (49 patches). #42 artifacts kept: out/bundles/boot-42-82219574
.img, qcom-iris-42-44b950d9.ko.zst, backups/iceland.dtb.42, and the
module manifest. Build #43 (stylus input: + 0037–0039, 52 patches) kicked.

## 2026-11-02 — Audio outage ROOT CAUSE: WirePlumber made a second card object from the compress node and the two fought over the device reservation. Fixed (0.2.23).

Recurred 6 min into the fresh #42 boot (profiles off/pro-audio only, no
nodes). With WIREPLUMBER_DEBUG=3,spa.alsa*:4,s-monitors-alsa*:5 the
sequence is explicit: alsa-udev emits "ACP/PCM device interface for card
hw:0" TWICE from the same sysfs path /devices/platform/sound/sound/card0
— `alsa_card.platform-sound` and `alsa_card.comprC0` (the AudioReach
card's compressed-audio node /dev/snd/comprC0D4, which PipeWire 1.6.2's
udev monitor treats as a card of its own); "Enabling the use of ACP" on
both; both then own org.freedesktop.ReserveDevice1.Audio0 →
`m-reserve-device: wp_reserve_device_own_name: assertion 'self->owner_id
== 0' failed` at every WirePlumber start (seen at 8.5 s on every boot and
after each restart), and on the restart capture: `ReserveDevice1.Audio0
busy (by :1.117)` followed by `acp_card_set_profile: activate profile:
off (0)` — the object that loses the reservation is switched to "off"
and loses its UCM profile. When that object is the real card, every sink
and source disappears mid-session: silent Chrome and "No Input Devices"
(the earlier greeter and unattended-upgrade theories are dismissed —
neither was present on the second occurrence). Fix: WirePlumber rule
`monitor.alsa.rules` matching `device.name = "~alsa_card.compr.*"` with
`device.disabled = true` (52-iceland-compress.conf). Verified live and
after the packaged install (ubuntu-iceland-device 0.2.23): one ALSA
device object, profiles off/HiFi/pro-audio with HiFi active, sinks 1 /
sources 1, chain the default, 0 reservation assertions, 0 busy lines,
tone plays. The debug drop-in was removed. Upstream item: PipeWire's
alsa-udev should not emit a card object for comprC* nodes (or should
key the reservation on the sysfs card); filed in docs/upstreaming.md.
Also noted: Ubuntu enables pipewire's filter-chain.service (a second
`pipewire -c filter-chain.conf` process) — harmless, not involved.

## 2026-11-02 — Readiness pass for #44 and the next phases

No cmd-db debugfs on this kernel, so the RPMh resources LS3B_E0/LS4B_E0
the charger's level shifters need cannot be proven before the #44 RAM
boot; the 17 vreg_l*b regulators of the PMH0101 are registered today,
and the flight's first check (no "could not find RPMh address", all
vreg_l*b still present) is the abort criterion — recovery is a
power-cycle to the flashed #42. Stylus flight prerequisites on the
tablet: pen = event4, touch module file nt36536_ts.ko.zst (loaded),
libinput-tools 1.31.1 + evtest installed. Build fragments: the script
concatenates kernel/config/*.fragment (staged/ is not matched) and
enforces every symbol (=m satisfied by =y) — promoting the charger set is
two `git mv`s. C5 idle gate closed: no suspend attempt in ~2 h on #41 nor
on #42 (0 "Suspending", suspend_stats 0/0, sleep targets masked).
Readiness board added to bringup-plan.md.

## 2026-11-02 — C5 gate items from the owner on #42

Owner: the panel blanked at the GDM login screen (greeter idle blank;
touch and login worked afterwards — a real-life repeat of T2 on the
greeter's own blank path); a short power press shows GNOME's power
dialog (logind ignore + gsd power-button-action interactive, 0.2.21/22);
corner taps land under the finger. With the idle gate closed earlier, the
C5 PASS list is complete except the 24 h soak on the real charger and the
clean-image build.

## 2026-11-02 — Radio identity: label values + a non-leaking fallback (0.2.24)

Owner asked for the stock addresses. Searched the factory capture: persist
/wlan holds only CNSS configs, /secnvm is empty, no /bluetooth;
part-devinfo is 4 KiB of zeros; nonmodemst1/2 are OPLUS "OEM~~OEM"
blobs (no readable EFS2 paths, no textual MACs); oplus_sec is signed
firmware; no "wlan_mac"/"bdaddr" strings anywhere. Android's BT address
on an unprovisioned unit lives in userdata, which our install replaced.
The owner has the MAC on the device label — the factory WLAN identity —
so that becomes /etc/iceland/wlan-mac (device-local, never committed).
Fallback for an absent file: SHA-256 over "iceland-radio-ids:<label>:" +
/etc/machine-id, first 6 bytes, locally-administered bit set — NOT the
SoC serial (an 8-hex serial behind a public recipe is recoverable from
the MAC in 2^32 guesses). 0.2.24 ships iceland-radio-ids (ensure/wlan/bt),
a .link file generator for ath12k_pci, iceland-bdaddr.service on
bluetooth.target with udev re-run on hci0 add, Depends bluez + iproute2.
The BT sequence is the one the Fedora port proved on this chip (power on
→ off → Set Public Address, retried) rewritten under BSD-3-Clause.

## 2026-11-02 — Radio identity applied (0.2.25): label MAC on Wi-Fi, own BT address

Owner photographed the label: one MAC (the WLAN identity; no BT address
printed, consistent with Android generating that one per install).
Written on the tablet only (/etc/iceland/wlan-mac, 0600 root; never in
the repo, the log or the commit). Bluetooth: /etc/iceland/bdaddr
generated once from /etc/machine-id with the locally-administered bit
(second nibble 2), programmed by the power on → off → Set Public Address
sequence on the second attempt; bluetoothd runs on it; /var/lib/bluetooth
holds the placeholder's dir and the new one. Two field fixes on the way:
(1) the WCN7860 binds as ath12k_wifi7_pci on Perpetua (not ath12k_pci) —
the .link now matches both; `udevadm test-builtin net_setup_link` confirms
"Config file /etc/systemd/network/20-iceland-wlan.link is applied";
(2) btmgmt blocks forever in epoll_wait when stdin is /dev/null (what a
systemd service gets) — reproduced; a pipe carrying a newline makes it
return at once, and this kernel's Bluetooth sysfs has no address
attribute, so every btmgmt call is now pipe-fed and capped at 15 s and
the address is read through it. Both units complete (success). Starting
iceland-radio-ids by hand applied the WLAN MAC live: Wi-Fi re-associated
on the label MAC, new DHCP lease (ubuntu-iceland.local resolves; use the
mDNS name rather than a fixed IP from now on). dpkg --audit clean.

## 2026-11-02 — Stock Bluetooth address recovered; auto-rotation and touch-to-wake answered

Bluetooth: the factory capture does hold the stock BD_ADDR after all —
not in persist (no bluetooth dir) but as a line the stock OS wrote into
the sdf LUN's log store when its HAL read the modem NV item ("Read
MODEM_NV_BD_ADDR" followed by six little-endian bytes, two copies), and
it sits next to the label's Wi-Fi MAC the way Qualcomm units are
provisioned. Found by the bounded strings hunt over every capture image
(still running while this was written; nothing else of interest so far).
Installed on the tablet only: /etc/iceland/bdaddr now carries it, the
machine-id-derived address kept beside it as bdaddr.derived;
iceland-bdaddr.service restarted and programmed it on its second attempt
as before; `btmgmt info` shows the controller on it. The value stays off
the repo and the logs; the docs that said "not recoverable" are
corrected. The derivation fallback in iceland-radio-ids stays for units
without a capture.

Auto-rotation (owner's report): not a desktop setting — orientation-lock
is off — but there is no accelerometer to follow: 0 IIO devices,
iio-sensor-proxy 3.8-1 (pulled in by the desktop task) exports nothing
(no SensorProxy on the system bus; it exits when it finds no sensor),
hexagonrpcd is not installed, while the hub itself is alive (the SSC QMI
service is on QRTR). Exactly phase S's gap; nothing to tune in GNOME.

Touch-to-wake (owner's report): from blank only the power key wakes
today, by design rather than by fault. 0008's panel follower runs
nvt_ts_suspend when the panel disables — host command 0x11 (deep
sleep), IRQ disabled, contacts released — and the driver has no gesture
code at all (no WAKEUP_GESTURE, KEY_WAKEUP or enable_irq_wake); the
touch node has no wakeup-source; wakeup_sources lists the PMIC power key
only. The Fedora queue has nothing either (their README's wake list:
power key, alarm, cover, keyboard, charger). In our favour: the touch IRQ
is GPIO 158 and 158 is in the kaanapali PDC wake map
(pinctrl-kaanapali.c), so an s2idle wake needs no pinctrl work; the touch
node declares no supplies and the driver makes no regulator calls (its
rails are not the panel's vddio/avdd/avee, which the panel driver drops
at unprepare — to be confirmed on glass); nvt_ts_resume re-downloads the
firmware, which is also how Novatek's vendor driver leaves gesture mode.
Rung W written into the plan: W1 keep-awake flight, W2 gesture mode
(0x13, KEY_WAKEUP), W3 s2idle wake source after C6.

## 2026-11-02 — #43 RAM boot: stylus capabilities PASS, pen silent → the controller's pen mode

#43 (52 patches) RAM-booted on the owner's `fastboot boot` (boot-43-
e9368756; only nt36536_ts.ko differs from #42, staged beforehand with the
#42 copy kept in /var/backups/iceland). Capability gate, all as designed:
pen BTN_TOOL_PEN/BTN_TOUCH/BTN_STYLUS/BTN_STYLUS2, DIRECT, X 0..33919 and
Y 0..23999 at 124 units/mm, pressure 0..16384, tilt ±60, distance; finger
axes at 124 too; udev tags the pen ID_INPUT_TABLET; libinput lists it as a
tablet of 274×194 mm; zero "missing tablet capabilities" lines. The ten
arm-smmu context faults at 0.245 s (SID 0x800, the bootloader's display
handoff) are the same ten on every #41/#42 boot — not a regression.

Then the pen itself: the owner used the Stylo Pro for 75 s and the kernel
saw ZERO pen events (finger device: 40 contacts in the same window). The
pen was charged on stock two days ago and had paired there with the
indicator light. Our driver only parses the pen packet (point_data[66]
format id, 0xFF = none) and sends nothing. OnePlus's vendor driver for this
SoC (OnePlusOSS android_kernel_modules_and_devicetree_oneplus_sm8850,
branch oneplus/sm8850_b_16.0_pad_3_pro, sparse clone under
/srv/ubuntu-iceland/ref/oplus-sm8850-modules — data, never built) shows
why: the touch firmware boots with pen scanning OFF and the stock driver
turns it on with the extended host command 0x7F — sub-command 0x10 plus,
for the pen generation this tablet declares (DT `pen_support_opp`), an
uplink-timing byte (1 screen on, 2 suspend); 0x12/0x13/0x15/0x18/0x19 for
the other pen generations; 0x11 off — and only when userspace reports the
pen as Bluetooth-connected (/proc/touchpanel/pencil_connect) and not on the
magnet. Written into our driver as nvt_pen_mode() after every firmware
download (resume path and the WDT recovery path) with a live module
parameter pen_type (1..6, 0 off; writing it re-sends), module-only rebuild
against the #43 tree (make O=... drivers/.../nt36536_ts.ko, 10 s),
swapped in live (modprobe -r/modprobe; #43 copy kept as .43): the
controller acknowledged "pen scanning on (0x10)" (dynamic debug on the
module shows NVT_LOG). Still zero pen events: a 120 s run stepping through
all six values with the owner using the pen the whole time (line-buffered
evtest; the earlier captures were block-buffered, so sparse output could
have been lost — not the case here, the finger stream flowed). So the
controller scans and the pen does not answer. Next suspect: the stock
userspace's Bluetooth-side synchronisation (the "pen uplink timing" the
stock kernel hands to userspace) — a multi-agent research run is writing
/srv/ubuntu-iceland/build/pen-protocol-work/report.md. Two side findings
for rung W: our nvt_ts_suspend builds the deep-sleep command (0x11) but
never writes it (no CTP_SPI_WRITE), so on blank the IC is left awake with
its IRQ disabled; and the stock driver has a PENDETECT wake gesture.

## 2026-11-02 — Audio outage #3 (RAM-booted #43): four chain modules not loaded; hardened (0.2.26)

Different from #1 (pd-mapper race) and #2 (compress card object): this
boot registered no sound card at all. devices_deferred held
`6ac0000.codec rx_macro: unable to get fsgen clock` and `sound
snd-sc8280xp: WCD Playback: codec dai not found`; the ADSP audio domain was
fine (PDR indication at 2.68 s, APM/PRM bound; the "CMD timeout for
[1001021]" line at 8.16 s also appears on the healthy #42 boot). Cause:
snd_soc_lpass_va_macro, snd_soc_lpass_tx_macro, snd_soc_lpass_wsa_macro
and soundwire_qcom were never loaded — udev had processed their devices
(USEC_INITIALIZED 1.69 s, right after the 1.53–1.68 s coldplug), the
modules exist, the aliases resolve by hand, the previous three boots loaded
them by themselves, and no udev/kmod error was logged. Trigger unknown
(a one-off coldplug miss; the depmod runs of the day happened before the
boot and after it). Recovery live: modprobe of the three macros (va binds,
rx's fsgen clock appears, rx/tx/wsa bind) then soundwire_qcom (both
controllers bind, the four WCD939x slaves enumerate, the card registers,
WirePlumber picks HiFi, Speakers/mic back) — 20 s, no reboot. Hardening in
ubuntu-iceland-device 0.2.26: /usr/lib/modules-load.d/iceland-audio.conf
lists the chain (qcom_pd_mapper, soundwire_qcom, the four macros, wcd939x
+ sdw, tfa9865, q6apm dai/lpass-dais, q6prm_clocks, sc8280xp) for
systemd-modules-load — deterministic, probe order still the kernel's —
and iceland-audio-check.service witnesses the card after boot (journal
tag iceland-audio-check: "present at N s", or a warning naming the
missing modules, a modprobe of them, and the outcome), so a recurrence
is counted, not just survived. Built; not yet installed — the tablet
dropped off Wi-Fi when the USB cable came out (no ARP entry for its MAC on
the subnet), so the install waits for the next connection.

## 2026-11-02 — Microphone level: the missing processed-microphone stage (0.2.26)

Owner: "mic levels seem low". Correct, by 14 dB, and known in principle
since the UCM was written: our HiFi.conf keeps the codec at stock's
register values (ADC1/ADC2 14, TX_DEC0/1 84 = 0 dB) because that is where
stock's echo canceller wants its input, and stock adds its ~14 dB recorder
gain later in the DSP. The Fedora port carries that later stage as three
PipeWire/WirePlumber drop-ins (60-iceland-mic-processing.conf: echo-cancel
with the WebRTC backend — gain control, noise suppression, high-pass,
echo reference = the default sink's monitor — into a hidden source;
61-iceland-mic-gain.conf: +14 dB inside a −1 dBFS look-ahead limiter after
the canceller, visible as "Internal microphones (voice processing)" at
priority 2000 = the default input; 63-iceland-mic-raw.conf: the raw
source renamed "(raw)", still selectable). We had never ported them: the
raw UCM source was the only input, at stock's codec level minus stock's
DSP gain. Ported into 0.2.26 as our own files (BSD-3-Clause, design and
values credited to the Fedora port; Ubuntu's libspa-0.2-modules ships the
WebRTC backend, swh-plugins the limiter — both already on the rootfs; the
dependency is now explicit). Gate when the tablet is back: both sources
listed, the processed one default, speech RMS ≈ −40 dBFS on it vs ≈ −54 on
the raw one (the Fedora port's numbers), echo test with the speakers
playing. Never above stock: the codec stays at ADC 14 / TX_DEC 84.

## 2026-11-02 — Crackle after the mic stage: two DSP-timed PCMs in one clock domain (0.2.27)

Owner: brief dropouts/crackle on the speakers, new since the mic change.
Quantified, not by ear: PipeWire logs one "resync" line per follower jump
and pw-top counts xruns. The user journal had 0 resyncs in the first
3015 s of the boot, then 210 between the 0.2.26 install and the fix (51 in
one 3-minute window) — every one of them `spa.alsa: hw:OnePlusPad4,0p:
follower avail/delay … target:736 thr:256, resync`: the SPEAKER sink
running as a follower. Cause: the owner had Sound settings open to
compare the two inputs, whose meter keeps the mic open; with a capture
device running, PipeWire picks the ALSA source as the graph driver
(WirePlumber gives sources priority.driver 1712, sinks 1000) and the sink
becomes a follower. Both PCMs are timed by the audio DSP independently
and carried the same default clock name, so the follower was never
rate-matched, only hard-resynced whenever its delay error passed the
threshold — a discontinuity, i.e. the crackle. The 0.2.26 echo reference
(the AEC taps the sink's monitor) makes the pairing structural whenever
anything records. Three runtime experiments, each measured with the raw
mic held open by pw-record while Chrome played: (1) capture node in its
own clock domain (`clock.name`) → the follower is resampled but still
resyncs (7 per 30 s); (2) + sink preferred as driver (`priority.driver
3000`) → the resyncs move to the capture side (`hw:OnePlusPad4,2c:
follower delay:1045 target:2176 thr:256 resample:1`, 16 per 36 s): the
capture PCM reports its delay in whole 40 ms periods (period 1920;
PipeWire treats it as a batch device, headroom 2176), so a follower's
error jumps by ~1100-1700 frames, far past a 256-frame threshold; a
smaller capture period was not accepted by the device; (3) + graph
quantum forced to 2048 → 0 resyncs in 34 s. Packaged as 0.2.27
(64-iceland-clocks.conf: clock.name + priority.driver;
64-iceland-clock.conf: default.clock.min-quantum 2048 = 42.7 ms minimum
latency); then a 60 s soak with BOTH the raw and the processed source
open during playback: 0 resyncs, 0 xrun lines, every node's error
counter 0. Owner: "rock solid". Output gain unchanged (protected sink
0.58, raw sink 1.00, vol_ctrl pinned at 8192); the louder impression is
the gaps gone. Side fix: the default input kept falling back to the raw
source after WirePlumber restarts — a saved choice in
~/.local/state/wireplumber/default-nodes pointed at it; cleared
(`wpctl clear-default`), the processed source wins by priority (2000 vs
1712) and is pinned with `wpctl set-default`.

## 2026-11-02 — Wi-Fi vanishing when idle: station power save was never off (0.2.27)

Twice tonight the tablet dropped off Wi-Fi within minutes of going idle
(no ARP entry for its MAC, mDNS gone, the owner re-connected from the
panel). `iw dev wlan0 get power_save` said ON although our NetworkManager
drop-in says `wifi.powersave = 2`: `NetworkManager --print-config` showed
the merged value 3, because Ubuntu ships /etc/NetworkManager/conf.d/
default-wifi-powersave-on.conf (= 3) and NM merges conf.d files in
lexical order across /usr/lib and /etc, so our 30-iceland-wifi.conf in
/usr/lib sorted before "default-…" and lost. (Our kernel pin's HEAD
commit is precisely the Perpetua change that makes station power save
reach the WCN7860 firmware, so the setting started to matter.) The second
drop's journal shows a WNM BSS-transition roam to another mesh node on a
DFS channel (5680 MHz) with "regulatory prevented using AP config,
downgraded" and ath12k's "Timeout while waiting for regulatory update";
the first drop logged nothing at all — the silent kind power save
produces. 0.2.27 moves the drop-in to /etc/NetworkManager/conf.d/
zz-iceland-wifi.conf (sorts last; conffile); after `systemctl reload
NetworkManager` and a re-activation the merged value is 2 and iw reports
power save off. The regulatory-timeout line and DFS roaming stay on the
C6/P watch list (ath12k fixes after the pin). The interface has been
wlan0, not wlp1s0, since 0.2.25: our .link sets the MAC without a
NamePolicy, so udev leaves the kernel name — harmless; scripts updated as
met.

## 2026-11-02 — Pen research (9-agent run): the Stylo Pro is an "OPP" pen that needs a Bluetooth-brokered handshake

Report: /srv/ubuntu-iceland/build/pen-protocol-work/report.md (570 lines; the
notes beside it hold stock log extracts with addresses and must never enter
the repo). Verified from OnePlus's vendor tree, the stock ramdisks and —
decisively — the stock OS's own logcat/kmsg store found in the capture's
sdf LUN and oplusreserve images: (1) the only pen-enable command on this
tablet is `0x7F 0x10 <1 screen-on | 2 suspend>` — our 0040 is exactly it,
and the five other sub-commands are unreachable (pen_support_opp
short-circuits the per-type switch), so the sweep's null result for them
was uninformative; (2) stock enables scanning only after userspace writes
the pencil type to /proc/touchpanel/pencil_connected, which the pen app
does once it has read the pen's firmware version over a bonded BLE link;
(3) 107–161 ms after the enable the controller emits a 20-byte "uplink
timing" frame (input id 30, function page 6) that the stock daemon
(touchDaemon, /dev/tp_misc ioctl) hands to the Bluetooth stack, which
writes it to the pen's GATT handle 0x0067 with write-with-response; (4)
the pen's replies (connection state, pen info "type 2", pressure) come
back over BLE and are written into the controller as `0x7F 0x40 <opcode>`
commands, which the stock kernel refuses until a fresh uplink frame has
been seen; (5) our driver does step one only: it skips the uplink frame as
an out-of-range touch slot, sends no 0x7F 0x40, has no bridge, and nothing
is bonded. Firmware parity: our blob is byte-identical to the firmware the
shipped stock DT carries and the stock log shows fw_ver 0x15 on every
captured boot — the readers' "stock runs a different FAE build" inference
was REFUTED by the verifiers; DT pen flags match and the live firmware
reports the stock 12×8 pen electrode geometry. Verifiers also refuted the
76-byte payload claim (it is 20 bytes here) and narrowed the downlink
gating. Ranked: H1 (pen transmits only after the BLE-delivered timing
table) leading; H2 (the controller's decoder is gated on the host-side SPI
acks alone — fixable without a radio) is the cheapest decisive test; H3
(pen asleep/bond-bound), H4 (charger-mode 0x53 never sent), H5 (no uplink
frame on our kernel), H6 (our adapter now carries the stock BT address
without the pen's bond key — the pen may directed-advertise to its old
bond and refuse a new one). Excluded by evidence: packet dropping in our
parser, IRQ edge, the panel-follower half state, the magnet state (screen
off only), firmware mismatch. Ladder A.3c written into the plan (N0–N6):
owner's-hand probes, a frame logger and a downlink-probe node (module
swaps), the MT5806 flight as proof of life and address source, a BlueZ
bond, then a small BSD-3-Clause bridge daemon; licensing: constants and
behaviour taken from GPL-2.0 vendor code as interface facts, never code.

## 2026-11-03 — #44 RAM boot: pen charger PASS; the Stylo Pro WRITES (OPP handshake brokered over Bluetooth)

#44 (boot-44-f97398b2; the kernel build script does not assemble the
bundle — build-boot-bundle.sh with INITRAMFS=initrd.img-7.3.0+.post-0.2.21
does; the first "#44" copy I made was #43's image and was deleted) RAM-booted
on the owner's `fastboot boot`. Charger gate in the planned order: PMH0101
level shifters vreg_ls3b/ls4b present and enabled, no RPMh complaint (the
abort criterion); pmic_glink and the RPMh regulator driver are built in, so
the hBoost client and the shifters come with the image and only the new
mt5806_pen_charger.ko needed staging (plus #44's nt36536_ts.ko); the driver
bound at 0-002b, firmware 0x20022, 7000 mV supply acknowledged; the pen
docked → "pen attached (id 3)" within a second, state charging, 7.96 V ×
0.11 A, the pen's BLE address delivered (root-only, never recorded);
tablet telemetry unchanged, no battmgr errors. Watch items: pen_soc stays
−1, and no 10 V step was logged (charging proceeds at ≈ 8 V).

Ladder A.3c on the same boot, as module swaps: N1 (0041): the controller
emitted the 20-byte uplink timing frame within a second of the enable,
type 0, payload 0b 14 78 35 31 0f 2f 0f aa 0f 2f 0f 05 1e 70 0f 2f 0f 0f 0c
— the same pattern the stock log shows. N2: every downlink command was
accepted (status byte back to 0x00; the controller re-emitted its frame
after the first ack) yet no pen packets — H2 refuted, the pen needs the
Bluetooth leg. N4: the pen advertises while docked as "OnePlus Stylo Pro",
public address, connectable ADV_IND every 16 s, Appearance Digital Pen,
Flags 0x04 only — no LE-discoverable bit, so BlueZ's plain discovery never
creates a device object (and the adapter's experimental ConnectDevice is
not exported on Ubuntu's bluetoothd); a discovery filter with the pen's
address as `pattern` makes BlueZ report it, and pair/trust/connect then
bonded it with LE Secure Connections — uhid "OnePlus Stylo Pro Mouse" and
"… Keyboard" appear, Battery 100 %, and the barrel button starts giving
haptic feedback (the pen knows it has a host). GATT: BlueZ names
characteristics by their declaration handle, one below the value handles
in the stock log — stock's 0x0067 is our char0066
(0783b03e-…-a304d2495cbb, write+notify), 0x003d is char003c
(18093046-2a69-11ec-…, the "2c 90 01 01 xx" status), 0x0048 is char0047
(180938ac, barrel button: 02 press / 03 release), Battery 0x0021 is
char0020; 6e400003 (Nordic UART TX) is the pen's text console ("chg evt
…", "sleep enter/exit", "enable/disable preload algorithm", "force sensor
5306 89", "mcu set timing 1"). N5: writing the controller's block to
char0066 (write-with-response) made the pen say "enable preload
algorithm"; with the acknowledgements at stock's values — cfg_id 1,
pen_info 2, con_sta 1, timing_ack 1, hopfrq_ack 1 — and the pen's
pressure stream (aa 01 01 02 <u16>, ~140 Hz on the same characteristic)
mirrored as `press 0/1`, the controller reported BTN_TOOL_PEN, BTN_TOUCH,
ABS_X … — the owner saw the cursor track the hovering pen. The daemon
(iceland-pen, python3 + BlueZ D-Bus + pyudev, /etc/iceland/pen.conf with
the UUIDs, service enabled) replays the block and the sequence on every
uplink frame and at start-up. Then the owner's "no clicks, taps or
buttons": the controller's pressure byte only steps 0/16/32 of 16384 (so
libinput never puts the tip down) and its button bits stay 0 — on this
pen pressure and buttons travel over Bluetooth. 0042 adds `pen_input` on
the SPI device ("pressure <n>" replaces the packet's pressure, "button
<1|2> <0|1>" sets a stylus button at once) and the daemon injects both.
Then three silent windows: the pen was on the charger, asleep ("sleep
enter"; charger present=1, state=full) — it applies the timing only when
awake ("mcu set timing" after "sleep exit"), so the daemon now replays the
handshake on the console's "sleep exit". Verification of taps/buttons via
libinput pending the owner's next pass with the pen in hand.

## 2026-11-03 — Pen suite closed out on #44; rung P started as #45

Taps and clicks: the owner reported a character on tap-down and another on
tap-up, and clicks without touching. Cause: the pen's Bluetooth pressure
lags the controller by tens of ms and can stay non-zero while hovering;
0042 first replaced the packet's pressure unconditionally, so the hover
flicker at lift looked like a fresh tip-down with pressure. 0042 now gates
the injected magnitude on the controller's own contact byte (contact = the
controller, magnitude = the pen); 14 taps → 14 tip-downs, pressure up to
15507, nothing while hovering. Owner: "working great". The pen's HID
"Mouse"/"Keyboard" uhid devices stay silent for taps and buttons — the
barrel button only arrives on the vendor channel 180938ac (02/03), now
injected as BTN_STYLUS; GNOME's default maps it to right click while
hovering. Daemon: pressure/button injection, replay on the pen's "sleep
exit" (it sleeps on the charger and when idle); shipped as device package
0.2.28 with /etc/iceland/pen.conf (the pen model's identifiers) as a
conffile and the unit enabled. GNOME's Graphics Tablets panel says "No
tablet detected" because libwacom cannot match the devices: bus 0x1c
(SPI, which libwacom does not know), vendor/product 0000, the pen device
parentless under /devices/virtual ("is a tablet but not supported by
libwacom"). 0063 (numbered 0043 when it was written; renumbered on 2026-11-03 because 0043 was already the first iris fix) gives both devices Novatek's vendor id 0x0603 / product
0x6536 and the pen its SPI parent; device package 0.2.29 ships
/etc/libwacom/oneplus-pad4.tablet (DeviceMatch i2c|0603|6536, integrated
display, @generic-no-eraser styli) and 74-iceland-pen.rules, which sets
ID_BUS=i2c on the two devices for matching only. The udev side is
installed; the ids arrive with #45's touch module (the build had not
reached drivers/input when the worktree was edited, so #45 carries 0063
although its patch count says 61). libinput also logs "Ignoring pressure
offset greater than 50%" when a tap begins without a hover frame — noise,
noted for N6.

Rung P: the pin moved to b7d639cfb282 (fetch-perpetua.sh default; the
build script takes the pinned checkout's HEAD, so the first #45 attempt
built the old pin and failed at the re-diffed 0031 — fetch-perpetua.sh
moves the checkout). Series at the #45 build: 61 patch files (62 with 0063, written after the build started) — the four re-diffs in place,
0020 dropped (AK1), 0041/0042 included. Flight plan and abort criteria in
the readiness board; scripts flight-charging.sh and svooc-session.sh.

## 2026-11-03 — #45 (rung P, pin b7d639cfb282) RAM-booted: 9 V PD on the first try; two boot races fixed in 0.2.29

`fastboot boot` failed three times ("Write to device failed … Protocol
error", then "Status read failed (No such device)"): the host log showed
the bootloader's USB device re-enumerating every few seconds (device
numbers 115→119 in a minute); after it settled the fourth attempt went
through. The tablet has one USB-C port, so the Anker PD/SuperVOOC supply
was plugged after the boot. Boot census: kernel #45, card at 9.0 s, all
five codec macros and both soundwire controllers bound, touch and pen
devices up, iris okay, lockup detectors on, 71 error lines (12 new clk
WARNINGs at 1.5 s: clk_core_unprepare/disable on display clocks, cosmetic
so far). AK1 verified: the middle amplifiers (now 3-0037/7-0037 — I2C bus
numbers changed with the pin) read 5f:00e0 76:d700, stock's playing state.

Sound was silent: WirePlumber listed only "off" and "pro-audio" for the
card, no sink, although `alsaucm -c OnePlus-Pad4 set _verb HiFi` ran
clean — the card completed at 8.24 s (USEC_INITIALIZED) and WirePlumber's
only pass over it logged at 8.28 s, and it never re-reads UCM for a card
it already has. A WirePlumber restart attached HiFi and the Speakers chain
relinked. 0.2.29: iceland-audio-check now checks the session for an ALSA
sink once the session is up and restarts WirePlumber once if none,
logging it. Pen: connected and bonded after the reboot, but the daemon had
resolved the GATT table before BlueZ finished service discovery ("not
resolved; cannot write 20 bytes") — it now waits for ServicesResolved;
after the fix the owner has movement, click and right click again.
Graphics Tablets panel: libwacom identifies a device from the udev
PRODUCT property and accepts only bus 0/3/5/0x18 (libwacom.c
get_bus_vid_pid), so our SPI bus 0x1c was rejected even with 0063's ids;
74-iceland-pen.rules now sets PRODUCT=18/603/6536/0 on the two devices and
`libwacom-list-local-devices` answers "OnePlus Pad 4".

Charging census (battery 99–100 %, Anker PD/SuperVOOC wall supply):
usb_type [PD_PPS], 8.94 V × 0.51 A, ICL 1.5 A, voltage_max 9 V,
current_max 5 A — the 9 V contract Perpetua's battmgr asks for is in
place (4.6 W only because the battery is full; the rate measurement waits
for a lower charge). Both SC8547D pumps bound (0-006a, 2-006a) and the
sc8547-svooc supply exists; its debugfs status: idle, 0 frames, model 00 —
the Anker never spoke VOOC, it is a PD PPS source to this firmware, so
SuperVOOC needs the OnePlus adapter. The PMK8850 Gen4 ADC exposes the six
thermistors as labelled IIO channels (batt_con 28.4, usb_con 29.8,
usb_temp_l 24.3, svooc_mos 28.7, subboard 27.9, usb_temp_r 24.6 °C); no
thermal zones for them, so the session script reads the channels. The
driver's probe defaults the mode to Fast (sc8547_svooc.c:1236) — written
back to Standard for now, to be set deliberately for the staged test.


## 2026-11-03 — #45 flashed to boot_b, lock-in PASS; SuperVOOC policy and the staged ladder (0.2.30)

`fastboot flash boot_b boot-45-3cfb46cf.img` OKAY, rebooted from storage:
kernel 7.3.0+ #45, boot_b sha 3cfb46cf verified, boot_a 1f11e2c6
untouched, slot _b bootable and successful, qbootctl active. Census: iris
okay (1080p H.264 decode, 302 frames), card at 9.22 s, every remoteproc
up, touch, GDM, pen daemon active (two handshake replays), pen connected,
libwacom "OnePlus Pad 4", 99 % on the Anker at PD_PPS 8.87 V × 1.00 A,
deferred only 111b8000.tn, 63 error lines. Three failed units: two were
the audio guard's own transient `wpctl status` units for the GDM greeter
("Failed to determine credentials for user 60578" — the greeter runs as a
dynamic user), the third systemd-networkd-wait-online (Wi-Fi is
NetworkManager's; known, harmless).

The WirePlumber race repeated on the flashed boot — card complete at
8.23 s, WirePlumber's pass at 8.25 s (two instances: greeter and owner),
no sink at 17.29 s, one restart, sink back — so it is a property of this
pin, and the 0.2.29 guard is the working net. The greeter check was a
false positive (its WirePlumber cannot take the card while the owner's
session holds it) and every guard line was in the journal twice (stdout
and logger). 0.2.30 limits the check to the login range (uid 1000–59999)
and logs through logger only; verified after install: one line each,
"session of ubuntu has its ALSA sink", no transient units.

SuperVOOC policy: the sc8547_svooc driver sets Fast at probe, so the
Standard written on #45's RAM boot was gone after the flash. 0.2.30 ships
75-iceland-charging.rules, which writes Standard on the supply's add
event (verified: `charge_types` reads "Fast [Standard]" after a trigger).
In Standard the driver never starts a session — svooc_start, svooc_check
and the retry path all test for Fast — and PD charging through battmgr is
untouched. The rule goes away once the staged validation has passed; the
owner wants Fast as the shipped default after that.

The staged ladder is set by the charge level, not by a knob: the driver
has no writable current limit. svooc_entry_ua() takes 2 A above 85 %, 3 A
from 56 to 85 %, 6.2 A (SVOOC_MAX_UA) at 55 % and below, then the minimum
with the thermal derate (pump die 60→70 °C, each thermistor soft→hard,
cell 38→44 °C with a 1.5 A floor, 2.5 A cap below 21 °C), the taper by
battery voltage (1.5 A from 4.46 V) and the 55 W budget. Admissible only
with health Good, capacity < 90 %, cell 15–44 °C, battery 3.3–4.4 V and
every thermistor under its soft limit; a session ends normally at 90 %.
The second pump joins when the main pump's input current passes 1.4 A.
The charger gate is unchanged: usb_type DCP or Apple-brick and VBUS
4.5–5.5 V, two seconds after the plug. So: stage 1 (2 A, about ten
minutes, self-terminating at 90 %) with the brick plugged at 86–89 %;
stage 2 (3 A, single pump) at 60–84 %; stage 3 (up to 6.2 A, Denial's
50–55 W envelope) at 55 % or below, cell cool.

Discharge for the stages: the idle desktop draws 0.8 A (43 % brightness),
which puts 50 % eight hours out; a four-core 70 % stress-ng load draws
3.4–3.9 A at the battery but warmed the cell from 27 to 36 °C within four
minutes, so the load runs under a thermostat (SIGSTOP above 36 °C,
SIGCONT below 33 °C) with stops at the target, on charger attach and at
40 °C (discharge-to-half.sh, device-local /tmp, first target 87 %).

Revised the same day: the helper now runs the backlight at maximum (2.7 A on its own, against the 0.8 A idle desktop) plus a small CPU load under the same cell-temperature thermostat.

Witness for the sessions: journald is persistent (33 boots kept), NMI and
soft-lockup detectors are on (hung_task 120 s, no panic), no pstore; the
tethered usb0 witness in the plan cannot exist with the brick in the only
port, so the witness is ssh over Wi-Fi plus the persistent journal and
the host-side session log.
## 2026-11-03 — Series housekeeping before the documentation checkpoint: input-identity patch renumbered 0043 → 0063; p-pinbump folded into the README

The pen/touch input-identity patch (vendor 0x0603 / product 0x6536, the pen's parent device, the libwacom match) was written as 0043 while #45 built, but 0043 was already the first infiniti iris fix (0043-media-iris-release-mvp-noc-low-power-request-vpu4x-infiniti.patch); it is now 0063-nt36536-input-device-identity.patch and the number 0020 (retired as AK1) is not reused, so the series is 0001–0063 less 0020 — 62 files, 61 of which #45 applied (0063 was compiled into #45's nt36536 module by hand after the build had started; the running module reverses the patch cleanly; it goes into the next build as a file). Every "0043" that means the input identity reads 0063 from here on; "0043–0055" in the video context is unchanged. kernel/patches/p-pinbump/ is gone — its four re-diffs (0028 carrying only the WRITE_DONE hunk, the READ_DONE half being upstream as 9ba37ef1db70; 0031 reduced to the &iris block after the head moved the CPU thermal overrides into a shared include; 0058 keeping Xiaomi's pmic-glink match data beside ours; 0061 keeping the SuperVOOC nodes the head added beside the pen charger's) were byte-identical to the series copies — and its notes are now a section of kernel/patches/README. The config fragments were re-merged against the head's devices/iceland/kernel.config: ADC5 Gen3/Gen4, CHARGER_SC8547, CHARGER_SC8547_SVOOC, oplus_svooc, and the NMI and soft lockup detectors with hung_task at 120 s. Still owed in rung P: the 9 V rate at a lower charge, the standard-charging regression (SDP/DCP/PD, OTG, connected boot, 500 mA fallback), the 24 h soak on #45 (running since the flash), the three SuperVOOC stages, then the formal checkpoint — this pass is an interim documentation checkpoint ordered by the owner.


## 2026-11-03 — Regression found by the checkpoint audit: the pen charger has no hBoost on #45 (0058 matches the old board compatible)

The audit's patch reader asked whether the pmic_glink hBoost auxiliary
device still appears on #45, because Perpetua 5ff346c547a7 (before the
b7d639cfb282 pin) renamed the board's pmic-glink compatible from
"oplus,kaanapali-pmic-glink" to "oneplus,kaanapali-pmic-glink" (generic
"qcom,kaanapali-pmic-glink" fallback kept) and the re-diffed 0058 still
keys the hBoost client on the old string. Read from the flashed tablet:
`/sys/bus/auxiliary/devices` lists pmic_glink.altmode.0, .power-supply.0
and .ucsi.0 — no pmic_glink.hboost.0 — and the pen charger, although bound
at 1-002b, reads state=off present=0 chip_id=0x0000 fw_version=0x0
tx_voltage_mv=0 (on #44, with the old pin, the gate had read firmware
0x20022 and the 7 V supply acknowledged). The MT5806 asks the firmware for
its boost through that auxiliary client and powers the coil from it, so pen
charging on the magnet edge is broken on #45 — the pen still writes (the
handshake is BLE + the touch controller) and still sleeps on the magnet,
which is why nothing looked wrong. pmic_glink is built in, so there is no
module swap for this: 0058 now matches "oneplus,kaanapali-pmic-glink" in
the series (the fix flies with build #46), hardware-status carries the
regression, and the #44 "pen charges" evidence stands for the old pin only.
Lesson for the pin-bump checklist: after a replay with `git am -3`, grep
every carried match table against the board file's compatibles at the new
pin — a clean apply says nothing about a renamed string.


## 2026-11-03 — Charging ladder on the Anker: 9 V rate PASS, connected boot PASS; the SuperVOOC policy did not survive a real boot (0.2.32/0.2.33)

With the tablet on the owner's Anker PD supply at 84 %: 8.80 V × 1.49 A =
13.1 W in, ≈ 9.6 W into the cell at 4.37 V, ICL 1.5 A — the 9 V contract
at the firmware's PD cap (stock limits a PD source to 13.5 W), rung P item
(a) PASS. The charger's PD identity cannot be read on this kernel: the
Type-C partner's identity attributes are empty and UCSI exposes no source
capabilities (the ucsi source psy reads 0), so whether the Anker is an
OPPO-licensed SUPERVOOC unit is not decidable from the tablet; the vendor
charger code says what stock does with any PD PPS source: adapter
authentication over PD (pdsvooc_id_adapter → oplus_pps_verify_adapter), full
power on success, otherwise the third-party PPS curve — on this unit at up to 55 W, the
PPS entry of its factory arbitration table (VOOC 80 / PPS 55 / PD 13 /
QC 13); the 33 W constant SUPPORT_THIRD_PPS_POWER applies only to a
retention path after repeated adapter-caused drops, and "33 W" from a
third-party brick is just a 3 A APDO at 11 V (corrected 2026-11-03 by the
PPS research synthesis, which read the vendor code and the factory device
tree) — PPS either way, never VOOC frames on D+/D-,
which is what the VOOC session driver speaks. The PPS direct-charge rung is
the path for this adapter; its research run is in progress.

Connected boot (rebooted with the Anker attached): the contract is up from
boot — PD_PPS 8.80 V × 1.49 A at the census, 85 %, Charging; card at
~9 s, the WirePlumber race netted by the guard again, pen daemon up and the
pen reconnected; 68 error lines. Three "failed to send synthetic uevent:
-11" lines for the battmgr supplies at 1.66 s are the coldplug trigger
hitting qcom_battmgr before its firmware service is up (its get_property
answers EAGAIN) — inferred from the timing, benign. Wi-Fi joined slowly on
this boot (ssh after 293 s; NetworkManager-wait-online failed), and dropped
for one second at 679 s with "Timeout while waiting for regulatory update"
on the reassociation — the known ath12k watch item, now with two data
points on #45.

The census also showed charge_types "[Fast] Standard": the 0.2.30 udev
rule had not applied at boot. udev's view: `udevadm test` matches the rule;
a hand-triggered add writes Standard; but on a real appearance of the
supply nothing happens. `udevadm monitor` during a module reload shows the
kernel emitting "change" and "remove" for power_supply/sc8547-svooc and
no "add" at all (the parent vooc-phy auxiliary device gets add/bind), so a
rule on ACTION=="add" can never see the supply on its own — reproduced 3/3
by reloading sc8547_svooc. The power-supply core is written to emit the
add with empty properties (use_cnt is raised after device_add() on purpose
and get_property's ENODEV is skipped), so where this add is lost is not
yet known — a kprobe on kobject_uevent_env for that kobject is the next
step before any report. Fix in the package: 0.2.32 added
iceland-charging-policy.service (waits for the supply after coldplug,
writes the policy, logs before/after); 0.2.33 makes the udev rule tag the
supply on add|change with SYSTEMD_WANTS instead of writing the attribute,
makes the unit idempotent, and gives it an opt-in flag
(/run/iceland/svooc-opt-in, set by svooc-session.sh before it writes Fast
and cleared on abort or "end") so a change event during a staged session
cannot end it. Verified: after each of three reloads the unit ran from the
change event and wrote Standard within four seconds; with the flag set it
left Fast alone; the install-time trigger ran it too. The boot-time path
is verified at the next boot (#46 RAM boot).


## 2026-11-03 — ath12k "Timeout while waiting for regulatory update": cause found, fixes carried (0064–0068), flight pending

The owner asked why the line keeps appearing. On kernel #45 the trace is
regular: every association is followed exactly 3 s later by the timeout
(5 per boot over 30 min, 12 on an earlier boot), the boot carries two
"Failed to set the requested Country regulatory setting" lines at 10.5 s,
and two of the day's reconnects ended in "Connection to AP
00:00:00:00:00:00 lost" 10–12 s after the association. The regulatory
domain itself is right: the phy is self-managed and runs the firmware's
US/FCC rules (the global "00" the `iw reg get` header shows is not what
the radio uses).

Mechanism, from the driver at the pin: on a station (re)start the driver
launches the firmware's 802.11d scan (mac.c ath12k_mac_11d_scan_start);
the country it proposes goes through cfg80211 to ath12k_reg_notifier,
which sends WMI set-current-country and queues ath12k_regd_update_work;
ath12k_regd_update() then waits up to ATH12K_REG_UPDATE_TIMEOUT_HZ (3 s)
on regd_update_completed. The firmware answers with a reg-chan-list event
whose status is not PASS (it keeps its own domain), and in
ath12k_reg_chan_list_event() the DROP/FALLBACK paths jump to mem_free
with pdev_idx still 255, so `ar` stays NULL and complete_all() is never
reached — the waiter runs out the full 3 s every time. This is Baochen
Qiang's "fix timeout while waiting for regulatory update on bring-up"
series (ath/ath-next for 7.4: f2576dc0f894 sets pdev_idx before
validation; af8d103b2b23, 04497f2a7721, 8ab8a5ee16b2 make the
registration-time country set skip an unchanged country, which is the
boot-time failure line), and the Fedora iceland queue carries it as
0139–0142; their 0143 (single-pdev frequency range) is already covered by
Perpetua 25c660d8bee0 in the pin. Carried here as 0064–0067, applying in
order on b7d639cfb282 (67-patch series check clean).

The drops are a second matter: the Fedora port's 0189 ("make the firmware
802.11d scan optional, off on this tablet") describes the same signature —
association completes, the first EAPOL never arrives, beacon loss after
7–9 s while the firmware scans all bands off-channel — and notes that the
vendor driver runs with g11dSupportEnabled=0; the scan only proposes
countries the firmware refuses anyway. Carried as 0068 (module parameter
enable_11d, default off), to fly on its own after 0064–0067.

Flight plan: ath12k is a module (ath12k.ko.zst + ath12k_wifi7), so both
changes fly as live module swaps on the running kernel with a detached,
self-healing script (unload, install, reload, wait 120 s for an address,
else restore the previous module) once the #46 build has released the
build tree; pass = no timeout after associations, no boot-time country
failure, and no "Connection to AP lost" over an afternoon; the modules
then ride the rootfs tree into the #46 boot.


## 2026-11-03 — Wi-Fi root cause: the firmware's 802.11d scan after every radio start swallows the 4-way handshake (and DHCP after roams)

The first flight of 0064–0067 (ath12k.ko swapped live over Wi-Fi) turned
into an outage and, with it, the evidence for the real problem. The new
module probed and associated within 9 s, but wlan0 had no address after
the swap script's 120 s window, so it restored the previous module — which
then needed four more minutes to get an address. Both modules behave the
same, so the timeline of this boot is the finding: every FIRST 4-way
handshake after the radio comes up fails 7.2 s after association —
11.1 → 18.3 s at boot, 199.3 → 206.5 s on NetworkManager's retry, 2695.2 →
2702.5 s and 2817.0 → 2824.4 s after the two module reloads, 3101 → 3108 s
after NetworkManager's restart — each time as "WPA: 4-Way Handshake failed
- pre-shared key may be incorrect", reason=4 locally generated,
CTRL-EVENT-SSID-TEMP-DISABLED (WRONG_KEY, 10 s), after which NetworkManager
marks the activation failed at +120 s and retries a minute later; the
second or third attempt, with the radio already up, succeeds. The two
mid-day drops have the same shape: CONNECTED at 273.4 s, dhcp "no lease"
at 280.5 s, disconnected at 285.3 s; CONNECTED at 669.1 s, "no lease" at
676.1 s, disconnected at 678.9 s — connected, then nothing gets through
for ~7 s, then beacon loss at ~12 s. The password is right (the same
network connects on the later attempt every time).

This is the signature the Fedora port's 0189 describes: with the 11d
offload service the driver starts a firmware 11d scan right after a host
scan whenever a station interface was (re)started, so the firmware scans
all bands off-channel while mac80211 associates and runs the 4-way
handshake — the first EAPOL never arrives, beacon loss follows after 7–9 s
— and the vendor driver of this tablet runs with g11dSupportEnabled=0. The
regulatory timeout (0064–0067) is the same scan's other symptom: the
country it proposes is refused by the firmware and the dropped reply left
the driver waiting 3 s. Carried as 0068 (enable_11d, default off); flown
as the second module swap together with 0064–0067, with the swap script's
window raised to 300 s and the handshake outcome logged.

Flight 2 (0064–0068 as one ath12k.ko, live swap at 3349 s): the radio
probed, the FIRST 4-way handshake completed (CONNECTED 8 s after the
reload, handshake failures 0) and wlan0 had its address 24 s after the
swap — against four to five minutes with the stock scan on; the probe was
followed by no "Failed to set the requested Country" line, and three
associations produced no "Timeout while waiting for regulatory update".
One "Connection to AP lost" still came 12 s after the first connect, then
a clean roam to another radio of the mesh — so that drop has a cause of
its own (watch item: it has always come 10–12 s after a fresh connect;
candidates are the mesh's client steering and a firmware channel-list
switch after the regd update). The swapped module (5419efdc) stays in the
rootfs tree and rides into the #46 boot; the previous one is under
/var/backups/iceland. Package policy note: enable_11d is a module
parameter, so a later Perpetua pin without 0068 will silently turn the
scan back on — the pin-bump checklist gets "grep for enable_11d".

Two forced reconnects with the driver's mac/reg debug on (enable_11d off):
each one scanned, associated, logged "connection done, update reg rules …
driver initiated regd update" at once (no wait) and had its DHCP lease
within 0.1 s of CONNECTED; no handshake failure, no "Connection to AP
lost" in the 50 s window, no regulatory timeout — the two timeouts of the
previous 20 minutes (3130 s, 3141 s) belong to the associations made with
the old module between the two swaps. The post-reload loss at 3369 s did
not reproduce; it stays a watch item.


## 2026-11-03 — #46 RAM boot: pen charger back (hBoost client matched), SDP typed, policy at boot, Wi-Fi join in 27 s — flash-ready

`fastboot boot boot-46-23711786.img` on the first try. Gate, the one
variable first: pmic_glink.hboost.0 exists; MT5806 at 1-002b reads
chip_id 0x5806, firmware 0x20022, "supply 7000 mV, transmitter looking for
a pen" at 5.6 s, "pen attached (id 3)" at 6.9 s, state charging at
7.975 V × 106 mA with the pen on the magnet edge — the #45 regression is
gone. Standard-charging regression, SDP: on the PC cable the firmware
types the source SDP with ICL 500 mA (5.10 V, no current at 98 %). The
charging policy unit wrote Standard at 2.71 s. Wi-Fi with the swapped
module (enable_11d off, 0064–0067) in the rootfs tree: activation
successful at 27.2 s, 0 handshake failures, 0 "Failed to set the requested
Country", 0 regulatory timeouts (the #45 connected boot had taken 293 s,
with one of each). Audio: the WirePlumber race netted by the guard as on
every boot of this pin; pen daemon up, pen connected, libwacom lists the
tablet; no failed units at all (NetworkManager-wait-online passes now that
the join is fast); 71 error lines; deferred only 111b8000.tn; boot_b
untouched (3cfb46cf). Flash of #46 next, then the module tree is already
the right one (zero differences from #45 apart from the swapped ath12k).


## 2026-11-03 — PD PPS research complete (plan revision 2); the firmware charger log is the witness; the A-series goes to implementation

The research run (six readers over stock's PPS session, the firmware
interface, Perpetua's drivers, mainline precedent, PD/PPS safety and the
factory configuration; synthesis; three adversarial reviews — safety,
feasibility, completeness — each "needs revision" with one blocking
objection; revision 2 with a review log) produced a 150 KB plan under
/srv/ubuntu-iceland/build/pps-work/ (research material, not committed; its
rung Q summary is in bringup-plan.md). The load-bearing facts: stock's
arbitration table for this unit lists PPS at 55 W (the "33 W" is a
retention constant, not a cap — the porting log's earlier sentence is
corrected in place); the firmware interface is two properties (29 mV /
30 mA, one pair per request), a read-buffer opcode for the seven source
PDOs, SET_PDO 5000 to leave, and three notifications Perpetua logs as
unknown; UCSI publishes nothing on this firmware; Denial's earlier PPS code
never ran and is not recoverable from any ref. The reviews changed the
design in three places that matter: the pump's first enable keeps stock's
coupling (the PD request's operating current is the hold current), every
request path is bounded at 10.0 V in battmgr itself with the session's cap
at 9.5 V (nothing above 8.94 V has ever been on this PMIC input), and the
PPS back-end needs its own run-time opt-in so Fast alone can never start it.

A0 is done: the Fedora port's pmic_pdcharger_ulog patches (0069/0070) make
Perpetua's driver match the SoCCP channel; built as a module from a new
config fragment and loaded by hand on #46, it streams the charger firmware's
own log as trace events — the PD policy engine's state machine (456 lines in
the first 15 s) and the firmware's charge-control dump (icl/fcc/fv). A
device-local bench script (pps-bench.sh, /usr/local/sbin on the tablet)
records the supplies, the six thermistors, both pump supplies, the svooc
status, the firmware log and the kernel log per second, with a dead-man
rule for the modes that will hold the input vote. The A1–A3 patches are
being written against the pin (one implementer, three reviewers); F1 on the
Anker — the APDO list — decides whether the rung is worth the rest.


## 2026-11-03 — #46 FLASHED to boot_b; lock-in PASS; the 0.2.33 policy verified on a connected boot with the Anker

`fastboot flash boot_b boot-46-23711786.img` OKAY; rebooted with the Anker
attached. Lock-in at 71 s: kernel 7.3.0+ #46, boot_b 23711786, boot_a
1f11e2c6 untouched, slot _b, qbootctl active. Pen charger: hboost client
present, MT5806 firmware 0x20022, charging at 7.99 V. The policy unit wrote
Standard at 2.78 s with the source typed PD_PPS at 1.5 A — the connected-boot
verification the PPS plan requires before any PPS-capable module. Wi-Fi
joined at 27.4 s with 0 handshake failures and 0 regulatory timeouts (the
0064–0068 ath12k module in the rootfs tree, now under the flashed kernel).
Audio sink present without a WirePlumber restart on this boot; iris video
nodes, pen daemon, pen connected, libwacom listing; no failed units; 63
error lines; deferred only 111b8000.tn. Rung P item (e) is done; the
rootfs module tree is unchanged apart from the swapped ath12k (0064–0068)
and the hand-loaded firmware-log module (0069/0070).


## 2026-11-03 — PPS A-series written (A1–A3), self-reviewed after the review agents ran out of credits; A1+A2 staged for flight F1

The implementation workflow wrote the three qcom_battmgr commits of the
plan against the pin (A1 14 lines: the 0x56/0x7f/0x91 notifications named;
A2 188 lines: the 0x10004 source-capability read from the charging work,
the 7 PDOs decoded with <linux/usb/pd.h>, the PPS APDO chosen by highest
voltage then current, one journal line per 0x79; A3 549 lines: the
tcpm-shaped programmable supply — ONLINE 2 with the input vote, VOLTAGE_MIN,
one 29/30 pair per request, the 10.0 V rejection, the −1 exit refused after
a failed 5 V exit, the hold surviving a firmware restart, bench debugfs for
PPS_Status and the charging work), each compiling as a module, checkpatch
clean, applying in order. Its three reviewers and the revision died on usage
credits, so the review was done by hand: A1 and A2 are as specified (the
reply is matched by opcode in the request path, the property only for
property opcodes, so the new case is reached; the read runs after the ramp;
length and fill size checked; both failure modes only log). A3 follows the
plan's ABI table; the setter's gate is the variant's own writeable check,
so the new writes are live; one hardening added — the 10.0 V rail inside
the request helper itself, so no caller can bypass the sysfs setter's
check. Decisions where the plan left room are in the research directory's
A-series-notes.md (D1–D28). Vehicle: modules from /run via battmgr-swap.sh
(sc8547_svooc off, battmgr off, insmod, svooc back; refused while a PD
contract is in force). Flight F1 flies A1+A2 only (read-only); A3 waits
for F1's PASS. The firmware-log witness and the device-local bench script
are in place (the first bench run taught that a pipeline's children
survive the kill and keep the trace pipe; the script now tracks readers by
PID).


## 2026-11-03 — Flight F1 PASS: the firmware hands Perpetua the PD source capabilities; the Anker offers PPS 5–11 V at 5 A

A1+A2 swapped in from /run on the flashed #46 (sc8547_svooc off, battmgr
off, insmod, svooc back; the policy unit wrote Standard on the way). The
first charging-work run, with the port empty, already logged the list the
firmware still held from the last contract; the replug produced the same
list on each of its three plug events: fixed 5000 mV 3000 mA, 9000 mV
3000 mA, 15000 mV 3000 mA, 20000 mV 2250 mA; PPS 5000–11000 mV 5000 mA,
5000–16000 mV 3000 mA, 4500–20000 mV 2250 mA (imax 0, vmax 0). So: the
read-buffer opcode is answered through Perpetua's pmic_glink client with
the 528-byte reply (Q18 yes); the Anker's usable APDO is 5–11 V at 5 A
(gate: min ≤ 5.5 V, max ≥ 9.2 V, ≥ 1.5 A — PASS with room), which makes the
full 55 W envelope reachable on this charger (the plan's "3 A APDO ≈ 27 W"
case does not apply); the UCSI source supply still reads 0; no "unknown
notification" and no Oplus-SVID line (0x56) — the Anker takes the
third-party path. Finding against the plan: the APDO selection rule
"highest maximum voltage, ties by current" chose 4.5–20 V at 2.25 A; a
charger that never asks above 10 V must prefer the highest current among
the APDOs covering 5.5–9.2 V. Corrected in A2 before the next swap (both
flight modules rebuilt; the series still applies in order, checkpatch
clean). Two small items: each plug event re-reads and re-logs the list
(three lines per plug; a one-line-per-change refinement is owed), and one
"failed to report current_now: -110" at the module's load — a single 1 s
timeout racing the probe, not repeated.


## 2026-11-03 — Flights F2, F3, F4 PASS: the firmware takes a host-programmed PPS contract, keeps it, and gives it back

A1–A3 (module 44c3fcdc, loaded from /run; the policy unit re-applied
Standard on the way) on the flashed #46, the Anker attached at the 9 V
contract, the bench in hold mode with the dead-man armed and the firmware
log tracing; the flight script ran on the tablet (every write logged with
its result, VBUS sampled every 0.5 s, abort on any write error, offline or
VBUS > 9.2 V, release only through the exit). Numbers:

- F2.1 `online` = 2 with the buck input at 1.5 A: refused (the vote gate).
  F2.2 ICL 0: the input went quiet at once (0.000 A, three samples at
  9.01 V). F2.3 `online` = 2: accepted; journal "PPS contract requested at
  5500 mV 1000 mA of 5000-11000 mV 5000 mA"; the firmware log shows "set
  pps volt[5500]" followed immediately by "PD Contract request: voltage=5500
  mV, Current=1000 mA, bPPS=1: PDO#4" and then "set pps curr[1000]" with no
  second request — the voltage write triggers the PD Request (Q23), and
  the firmware chose the 5–11 V / 5 A object itself. VBUS read 5.50 V at
  +0.5 s, then 5.00 V from +1.0 s to +3.0 s (watch item: the firmware's
  "ActiveVoltage" stayed 5500 while its attach path re-ran — five 0x57
  plug-in notifications in seven seconds — so either the source or the
  PMIC's reading sat at the APDO's floor; F5a compares the request with
  the pump's VAC ADC). F2.4 `voltage_now` = 6 000 000: VBUS 6.000 V at
  +0.5 s and steady (Q3: honoured straight from the 9 V contract with ICL
  0; Q4: the ack and the bus move inside 0.5 s). F2.5 `current_now` =
  1 500 000: voltage unchanged at 6.00 V. F2.6 `voltage_now` = 10 500 000:
  refused (the rail). F2.7 PPS_Status (property 28): 0x00000000 — answered
  but empty for this source (Q6: not usable). F2.8 UPower: "power supply:
  yes; online: yes" with `online` = 2 (Q28: no userspace issue). F2.9 the
  charging-work trigger (CHG_EN = 1 with ICL 0): the input stayed at 0.000 A
  (Q26: harmless).
- F3: 120 s with no write from the host — `online` 2 and VBUS 6.00 V
  throughout; the firmware log shows no further PD Request, so the firmware
  maintains the contract below its logged level (Q5: the contract survives;
  the ≤ 5 s re-request of C2 stays as insurance).
- F4.1 `online` = 1: "left the PPS contract for the fixed 5 V PDO"; the
  firmware requested 5000 mV / 3000 mA PDO#0; VBUS 5.00 V at +0.5 s (Q11:
  SET_PDO 5000 accepted from a live host-steered contract). F4.2 ICL −1:
  VBUS 8.92 V at +0.5 s, the ramp to 1.5 A over the next seconds, final
  8.89 V × 0.83 A at ICL 1.5 A — the 9 V contract back with no replug and
  no 500 mA fallback.
- Notifications: the firmware sent 0x57 five times around the entry and
  four times around the exit (Q7: the plug-in notification repeats on
  contract transitions — advisory, as the plan has it); no 0x56, 0x7f or
  0x91; the driver's charging work re-read the capabilities once.

A1–A3 enter the series as 0071–0073 (72 patch files; the 73-step series
check applies in order on the pin). Owed on the A-series before it is
offered: one capabilities line per change instead of per work run; the
2.5 s per-request timeout the plan allows is not needed (acks were fast).
The hardware is untouched: both pumps stayed off throughout, the
sc8547_svooc driver in Standard.

## 2026-11-03 — S0 hard-reset drill PASS: the power key held, slot and rootfs and journal intact, unattended boot in 76 s

The drill the C6 and Q plans both wanted before any flight that can
freeze the system: the owner unplugged the Anker and held the power key
on the idle desktop at 15:23. The previous boot's journal ends on
logind's "Power key pressed long." (its long-press action is "ignore", so
the OS did nothing; the PMIC's long-press reset did the rest) and is
intact to that line — journald is persistent. The tablet answered on
Wi-Fi 76 s later:

- same slot (_b active, boot_b = #46 boot-46-23711786), rootfs clean, no
  failed unit (systemd-networkd-wait-online fails on every boot of this
  image; pre-existing and cosmetic, NetworkManager owns the link);
- the charging policy wrote Standard at 2.79 s; the pen charger charging
  ("pen asks to stop at 100 %" at 357 s); the audio sink present;
- the A-series module loaded from /run was gone and the shipped #46
  qcom_battmgr back — the swap vehicle does not survive a reset, as the
  rails intend;
- Wi-Fi joined at 100 s with one handshake failure — not the 11d scan
  (enable_11d N, module 5419efdc, 0 regulatory timeouts); see the watch
  item entry below.

S0 is the predecessor of C2's F6 (the deliberate watchdog trip) and of
C6's F1; both are now unblocked on that count.

## 2026-11-03 — An unexplained reset at 15:40 under the discharge load: no log, no watchdog bite, no crash record

The post-S0 boot ran for 1043 s and died without a word. Context: the
discharge helper (backlight 4095, two stress-ng workers at 50 %, paused
by the cell thermostat since 15:27 at 36 °C), the owner's Chrome at
155 % CPU, load average 6.2, cell 35–36 °C, battery 97 → 90 %. The
timeline of that boot, monotonic seconds:

- 222–758: twelve "platform 3d37000.gmu: delay in fenced register write
  (0x8c1)"; 418: "[drm] Loaded GMU firmware v5.3.33" (a GPU restart
  mid-session); 651 and 779: two dpu "vblank timeout: 400000" / "wait
  for commit done returned -110" pairs. Nothing from the kernel after
  779.1 s.
- 1030.5: an ssh session from the host ran `nmcli dev wifi list --rescan
  yes` (the BSSID lookup for the Wi-Fi probe below; the same rescan had
  run twice earlier in the boot without incident). The command never
  returned.
- 1041.8: the last journal line (a pen notification; they come every
  2–3 s). No shutdown sequence, no panic text. The next kernel started
  at 15:41:40 by itself — a reset, not a power-off (a PMIC power-off
  needs a power-on trigger).

What was checked and what each witness can say on this device:

- pstore: CONFIG_PSTORE_RAM is on but the tree reserves no ramoops
  region, and the 10-30 finding stands (PS_HOLD re-initializes DDR):
  /sys/fs/pstore empty.
- kernel.panic is 0 (no `panic=` on the cmdline, which is only
  `rdinit=/rescue/mainline-init loglevel=7 log_buf_len=2M bootconfig`;
  ABL appends no androidboot words): a panic hangs this kernel, it does
  not reboot it.
- the APSS watchdog (qcom_wdt on watchdog@17600000, "qcom,apss-wdt-
  kaanapali"; no "sram" phandle, so its boot status is the WDT_STS
  expired bit): WDIOC_GETBOOTSTATUS = 0x0, no bite recorded. Read by
  opening /dev/watchdog0 with the magic close written first (an open
  starts the 30 s timer; a close without "V" would have let it bite).
  RuntimeWatchdogSec is 0 and nobody holds the device; after the read
  the watchdog core shows no keepalive timer (`watchdog_timer_expired`),
  so the dog is off for this boot — whether the bootloader had left it
  running before the read is not known. Trap: the eight
  `watchdog_timer_fn` hrtimers in /proc/timer_list are the soft-lockup
  detector's, one per CPU, not the dog's.
- the PMIC PON block (qcom,pmk8350-pon: PBS at 0x800 subtype 0x08, HLOS
  at 0x1300 subtype 0x09, read through the pmic-spmi regmap debugfs): a
  GEN3 PON, which Qualcomm's downstream driver documents as having no
  PON/POFF reason registers — the PBS bytes that would be reasons on
  GEN2 (0x8c6 = 0x7f, 0x8c8 = 0x40) are not. The stock DT's
  "restart_reason" is SDAM 0x7100 byte 0x48, a reboot mode the OS
  writes, not a cause record.
- the stock bootloader log (bootloader_log_mem, 64 KiB at 0x81ce4000,
  inside our aop-tme-uefi-merged reservation): a /dev/mem read of its
  first page fails with EFAULT; no further poking at firmware-owned
  memory on a Gunyah system.

So the boot has no reset-reason witness. Candidates, none proven: a
PMIC- or TrustZone-level reset (invisible to the OS here); a GPU/DPU
hang turning into a secure-side reset (the distress lines are the only
kernel-side abnormality of that boot); the Wi-Fi rescan 11 s before (the
only timing correlation; the identical rescans at 15:35 and 15:39 were
harmless). Measures: the stress discharge helper and the active Wi-Fi
probe stay off until the reset recurs or is explained; the boot census
reads the watchdog boot status and the previous boot's tail; the
kernel.panic choice (0 = hang for inspection, 10 = unattended reboot) is
an open decision for the C6 row. The discharge continues passively
(panel dimmed, no load); the Anker stays out while the battery sits in
the stage-1 window, and the brick goes in at 86–89 % — below that, the
Anker tops up to 87 % first.

## 2026-11-03 — Wi-Fi watch item sharpened: the losses belong to the mesh's 5680 MHz (channel 136, DFS) radio; probe written, on hold

With the 11d scan off and the regulatory series in, the post-S0 boot
still showed the two shapes of the watch item, and both on the same
radio. The mesh has three radios on this SSID: 2462 MHz (channel 11),
5240 MHz (channel 48) and 5680 MHz (channel 136, a DFS channel; its AP
config is "downgraded" by regulatory at every association). Timeline of
that boot, monotonic seconds:

- 10.30 associate with the 5680 MHz radio → 16.95 CTRL-EVENT-BEACON-LOSS
  → 17.58 disconnect (reason 4, locally generated) → "4-Way Handshake
  failed", WRONG_KEY, 10 s temp-disable; NetworkManager's retry only at
  84.4 s.
- 84.6 associate with the same radio → 84.69 CONNECTED (handshake fine
  this time) → 91.29 BEACON-LOSS → 96.70 "Connection to AP lost" (12 s
  after CONNECTED, the known shape).
- 97.3 associate with the 2462 MHz radio → 97.44 CONNECTED, clean; 107.6
  roam to the 5240 MHz radio, clean.
- The 15:41 boot associated with the 5240 MHz radio first: CONNECTED at
  11.03 s, no handshake failure, no regulatory timeout.

The firmware owns connection monitoring (ath12k sets CONNECTION_MONITOR),
so the BEACON-LOSS 6.6 s after association is its beacon-miss verdict:
on that radio the station hears no beacons from the moment it associates,
while unicast auth/assoc frames (and once the EAPOL frames) get through.
Candidates: the downgraded channel definition (the AP's 80 MHz block
132–144 against the self-managed US regd) leaving the firmware tuned
where the beacons are not; a firmware channel-list update after
association on a DFS channel; the mesh's own behaviour on that radio.
The probe is written (wifi-ch136-probe.sh, scratchpad): the connection
profile pinned to that radio's BSSID for one re-activation, ath12k debug
0x312 (WMI, MAC, MGMT, REG) on for the 75 s window, journal and `iw`
sampled every 2 s, the pin and the mask removed by a trap whatever
happens. Two launches failed before the probe ran (a BSSID grep without
the SSID caught a neighbour's 5680 MHz network; then the scan cache had
aged out), and the rescan of the third attempt coincided with the reset
above — the probe never started and the profile was never pinned
(verified on the new boot). It stays on hold until the reset is
understood; it costs one 15 s Wi-Fi drop when it runs, and the join must
not be attempted with the tablet unattended.

## 2026-11-03 — SuperVOOC stage 1 PASS: the OnePlus 80 W brick runs a 2 A pump session from 87 % to the driver's own 90 % end

The first SuperVOOC session of this port, on the shipped #46 kernel and
module (no flight module), package 0.2.33 (Standard at boot, the opt-in
flag). The Anker brought the battery from 85 to 87 % (16:08–16:11,
8.8 V × 1.5 A); the owner swapped to the brick (VCB8OAEH on its own
USB-A cable) at 16:13:30; the bench recorder ran in watch mode from
16:10 (firmware log, one line per second of the supplies, pumps and
thermistors); svooc-session.sh sampled every 2 s with its abort criteria,
detached as root; the end was the driver's.

- The firmware types the brick "BrickID" (POWER_SUPPLY_USB_TYPE_
  APPLE_BRICK_ID; its charger detection calls the partner
  SSDEV_PARTNER_SNK_USB_OCP) at 4.96 V and gives the buck an ICL of
  3 A: 4.96 V × 2.99 A = 14.8 W into the system, the battery at +1.5 A
  at 87 %. That is the "DCP with the brick" item of the standard-charging
  regression: without a session the brick is a 15 W 5 V source and the
  firmware charges from it. Type-C power_operation_mode read "default"
  at the plug and "1.5A" during the session.
- Two tooling faults before the session, both fixed in place: the
  preflight compared the sysfs type text with "APPLE_BRICK_ID" while
  sysfs prints "BrickID" (the driver's own gate uses the enum and was
  right); and the detached session's log redirect ran as the login user
  against the root-owned log directory, so the first start never
  happened. The go script (s1-go.sh: wait for a non-PD source, 3 s for
  the driver's gate, preflight, start) and svooc-session.sh carry the
  fixes.
- Fast written at 2028 s with the flag set. The policy unit fired on the
  supply's change events at 2029.2 s, 2030.2 s and again at the end
  (2578.5 s) and left Fast alone each time — the 0.2.33 design in anger.
  Kernel: "SuperVOOC adapter 24 at 2000 mA" at 2030.2 s — this brick
  reports model 0x24 (Denial's table lists 0x4B for 80 W); the entry
  ladder picked 2 A at 87 %.
- Session, 2030.2 → 2578.2 s ("SuperVOOC finished"), 548 s: VBUS
  8.91–9.04 V (twice the cell plus 0.1–0.2 V); the buck input 0.00 A
  throughout (the firmware's ICL stayed 3000 while its log shows
  icl_final 0 — the input suspended on the session's vote); both pumps
  on, the second "shared", each drawing about 1.0 A at the 9 V bus
  (the driver's 2 A is the adapter current, the sum of the two pump
  inputs; the 2:1 pumps deliver roughly twice that to the cell, less
  losses); the main pump's input ADC 0.73–1.04 A;
  battery 4.391 → 4.456 V at 1.33–2.58 A (gauge, mean 2.37 A); 88 % at
  +54 s, 89 % at +276 s, 90 % at the end; the taper took `applied` from
  2.0 to 1.5 A when the gauge reached 4.44 V (about +400 s); 11 791
  frames at 22.7 per second, 0 errors, worst reply 3.2 ms, rx 0x82,
  flags 0x07.
- Thermal: everything cooled during the session — connector 33.6 → 29.8,
  battery connector 34.2 → 30.4, pump MOS 34.2 → 30.2, board 31.8 →
  29.2 °C, cell 30 → 27 °C, pump dies 31.5 / 29.5 °C at +3 min. The
  Anker's 13 W buck phase before it had warmed the board to 34–35 °C: at
  2 A the pumps run cooler than the buck.
- Firmware log during the session: "oplus_get_vooc_online" once a
  second (the firmware asks the AP whether VOOC is on, which stock's AP
  driver tells it and Perpetua does not — harmless), the aggregator
  votes, "USB charger cable is connected"; no fault, no health change.
- After the end: the brick dropped VBUS for one second (the bench's
  per-second log: usb offline, 0.23 V, the battery discharging for that
  sample, then BrickID again at 5.12 V with the ICL ramping 2.5 → 3 A) —
  a VOOC adapter renegotiates by cutting the bus once the replies stop;
  pumps off, state idle, taper 1.5 A remembered, the buck back at 4.96 V ×
  2.99 A, the battery +1.6 A at 90 %; `svooc-session.sh 0 end` wrote
  Standard and cleared the flag; the brick stays a 15 W source until the
  owner unplugs it (it took the battery to 94 % by 16:49).
- Bench s1 (16:10–16:55, 21 579 firmware log lines): one "unknown
  notification: 0x7b" from battmgr, at the Anker's plug (1585 s), not
  during the brick session — a PD-attach code Perpetua does not name yet
  (A-series polish list).

Stage 2 (3 A, both pumps by the join rule) at 60–84 % and stage 3 (up to
6.2 A at ≤ 55 %, Denial's 50–55 W) follow with the same tooling, each
attended, the bench recording; then the Standard policy is dropped and
Fast ships. Logs: /var/log/iceland-pps/s1 on the tablet (session.log,
psy.log, fwraw.txt).

## 2026-11-03 — PD PPS B-series written and reviewed: the policy library with KUnit (0074), the adapter seam (0075), the suspend refusal (0076)

The implementation workflow (one implementer, three adversarial
reviewers, one revision; 291 tool uses over 100 minutes) produced the
three refactoring commits the plan's §6 asks for before any PPS code,
under /srv/ubuntu-iceland/build/pps-work/b-series (patches, the base and
per-commit snapshots of the six files, the notes with decisions D1–D22
and a review log, the KUnit configuration and run logs, the first
revision kept under old-rev1/).

- 0074 moves the adapter-independent arithmetic of sc8547_svooc.c into
  sc8547_direct_policy.c/.h as pure functions on plain integers (scale,
  thermal_ua, taper_ua, vbat_uv, admissible, entry_ua,
  regulate_target_ua, running_ok with the disagreement counter by
  pointer, second_join, second_shared), a hidden tristate selected by the
  driver as oplus_svooc is, and pins every number of plan §3.2 in
  sc8547_direct_policy_test.c: 15 cases, 192 expectation lines, both
  sides of every boundary — the 60→70 °C die line, each thermistor's
  soft→hard pair, the 38→44 °C cell line with the 1.5 A floor and the
  2.5 A cap below 21 °C, the taper 4.40/4.42/4.44/4.46 V → 4/3/2/1.5 A,
  the entry ladder by 55/85 %, the 55 W budget at 8.0/9.0/9.6 V and the
  over-power step, the 100 mA rounding, the running window referenced to
  the gauge voltage (a pump VBAT of 3.0 V under a gauge at 4.0 V does not
  move it), the +0.3 A slack, 3.3 A per pump, 60 W, the 250 mV
  disagreement twice, the 1.4 A join and the 0.5 A / 1 A sharing rule,
  the −EIO-then-−ERANGE order. No behaviour change: the bodies are the
  former static functions', diffed mechanically after renaming.
- 0075 introduces struct svooc_adapter_ops — setup, start, tick, busy,
  change (returning an errno), stop, restore — with the VOOC exchange as
  the first instance and four per-back-end fields: the quiet window
  (4.5–5.5 V), the restore condition (VBUS ≤ 5.5 V) and the pre-grant
  ceiling (5.5 V; the "no pump switches before enable" half stays
  unconditional, review item S-10). Every I2C write, mux operation,
  supply read, property write and message is in the base's order; the
  notes carry a block-by-block table with line numbers.
- 0076 adds the suspend refusal: −EBUSY while the session is in
  IDENTIFY..STOPPING. The first revision read the state and returned; the
  review showed the race — the driver's delayed work runs on
  system_highpri_wq, which is not freezable, and systemd does not use
  /sys/power/wakeup_count, so a start deferred 2 s after a plug could
  begin after the callback answered and the system would sleep with a
  session running. Now the callback sets an "asleep" mark under the lock,
  cancels the work synchronously, then reads the state; a session lifts
  the mark, re-queues the work and refuses; IDLE and DONE sleep with the
  mark held; resume lifts it and queues the work. Compile-only until
  suspend is exercisable here (C6).

Evidence: both modules build W=1 clean for arm64 (sc8547_svooc.ko
depends on sc8547_direct_policy); kernel-doc -none -Wall silent;
checkpatch --strict 0/2/1 (two inherited patterns, the MAINTAINERS
reminder), 0/0/0, 0/0/0; KUnit 19 of 19 on the host under UML
(tools/testing/kunit/kunit.py — the port's first KUnit use; 17 at the
0074 stage); `git am` of the three reproduces the stages and the tree
byte for byte; the full series (0001–0073 plus the three) applies in
order on the pin with `git apply --index` on a scratch worktree, and the
six files equal the implementer's tree. The reviews' two major findings
(an unlocked write to lock-protected state from the start-failure path in
the first 0075; the suspend race) were fixed before entry.

Second pass (41 agents, 39 minutes): five reviewers — 0074 equivalence,
0075 seam, 0076 PM, KUnit adequacy, upstream style — produced 36
findings, each handed to an adversarial verifier told to refute it. 18
survived: one major (the suspend race, already closed by revision 2), the
rest minors and nits — the cell 44 °C and die 70 °C hard stops living as
bare literals in both modules, the 54.5 W over-power reference unnamed,
the 60 W fault bracketed rather than pinned at the boundary, the second
pump's 3.3 A asserted on one side, the 250 mV rule's lower side and
re-tolerance unasserted, the PPS pre-grant and quiet numbers computed by
the test itself instead of living in the library, kernel-doc gaps, the
0075 message saying the setup failure leaves the state unchanged where the
code sets DONE, the 0076 message lending its GLINK rationale to the plan,
the PM callbacks named like the SUSPEND session state, one unevidenced
sentence in 0074 ("builds with the same thresholds in it"), and the
protocol-specific strings left in the shared stop path (C1's). 18 were
refuted, half of them because the reviewers had read the first revision's
snapshot while the implementation workflow's own revise stage rewrote the
stage directories under them — lesson: give reviewers a frozen copy.
Revision 3 applies the surviving items (a general-purpose agent, the
same scratch-repository method, every change behaviour-preserving) before
the three patches enter the series.

Decision on plan §11 rule 3 (the SuperVOOC PASS belongs to the module
that ships): the brick stages continue on the shipped #46 module, so Fast
can ship on #46 without waiting for the C-series; the refactored pair
(sc8547_direct_policy.ko, then sc8547_svooc.ko, both from one build —
modinfo depends and the two hashes checked by the gate script, since
CONFIG_MODVERSIONS is off) re-flies a 3 A session as the B-gate before any
bundle carries it. Config: CONFIG_SC8547_DIRECT_POLICY comes from the
driver's select (the build config already shows =m; neither it nor
OPLUS_SVOOC is listed in devices/iceland/kernel.config), so no fragment
change. Entered as 0074–0076 at 17:40 (commit e292799) after the
75-patch series applied in order on the pin and reproduced the
implementer's tree byte for byte; KUnit 19 of 19 on the final tree; the
renamed PM callbacks present in the built module.

## 2026-11-03 — SuperVOOC stage 2 PASS: 3 A adapter current from 84 % to the driver's 90 % end, both pumps, every stop criterion quiet

Same vehicle as stage 1 (shipped #46 module, 0.2.33, the brick on its
own cable, the bench recorder in watch mode, svooc-session.sh detached as
root through the go script, which waited for the source and ran the
preflight). The battery had been brought from 94 to 84 % by the passive
drain (panel at full brightness, GNOME idle dim and blank off, no CPU
load — 1 % per 5 min), so the board started warm (34–35 °C) and the cell
at 33 °C.

- Plug at 17:27:3x; the firmware typed the brick BrickID at 4.96 V / ICL
  3 A; the go script found the gate open at 17:27:52 and wrote Fast with
  the flag; the policy unit left the session alone at every change event
  (6372.5, 6373.5, 7482.4, 7482.7 s). Kernel: "SuperVOOC adapter 24 at
  3000 mA" at 6373.5 s — the entry ladder's 3 A for 56–85 %.
- Session 6373.5 → 7482.4 s ("SuperVOOC finished"), 1109 s: VBUS
  8.70–9.09 V, the buck input 0.00 A throughout; both pumps on and
  shared, 1.54 and 1.51 A at the 9.05 V bus mid-session (27.6 W from the
  brick), dies 37.5 and 36.0 °C; battery 4.301 → 4.465 V at 1.0–4.38 A
  (gauge, mean 2.98 A); 85 % at +54 s, 86 % +296 s, 87 % +462 s, 88 %
  +640 s, 89 % +850 s, 90 % at the end. The taper did the stepping, not
  the thermal derate: `applied` 3.0 → 2.0 A at +118 s (the pump-side
  VBAT, higher than the gauge's 4.378 V under 4 A, crossed the 4.44 V
  line) and → 1.5 A at +574 s (gauge 4.433 V); 23 817 frames at 22.7
  per second, 0 errors, worst reply 1.9 ms.
- Thermal, running: connector 28.6–36.9, battery connector 29.5–38.8,
  pump MOS 29.2–38.3, board 27.8–34.5 °C, cell 33 → 25 °C — the peaks in
  the first two minutes while the pumps carried 3 A, then everything
  cooled through the taper; the hottest point (the battery connector at
  38.8 °C) sits 21 °C under its 60 °C soft limit. No derate, no abort
  criterion of the script approached (connector/MOS 65, board 50, cell
  42 °C), health Good throughout.
- End: the brick's one-second VBUS drop and re-attach (the owner heard
  the charger sound), then 4.93 V × 2.99 A again; `end` wrote Standard
  and cleared the flag at 17:47:37; unplugged at 17:47:5x; the passive
  drain toward 55 % started itself at 17:47:59.
- Firmware log (bench s2): the same picture as stage 1 plus
  "vbus_collapse_status_rt_icl_status" lines (the collapse-flag property
  Perpetua polls, answered with an error-level log line) and
  "charger_detection_process_plugin CC attached" at the plug.

Two stages down, both ended by the driver at 90 %, both with every
thermistor far from its limit. Stage 3 (the 6.2 A entry at ≤ 55 %,
Denial's 50–55 W, the only stage where the 55 W budget and the pump dies
matter) follows at ≤ 55 % with a cool cell, attended, same tooling; then
the Standard policy is dropped so Fast ships on #46. Logs:
/var/log/iceland-pps/s2 on the tablet. The passive drain took the
battery from 90 to 55 % between 17:48 and 19:39 (panel at full
brightness; it also warmed the board and cell to 37 °C, so a 15 min rest
preceded the stage-3 call: cell 31 °C, board 32.7 °C at 19:45).

## 2026-11-03 — PD PPS C1 written and reviewed twice: the PD PPS back-end that lifts VBUS with the pumps off (0077, pending the series)

The implementation workflow (one implementer, four adversarial
reviewers — safety rails, kernel correctness, VOOC preservation,
style — and one revision; the first revision agent died on an API rate
limit and the step was resumed) produced commit C1 of the plan under
/srv/ubuntu-iceland/build/pps-work/c-series: one patch, 0077, "power:
supply: sc8547_svooc: add a PD PPS back-end that lifts VBUS with the
pumps off" (1733 lines changed across the six files of the B-series),
the notes (decisions D1–D20, the state machine with its workers and
lock holders, the debugfs table, the exit step by step, the KUnit table,
the VOOC preservation table, open points, the review log), the
device-local flight script pps-session.sh (BSD-3-Clause) and the
F5a/F5b/F5c flight sheet.

What it implements, against plan §4.3–§4.7 and §5.3:

- Kconfig CHARGER_SC8547_PPS, default n; the back-end is an #ifdef block
  with inert stubs, so the module built without it carries no PPS
  symbol or string (verified with llvm-nm and llvm-strings). The seam
  grew where the plan's five operations could not express the PPS exit:
  a release operation (the VOOC release is the moved shared code,
  statement for statement; the PPS one returns success only through the
  verified predicate, never on a timeout), a retry operation, the two
  protocol failure strings as fields, a "slow" flag telling the tick the
  back-end reads the supplies in its own worker.
- The IDLE gate reads the APDO through VOLTAGE_MIN/MAX/CURRENT_MAX
  (usable: min ≤ 5.5 V, max ≥ 9.2 V, current ≥ 1.5 A), with the shared
  admissibility, the 2 s plug rule, Fast, the protocols mask (debugfs,
  default vooc), no retained refusal and fewer than three attempts;
  SUSPEND through the shared handoff with the PPS quiet window (4.5–9.5
  V); ONLINE = 2 and the APDO re-read as an assertion; PPS_LIFT: RDO
  1 A, the request stepped by the library's lift function (2 V / 1 V /
  500 / 200 / 100 mV by distance, the negative step above the 100 mV
  window), target 2·VBAT_gauge + 150 mV (450 mV selectable), cap
  min(APDO max, 9.5 V), three overshoots or 10 s → -ETIMEDOUT; at the
  landing the pump's STATUS, PROTECTION and IBUS_OCP registers are read
  by the slow worker and logged; PPS_HOLD (C1's stand-in for the enable
  until C2): a bounded hold (default 60 s, at most 600 s), the keep-alive
  rewrite every 5 s, and the F5b sweep — a debugfs target the hold
  tracks in 200 mV steps every 5 s, bounded by the library's
  sweep-target function with the cap applied last.
- Every firmware round trip of a held contract runs in a slow worker:
  the request write first in its own lock section, then the supply
  reads (usb every 1 s, battery every 500 ms); the 50 ms tick does pump
  I2C and the thermistors only and applies the staleness rule (battery
  > 2 s, a write outstanding > 1.5 s → -ESTALE).
- Stop causes: the contract moved (> 300 mV under a settled request),
  lost (pump VBUS below 2·VBAT − 100 mV, below 4.5 V, the usb supply's
  online leaving 2), offline with a low bus, a failed write, staleness,
  the pre-grant form (pump VBUS ≤ request + 200 mV with the voltage
  being written included in the ceiling), the 10.2 V measured maximum
  on VAC or VBUS, the shared checks. The exit of §4.5 with its failure
  branch: pumps verified off, ONLINE 1, 100 ms polls for VBUS ≤ 5.5 V
  over 3 s, ONLINE 1 again and 3 s more, the release only through the
  predicate (online 0 or 1, VBUS ≤ 9.2 V, pumps not switching), battmgr's
  -EBUSY handled, otherwise the vote held with one error line and 5 V
  re-requested every 5 s; a pump that cannot be verified off gets the
  5 V request first and the vote is never released. The attempt counter
  and the retained refusal (H24) with the 2 s offline reset, independent
  of the mode.
- debugfs: protocols, delta_lift_uv, hold_ms, sweep_uv (writes above
  min(APDO max, 9.5 V) refused) and six "pps" status lines printed only
  when pps is in the mask or a PPS session runs — so a SuperVOOC status
  with the default mask is byte for byte the B-series'. MODEL_NAME reads
  "PD PPS" during a PPS session. Nothing new in sysfs.
- KUnit: 25 of 25 on the host (21 in the policy suite — six new cases:
  the APDO gate, the lift steps, the contract window, the staleness
  rule, the release predicate, the sweep target with the cap last; 305
  expectation lines). Both Kconfig builds for arm64 W=1 clean;
  checkpatch --strict 0/0/0; git am reproduces the snapshot byte for
  byte; the 76-patch series applies in order on the pin.

The first revision's four reviews found one blocker — the sweep target
was clamp(sweep, lift target, cap), and the kernel's clamp returns the
low bound when it exceeds the high one, so a lift target above the cap
would have asked for more than 9.5 V — and three majors (the pre-grant
ceiling excluded the voltage being written; the message asserted the
F2–F4 numbers without citing their record; message claims about which
worker does what), plus 23 minors (I2C under the lock at the landing,
the keep-alive re-opening the settle window, the H24 reset only in
Fast, -EOPNOTSUPP retained as a refusal, the flight script without a
trap, and others). Revision 2 took every one. The second, independent five-reviewer pass
with adversarial verification over a frozen copy (52 agents, 52 minutes)
found the rails intact — every write to the usb supply bounded, the
release only through the predicate, sc8547_enable unreachable, the
Kconfig and mask defaults as specified — and confirmed 44 of 47
findings: five majors, all in the flight tooling rather than the driver
(the preflight compared the bracketed sysfs type list with a bare word
and would always have refused — the same trap as the SuperVOOC script's
"BrickID"; the journal-witness abort scanned a window the sampler had
just consumed; the F5c replug census ran with Fast and the mask still in
force, so a replug would have started a second, unattended lift; the
held-vote recovery order in the sheet), 28 minors (among them the
`held` flag spent on transient retries so the stuck-pump crit could be
suppressed, -ENOTCONN unreachable in the hold, the slow worker's re-arm
delaying an immediate request by up to 500 ms, -EREMOTEIO from a read
retained as a refusal, the sweep floor following the live gauge, the
status's pps lines outliving the mask, four rail predicates living only
in the driver and unpinned, the landing's register reads bypassing the
pump driver's fault latch, message overstatements) and 11 nits.
Revision 3 takes them all, splits the back-end into its own file under
the bool (the ~980-line #ifdef block was the maintainers' objection)
and adds a small preceding patch giving the pump driver an accessor for
its latched status registers, so the series becomes 0077 (the accessor)
and 0078 (the back-end). The flights
F5a (the lift and hold), F5b (the sweep to 9.5 V, 60 s) and F5c (cable
pull) follow on the Anker as a three-module swap (the A-series battmgr
module and the C1 pair), attended, never the first session unattended.

## 2026-11-03 — SuperVOOC stage 3 ended by a silent reset of the tablet five minutes into a 46 W session: the second unexplained reset of the day

The passive drain brought the battery from 90 to 55 % (17:48–19:39),
a 15 min rest cooled the cell to 31 °C and the board to 32.7 °C, the
owner plugged the brick at 20:25:2x with the cell at 25 °C, and the go
script started the session at 20:25:28: "SuperVOOC adapter 24 at
6200 mA" — the entry ladder's top level for ≤ 55 %.

- The session, 20:25:28 → about 20:30:40: the regulation settled the
  request at 5.9–6.0 A under the 55 W budget (applied 6.1 → 6.0 → 5.9 A
  in the first minute); both pumps 2.60 and 2.53 A at the 8.9–9.1 V bus
  (46 W from the brick), dies 41.5 / 42.5 °C; the battery +9.9–10.0 A
  (gauge) at 4.29 → 4.35 V, 53 → 58 % in five minutes (the firmware's
  own log: 13.8 Ah learned capacity, time-to-full 6064 s); thermistors
  at the last on-disk sample (+268 s): connector 33.6, battery
  connector 43.3 (the warmest, rising 0.5 °C per 40 s and slowing),
  pump MOS 40.1, board 26.5 °C; the cell 23 °C by the gauge; health
  Good; 0 frame errors; the firmware's buck idle (ICL 3000 set, final
  0, usb_suspend 1); the firmware's log normal to its last line
  (20:30:30: state 2, JEITA zone 0, FCC 2500 / FV 4480 configured for
  the idle buck). Nothing within 17 °C of any limit.
- The last live reading, 20:30:36 (the on-disk logs end 20:29:5x — the
  reset took their last 40 s with the page cache): both pump inputs had
  fallen to 2.08 and 2.03 A with the request unchanged at 6.0 A, the
  battery current to +8.0 A, the dies to 38.5 °C, the battery connector
  to 41.6 °C — the first and only anomaly, 20 % less current from the
  brick within one 20 s interval. The tablet was gone by 20:30:50; the
  next kernel started at 20:31:24.
- Witnesses, as at 15:40: no kernel line for five minutes before (the
  last was the session's own start line and a Wi-Fi reassociation 0.2 s
  after it, "Connection to AP lost" on the channel-136 radio again), no
  shutdown, no panic text, the user-space journal flowing to 20:30:24;
  the APSS watchdog's boot status 0 (no bite); the PMIC PON bytes
  unchanged across the reset (static, as the downstream driver says of
  GEN3 — not a record). No reset-reason witness exists on this device.
- After the reset: the 0.2.33 policy wrote Standard at 2.68 s, the brick
  charges as a 5 V 3 A source (+1.6 A at 61 %), both pumps Good and off,
  the battery Good — the layered safety case held (the pumps' 5 s
  watchdog, the boot-time Standard). Wi-Fi joined only at 367 s with
  three handshake failures on the channel-136 radio (the watch item,
  now costing six minutes per boot).

What the two resets share: kernel #46 (the first build with the pen
charger's hBoost client alive — #45 ran 24 h without a reset, with the
pen charger dead; the pen was docked and at 100 % at both moments), a
long uptime under load (2.7 h, then 4.8 h), high battery current in
opposite directions (3–5 A out at 15:40 with the stress helper paused,
Chrome at 155 % and the panel at full brightness; 10 A in at 20:30), and
the silent signature with the watchdog not involved — which points at the
power path or the firmware side rather than at a kernel lockup (with
kernel.panic 0 a panic hangs, it does not reboot, and the APSS watchdog
was not armed). What differs: no charger at 15:40, the brick at 46 W at
20:30. Undetermined.

The owner's decision (20:48): the production level stays at 6.2 A; the
reset is to be root-caused, not charged around, as long as the battery
shows no damage — health Good, learned capacity 13 789 mAh unchanged,
both pumps Good, the firmware's JEITA zone 0 and HealthStatus 0, no
fault, protection or over-current line anywhere in its log.

Retry, 21:26:3x–21:31:17, with host-side witnesses (the firmware log and
the driver's status streamed to the host at one line per second, a sync
loop on the tablet, the pen off the magnet): the same entry ("adapter 24
at 6200 mA"), the same regulation (5.9–6.0 A under the 55 W budget, 2.60
+ 2.55 A into the pumps at 8.9–9.1 V, +8.6–10.0 A into the cell), the
same thermal picture (dies 44.5 / 45.5 °C, battery connector 45.3 °C and
flattening, MOS 43 °C, cell 28 °C), zero errors — and the same silent
reset at +4 min 45 s (the first run died at +5 min 10 s). This time the
streams run to the last second: every quantity steady, the firmware's
routine lines ("ncp_stby_db_log: chgr_stat=7", the heartbeat, the QBG
fifo) to within a second of death, nothing new in the last 30 s of either
run; the first run's 20 % input-current drop has no counterpart. The
tablet was back in the bootloader within about 5 s of the last line.

What is now established about the mechanism:

- Not the APSS watchdog: a fresh boot read before anything opened
  /dev/watchdog shows no keepalive in the watchdog core — the bootloader
  does not leave the APSS dog running here — and during both 46 W runs
  the dog was in any case stopped (my boot-status reads stop it). A
  kernel lockup on this unit freezes; it cannot reboot. Nor the PMIC's
  own watchdog: its S1/S2 timers and control bytes read zero.
- Not a kernel panic (kernel.panic 0 hangs), not a PMIC die
  over-temperature (none of the seven temp-alarm interrupts ever fired;
  the PMIC thermal zones report only the 37 °C "below stage 1" value and
  carry no ADC, so the PMIC die is otherwise invisible).
- Denial saw it first: Perpetua commit f4a65f20c7ab (2026-10-31) — "The
  OnePlus Pad 4 froze twice while charging over SuperVOOC: display and
  network stopped at once and the watchdog rebooted it minutes later,
  with nothing in the log" — and c617cde5d95a (2026-11-03, in our pin):
  three more freezes after multi-byte I2C transfers to the pumps, where
  "the lockup detector caught the I2C transfers to both pumps timing
  out, then the charger firmware, RPMh and two CPUs stopping within 8
  seconds"; single-register reads cured those. The cascade — the pumps'
  I2C controllers, then the SOCCP charger firmware, then RPMh, then the
  CPUs — is the SoC's power-management fabric failing together. On
  Denial's unit it ended in a freeze and a slow watchdog reboot; on this
  unit, with both HLOS-visible watchdogs off, the reset arrives within
  seconds, which fits the fabric's own reaction (an AOP/RPMh watchdog or
  a PMIC fault sequence) rather than anything the kernel does. Perpetua
  has no commit after our pin: upstream has not fixed it.
- Refuted along the way: the fuel gauge's ESR-pulse FIFO (its index sits
  at 7 with a 15-sample FIFO in every run, passing or failing); the pen
  charger's boost rail (the pen was off the magnet in the second run);
  the firmware timing out on its once-a-second "oplus_get_vooc_online"
  query alone (stages 1 and 2 ran 9 and 18 min with the same line).
- What the stock host does for the firmware during an AP-VOOC session
  that our driver does not (vendor oplus_ap_voocphy.c via chglib → the
  ADSP backend): it disables the charger (CHG_EN 0, property 70) as well
  as suspending the input, and it forces the input OVP setting
  (OPLUS_USB_SET_OVP_FORCED, 132, "is VOOC! call ovp forced on") for the
  session; it also pins CPU frequencies (voocphy_req_freq 1.78 / 2.44
  GHz). Our driver votes ICL 0 only; battmgr's charging work re-asserts
  CHG_EN 1 on every change event, so the firmware runs its charger state
  machine enabled with the input suspended for the whole session
  ("usb_suspend: 1, chg_enable: 1" in its log). The Pad 4's stock DT:
  AP_DUAL_CP_VOOCPHY, soccp_support, voocphy_current_default 6.1 A,
  voocphy_cp_max_ibus 5.3 A, voocphy_ibat_over_current 13.6 A.

Experiment ladder (one variable each, the production level kept at 6.2 A,
the host witnesses plus the panel as a text console so a lockup backtrace
would be visible and photographable):

- A: deep cpuidle states off and the stock frequency floors for the
  session (runA-prep.sh, runtime only) — tests the RPMh/PSCI cluster
  power-down path of the cascade. Survival past 10 min implicates it and
  points at a PM QoS hold in the driver as the production fix.
- B: the stock host's two writes mirrored by hand through a flight battmgr
  module with a bench knob (debugfs oplus_set "<property> <value>";
  out/bundles/qcom_battmgr-46-a1a2a3v2-oplusset-0ca0a4a0.ko; the PPS,
  PDO and input-limit properties refused there): CHG_EN 0 after the
  pumps start, OVP_FORCED 1, both undone at the end — tests the
  firmware-behaviour hypothesis.
- C: 4.5 A (36 W) to 10 min — power/time scaling of the trigger.
- D: a ramoops region in our dtb (candidate node saved) and a
  survivability test with sysrq-c under kernel.panic=10, so any kernel
  witness survives a warm reset; if DDR is kept, hardlockup_panic=1 and
  the CSD debug write their backtraces into it.
- Each run with the pump interrupt counters, CPU frequencies and the
  thermal zones streamed too (host-witness.sh, three streams).

Logs: /var/log/iceland-pps/s3 and s3b on the tablet; the host streams
and the first run's copies under the session scratchpad (witness-s3b,
s3).

Overnight, unattended (2026-11-03 23:46 → 2026-11-04 01:21): the 15:40
shape reproduced as far as it can be without the owner's Chrome — the
panel at full brightness and two CPU workers at 50 % under the cell
thermostat, no charger, from 61 to 45 % — ran 95 minutes with the uptime
continuous, the cell at 30–32 °C and the CPU dies to 60 °C: no reset.
The no-charger reset does not follow from display-plus-CPU load alone;
it stays a separate open item (its moment also carried a Wi-Fi rescan and
Chrome at 155 % CPU). The host witness streams lost their ssh sessions
partway through this long run (the tablet-side uptime poll every minute
was the witness that held); they now reconnect by themselves.

## 2026-11-04 — The SuperVOOC resets root-caused: the brick steps its output at +5:00, the CPUs were free to power down, stock holds a latency QoS; patch 0077 written and staged

Runs A and A2 of the experiment ladder, both with every cpuidle state
above WFI disabled through sysfs and the stock frequency floors
(runA-prep.sh), both on the OEM brick, the panel as a text console, the
host witnesses streaming (fw, status, system; A2 also the new PHY
stream):

- Run A (08:05:08 → 08:31:50, ended by hand at 53 %): started at 32 %
  with the cell at 21.0 °C. No reset in 26 min 42 s. The brick delivered
  its 5.1 A ceiling from a 5.0 A request, then dropped to 4.1 A at
  08:10:08 and to 3.07 A at 08:21:06 with the request unchanged at
  6.2 A; it was ~80 °F to the touch when unplugged. The request ramp
  restarted from 2.5 A three times (08:05:52, 08:06:52, 08:08:13):
  the policy caps the current at 2.5 A below 21.0 °C and the gauge
  reported 20.0 and 21.0 °C in turn — no hysteresis on the cold cap.
  One `qcom-spmi-adc5-gen3 ... Invalid data:0x8000` at 08:16:50 (the
  PMIC ADC behind the four charging thermistors; a sysfs reader's,
  since the driver would have ended the session on a failed read; the
  only occurrence in seven journaled boots). A Wi-Fi drop 08:15:28–46;
  the tablet unaffected.
- Run A2 (08:48:53 → 09:05:37, ended by hand at 68 %): started at 53 %
  with the cell at 26 °C, the fatal runs' conditions: 6.2 A asked from
  the first frame, the brick at 5.1–5.2 A and 8.8–9.0 V (46 W), the
  battery at 9.4 A and 4.3 V, the battery connector to 46 °C. No reset
  in 16 min 44 s. The brick stepped 5.1 → 4.1 A at 08:53:56.6 and
  4.1 → 3.0 A at 09:04:56. A Wi-Fi drop 08:52:20–56; same boot.

What the I2C-level trace of A2 shows (a private ftrace instance with
the i2c events of bus 0 address 0x6a: every transfer with its bytes;
decoded by phy-decode.py; 20,897 adapter frames, none with an error
flag):

- The adapter asks GET_VBAT every 47 ms, GET_CURRENT whenever we answer
  a GET_VBAT with the change code, VBUS_OK only while adjusting its
  voltage at the start (seven polls: low, high ×5, normal, then the
  pump enable), and nothing else after the identification. Our
  battery curve goes up in stock's wire order (4664 mV, 1.1 A, 4664 mV,
  2.6 A, 3414 mV, 7.3 A).
- The brick's first step comes 301 s after it granted fast charge
  (pump enable 08:48:55.45, step 08:53:56.6) and the second 660 s
  later; run A's came at +300 s and +16 min too. In the frames before
  the step our GET_VBAT replies are steady (codes 0x45/0x46, 4.09–4.10
  V); no command, no missed reply, no gap. The adapter steps on its own
  clock. The bus falls 9.03 → 8.67 V within one frame, the battery
  current 9.4 → 7.3 A.
- The two fatal runs died at +5:00 and +4:46 after their starts, with
  the brick at 5.1 A: the same event. Runs A and A2 crossed it at the
  same power with the CPUs held out of deep idle and lived.

Why the brick steps: in stock's adapter table (oplus_chg_vooc.c:492,
`{ 0x24, 0x27, 30, 55, AC, SVOOC }`) model 0x24 — this brick — is a
55 W-class adapter, 5 A. We ask 5.9–6.2 A (the policy's 55 W budget
over the bus voltage); the brick sits in current limit at 5.1–5.2 A
from the first second and lowers its output one level after five
minutes of it, again at sixteen. Stock bounds its request by the class,
so stock never sees the step. Not thermal (the brick at ~80 °F); not the
uploaded curve.

Why the tablet died: the vendor AP VOOC PHY driver holds
`cpu_latency_qos` 0 for the whole fast-charge session — taken at the
start and before every PHY register access (`oplus_voocphy_pm_qos_update
(400)`, which on kernels since 5.10 becomes
`cpu_latency_qos_add_request(&req, 0)`), released at the end — and
floors the CPU frequencies (voocphy_req_freq 1785600/2438400) in 15 s
windows around the start and every current change. Denial's driver has
neither. The adapter's step is a VBUS transient under 9 A with the
pumps' interrupts and I2C transfers behind it, into a cluster free to
have powered down; Denial's lockup trace for the same freezes (I2C
transfers to both pumps timing out, then the charger firmware, RPMh and
two CPUs stopping within 8 s) is that cascade. The reset at 15:40 with
no charger stays a separate item.

Patch 0077 (sc8547-svooc: keep the CPUs out of deep idle during a
session): `cpu_latency_qos_add_request(&sv->latency, 0)` when the
session enters IDENTIFY, after the wakeup source; removed in
svooc_restore() after the buck input is back and in the cleanup path.
The frequency floors are left out: the reply took at most 1.8 ms from
interrupt to TX write without them. checkpatch 0/0/0. Built as a
module against the series state (the build tree's power-supply
directory restored from a scratch worktree with 0001–0076 applied; the
C1 revision-3 work-in-progress kept under pps-work/c-series/wip-rev3):
out/bundles/sc8547_svooc-46-d1-cpuqos-ec1f3bae.ko with the policy
library out/bundles/sc8547_direct_policy-46-b3-d7d5cb47.ko (new module
since 0074; the tablet runs #46's monolithic driver). Both on the
tablet under /run with a sha256 manifest and d1-flight-swap.sh. The
PD PPS back-end that was to be 0077 takes the next free number when it
enters.

Protocol defects the trace exposed, ours, for the follow-up patches:

- The request flaps 6.0 ↔ 6.1 A every 1–4 s (435 GET_CURRENT exchanges
  in A2's 16.7 min): the running target's power term
  `55 W / vbus − 0.1 A` rounds to 6.0 or 6.1 as the bus jitters around
  8.87 V; no hysteresis. The fatal runs bounced 5.9–6.1 the same way.
  The cold cap (2.5 A below 21.0 °C) has none either (run A's three
  restarts). Stock derates with 1 °C hysteresis and changes current
  only when its vote changes.
- No adapter-class cap: stock's sid power (55 W here) bounds the
  request; ours asks the ladder's 6.2 A of a 5 A adapter. The cap is
  conformance, not a pullback: the fatal runs and A2 already ran at
  this brick's maximum.
- An unknown adapter command ends our session (-EOPNOTSUPP); stock
  counts it (rcv_date_err_num) and replies. None arrived in these runs.
- Equivalent to stock, checked: the GET_BATT_VOL formula (bus/2 −
  (vout − gauge)/4 − 75 mΩ × both pumps' input current), the VBUS_OK
  thresholds (100/200 mV; `vbus_adjust_new_method` is not set for
  iceland), the AP_STATUS reply (empty), the curve.

Next: the D1 flight — the module pair in, cpuidle back to the governor,
the same 46 W session from ≤ 55 % through the +5:00 step; survival is
the fix confirmed under its trigger. Then 0078 (adapter class cap),
hysteresis, the unknown-command reply; then the staged validation
resumes on the patched driver. The optional control (the shipped module,
cpuidle normal, expecting a reset at +5:00) is the owner's call; stock's
code and two survivals make it confirmatory rather than necessary.

Tools added: /usr/local/sbin/phy-trace.sh (the private ftrace instance
"phy"; regmap events do not carry the bytes of the driver's bulk frame
transfers, the i2c events do), host-witness.sh's fourth stream phy.txt,
phy-decode.py (frames → commands, replies, flags; --all adds the pump's
ADC and STATUS reads), follow.sh (session follower with a boot census
on a reset), d1-flight-swap.sh. A stale `cat trace_pipe` from a dropped
ssh holds an instance busy (EBUSY) until killed by an fd scan.

## 2026-11-04 — Flight D1 PASS: patch 0077 crosses the adapter's +300 s step with cpuidle in the governor's hands; the conformance review's six fixes written (0078–0083)

Flight D1 (sheet: build/pps-work/d-series/flight-sheet-D1.md). Vehicle:
#46 with the module pair swapped in from /run (sc8547_direct_policy
d7d5cb47 + sc8547_svooc-d1-cpuqos ec1f3bae = the series state plus
0077); cpuidle and the frequency floors back to the governor
(runA-prep.sh restore: state1 disable flags 0, min 384000/768000); the
one variable against runs A and A2 is that nothing but the driver's own
`cpu_latency_qos` request holds the CPUs out of cpu-sleep. Drain to
54 % (discharge-to-half.sh, twice: its 40 °C cell watchdog ended the
first run at 56 %), cell 32 °C at the plug, brick in at 10:13:40,
session running at 10:13:45 (uptime 8177 s, same boot since 07:57:28).
The 6.2 A request kept on purpose so the brick's step still fires.

- +300 s: the brick stepped 5.12 → 4.09 A at 10:18:45 (bus 8.88 →
  8.64 V), the moment that reset the two fatal runs. No reset. The
  system stream's deep-idle sum (cpuidle state1 usage over all CPUs)
  read 3,042,858 at 10:13:53 and 3,042,858 at every sample through
  10:19:17, after climbing ~1,500 per 12 s before the session: the
  hold is in effect, from the driver alone. 1,206 frames in the window,
  0 with an error flag; 20 ms-class replies. Battery 9.2 A at 4.29 V
  before the step, 6.9 A after; battery connector 49.7 °C at +4:40 (soft
  limit 60), cell 30–32 °C.
- The session continues to the +16:00 step and is then ended by hand
  for the drain before D2.

0077 enters the series (kernel/patches/0077, checkpatch 0/0/0; the
commit message corrected per the review: stock's per-change frequency
window is 100 ms, its start window 15 s). The number had been reserved
for the PD PPS back-end on 11-03; that pair takes 0084/0085.

The conformance review (six reviewer agents over frozen copies, the
fan-out stopped for cost at 13 of the verdicts, the rest verified by
hand: build/pps-work/proto-review/conformance-ledger.md) found 16
differences that matter; its patch plan is written, one patch each,
under build/pps-work/d-series (patches/, hdr-d*.txt, stage-d*/), all
checkpatch 0/0/0, W=1 clean on arm64, kernel-doc silent, KUnit 23/23
under UML, the 82-patch series applying in order on the pin:

- 0078 bound the request by the adapter's power class: the protocol
  library carries stock's adapter identity table (SVOOC rows: 0x24–0x27
  = 55 W, 0x2c–0x2e 67 W, 0x4b–0x4e 80 W, …), the policy library the
  class current (rating over 11 V in 100 mA steps: 5.0 A for this
  brick, 6.0 A for 67 W, the board's 6.2 A from 80 W up; the board's
  maximum for an unknown model); applied to the limit and the taper when
  the adapter is granted. Flight D2 asks whether the +300 s step
  disappears at 5.0 A.
- 0079 hysteresis on the readings' caps: a 150 mA deadband where the
  thermal allowance or the 55 W/VBUS budget binds below the limit and
  the taper (raises only past it, lowers at once; the ramp still reaches
  a limit); the flat 2.5 A cold cap replaced by two rows with state —
  4.0 A below 21 °C and 2.5 A below 16 °C, entered half a degree below,
  left half a degree above (stock's little_cool rows for 36–55 %).
- 0080 stray and unknown frames as stock takes them: an unknown command
  answered with an empty frame and counted; AP_STATUS answered at any
  stage; a frame with no command (NULL, 0x0e, 0x0f, a VOOC2 head) once
  granted is a stray — the first after a battery query left unanswered,
  the second in a row (or one during a current change) ends the session
  with the retried -EPROTO; a bad head after the first frame likewise;
  every received frame refreshes the silence timeout.
- 0081 the change path: the adapter's next question counts as the
  acknowledgement (RX_DONE without TX_FAILED); a reply the PHY could not
  send is re-armed up to three times; late replies tolerated to ten
  after the curve; the over-current check at +400 mA needs twenty ticks
  (1 s), asks the current again once, and only then -ERANGE; the
  GET_VBAT report and the VBUS_OK verdict use the pump's own VBAT, as
  stock on this board (no external_gauge_support).
- 0082 the second pump: 300 ms + 3 s to share (stock's window) instead
  of 500 ms; a pump that will not share or stops is seen off and the
  session goes on with the main pump at 3.0 A, asked at once (above the
  main pump's 3.3 A the session ends regardless), one more join allowed,
  then single-pump for the session; released after 3 s below 1.1 A in
  total and allowed back; the running check no longer fails the session
  for a stopped second pump and holds the main alone to its maximum
  only while the second is not enabled.
- 0083 setup fidelity: the 800 µs bit-0 hold and its 0x60 base go to
  register 0x3a as in the vendor HAL (we wrote 0x34, a transcription
  slip; the chip's 0x3a reads 0xc0 by default, which is why it worked);
  CONTROL bit 2 kept set as in every vendor control write; the pump
  watchdog at 1 s; the frame-silence timeout 250 ms while charging and
  500 ms up to the grant (the traced pauses: 174 ms at most during
  identification).

Flights: D2 = 0078 alone (the step question; needs ≤ 55 %); D3 =
0079–0082 together (their effects show in one session: no request
flapping, the counters in the debugfs status); D4 = 0083 with
sc8547_charger reloaded so 0x34 is at its power-on value, with the PHY
trace. Each enters the series after its flight. Bundles staged:
out/bundles/*-d2-class-*.ko (0078 state), *-d4-0083-*.ko (full state);
svooc-flight-swap.sh (any subset of the four modules from /run/flight
with a manifest) replaces d1-flight-swap.sh. One independent reviewer
reads the seven patches against the ledger and the vendor code; its
findings are folded in before D3.

## 2026-11-04 — D1's end exposes the gauge-referenced VBUS window (0084); the review's blocker and majors folded into 0078–0083; a second no-charger reset

D1 ran on past the +16:00 step: at 10:29:45 (+960 s) the brick stepped
4.1 → 3.1 A, the second pump dropped out on the current dip, the bus
fell to 8.415 V, and the running window — VBUS held between twice the
gauge's voltage less 100 mV and twice it plus 700 mV — ended the session
with -ERANGE: the gauge still read 4.270 V from the 5 A charge (the
pump's own sense 4.168 V), so the floor stood at 8.44 V. The brick
re-attached at 5 V (the owner heard the beep), the driver started a
3 A session (67 %), and that ended the same way within a second, the
gauge sitting 45 mV above the pump's sense while it settled; four times
over before Standard was written by hand at 10:33:27. Nothing unsafe;
every stop was the driver refusing a window it had drawn too tight,
and the deep-idle counter stayed flat to the end (D1's own result
stands). Patch 0084 holds the bus against both readings — the floor
follows the lower, the ceiling the higher — and refuses an adapter
before the pumps take the input if the two readings disagree by more
than 150 mV; KUnit pins the D1 moment on both sides of the new floor.

The reviewer's findings (one agent over the seven patches, the ledger
and the vendor code), all taken, each in the patch it belongs to (the
scratch worktree rebuilt commit by commit from scripts under
build/pps-work/d-series/fixes):

- 0082 BLOCKER: sc8547_disable() unprepares the pump and turns its ADC
  off, and the tick samples the second pump every 50 ms, so the
  single-pump fallback and the release would have ended the session a
  tick later with -EINVAL, not retried. Fix: sc8547_stop() in the pump
  driver (switching off, the pump kept prepared, exported), used to see
  the second pump off; a second pump that faults (-EIO from its sample)
  is seen off and held for the session, no longer sampled.
- 0078 MAJOR: "the factory host never asks above the class" is not in
  the vendor code — stock publishes the class (sid power) and does not
  bound its request by it (its curves ask 6.1/7.3 A of any adapter).
  The message and the kernel-doc now say the cap is a ceiling motivated
  by the traced steps and that 11 V is inferred from the ratings.
- 0079 MAJOR: stock's little_cool rows are 4.0 A from 12 °C (not 16);
  2.5 A is its 5–12 °C row. The cold row moves to 12 °C. And the
  deadband was one-sided: a budget below the applied current lowered
  it at once, so a 150 mV wander of the bus still moved the request.
  The budget term now has 50 mA of slack on the lowering side (the
  thermal cap still lowers at once); KUnit shows a 140 mV wander
  around the budget's step moving nothing.
- 0081: a frame that comes with a TX failure is now answered after the
  re-arm, as stock answers it; late replies are counted only when a
  frame carries no error flag.
- 0083: the second pump's one-second watchdog is fed from the frame
  path too (every eight frames), since the worker's tick can be held
  up by the gauge's reads; REG_3A's value cited from the vendor header
  (oplus_sc8547.h:760, 0x3A; REG_34 0x34 beside it); the flight note
  says the two register changes are to be told apart.
- 0077 and 0080 clean.

State after the rebuild: 0078–0084 under build/pps-work/d-series,
checkpatch 0/0/0 each, KUnit 23/23, four modules W=1 clean,
kernel-doc silent, the 83-patch series applying in order on the pin and
matching the worktree. Bundles: *-d2-class-v2-* (0077+0078) shipped to
the tablet as /run/flight for D2; *-d4-0084-* (everything) staged.

A second no-charger reset: at 10:36:20, 72 s after
discharge-to-half.sh started the drain for D2 (backlight to maximum,
two CPU workers under the cell thermostat), the tablet reset silently —
the journal's last lines are the drain's own status reads, the last
kernel line the Wi-Fi re-association of 10:22:28, no shutdown, no
panic text. The 15:40 signature of 2026-11-03 exactly, and both under
the discharge load (the overnight 95-minute run of the same load did
not reset). It stays the separate open item. As the cheapest
discriminator, a userspace hold of /dev/cpu_dma_latency at 0 (the same
constraint 0077 places during a session) is kept across this drain
(deep-idle usage sum flat); the drain restarted 10:44:24.

## 2026-11-04 — Flight D2: the brick steps on its own clock even when asked its class current; 0078 enters as conformance; the VBUS window trips four more times (0084 confirmed); a third silent reset ten seconds after the session end

The drain first. discharge-to-half.sh's thermostat paused the two CPU
workers at 37 °C sixty seconds into the run and never resumed them
(resume needs < 32 °C), so the 25-minute drain to 58 % was the
backlight at maximum plus the userspace cpu_dma_latency hold at
2.75–2.95 A, about 2.8 min per percent, the cell at 35–37 °C. At
11:04:53 the draw rose to 3.4–3.8 A and the cell climbed 38 → 41 °C:
the owner was playing YouTube in Chrome. At 11:09:24 the script's 40 °C
watchdog ended the run and its EXIT trap wrote the saved backlight
(1256) back — the "brightness went back to normal" the owner saw was
that, not a SoC throttle (no cooling device engaged, hottest CPU zone
44 °C). Thirty minutes of drain under the hold with no reset: one data
point for the no-charger item. Backlight back to maximum with no CPU
load took the last 4 % in twelve minutes; at 54 % the backlight went to
1256 and the hold was released (deep-idle entries 0 → 1390 per 5 s),
the cell cooled to 32 °C by 11:33.

The flight: 0077 + 0078 as a module swap on #46 (oplus_svooc 29fbb0e4,
sc8547_direct_policy ebfb1bc8, sc8547_svooc afb79e18; the running
kernel carries the 0078 symbols, the debugfs status its new class
field). Four host witnesses, the follower, stage-go. 11:38:46 BrickID at
5.15 V, 11:38:49 gate open, pump enable ≈ 11:38:51:

- "SuperVOOC adapter 24 (55 W) at 5000 mA" — the class cap works:
  limit = applied = taper 5.0 A, target 0. Ramp to 9.3–9.5 A into the
  pack at 4.27 V by +6 s (bus 8.96 V, 2.6 + 2.6 A into the pumps: the
  brick's 5.2 A ceiling, as in D1). Worst reply 1.5 ms.
- **+5:00: the step is still there.** Between 11:43:51 and 11:43:52
  (+300/301 s) the pack current fell 9.2–9.5 → 7.2–7.5 A and the bus
  8.96 → 8.73 V — the same 5.2 → 4.1 A step as D1, A and A2, with the
  request held at 5.0 A the whole time. The PHY trace around it holds
  nothing but the brick's GET_VBAT every 47 ms (no gap over 60 ms, no
  error flag). So the step is the brick's own clock, not a reaction to
  the over-ask: 0078 is conformance (stock publishes the class, and we
  no longer ask 6.2 A of a 55 W adapter) and 0077's hold is the cure —
  the deep-idle usage sum read 973376 at the enable and 973376 at every
  later mark, no reset.
- **+16:00: the second step, survived.** 11:54:52 (+660 s after the
  first): bus 4.1 → 3.05 A (1.54 + 1.52 A), 8.65 V, pack 7.4 → 5.3 A.
  D1 died here on the gauge-referenced window; this time the pump's VBAT
  (4.214 V) and the gauge (4.23 V) agreed and the window held without
  0084. +27:00: no third step; the brick's schedule is two steps, then
  steady.
- Handshake order (11:38:48.7–49.7): a vooc2-head FASTCHG, IDENTIFY ×2,
  GET_CURRENT, NULL, GET_CURRENT, AP_STATUS, MODEL, VBUS_OK, FASTCHG,
  BATTERY, VBUS_OK ×2, GET_CURRENT ×2, FASTCHG, AP_STATUS, VBUS_OK ×7,
  GET_CURRENT (one duplicate read with TX_DONE only). After the grant:
  GET_VBAT only — 8705 of them by +6:00, not one GET_CURRENT. The cell
  stayed at 29–31 °C, so the thermal rows never engaged; the D3
  baseline for 0079 is "no flapping at a cool cell". The one NULL frame
  inside the handshake was tolerated by this build.
- Thermals: the battery connector thermistor peaked at 48.6 °C just
  before the first step (9.4 A into the pack) and eased to 39 °C after
  the second; cell 29–32 °C throughout.

**From +30:28 the window tripped four times.** 12:09:17 (75 %) the
driver stopped the 5.0 A session with -ERANGE and restarted five
seconds later at the 3 A entry (the charge level was above 56 %); that
session stopped the same way at 12:17:17, 12:18:08 and 12:20:20,
restarting each time with a clean handshake (adapter 24, 55 W, 3000 mA)
that the brick granted. The pump ADC at 20 Hz tells the same story at
every stop: the brick's output sags for about 100 ms — 8959 → 8782 →
8651 mV in the three samples before the first stop, 8636 and 8614 mV
before the next two — while the gauge reads 4.33–4.37 V and the pump's
own VBAT 4.27–4.31 V. The gauge-referenced lower bound, 2 × 4.35 −
0.1 = 8.60 V, sits 10–50 mV under the sag; against min(gauge, pump), as
0084 has it, the bound is 8.44–8.52 V and all four moments pass with
100–200 mV of margin. Same mechanism as D1's end at a higher cell
voltage: the window narrows as the gauge rises, and at 4.4 V the
brick's 8.8–9.1 V sits within 100–300 mV of it. D3 carries 0084 and
must show these sags passing. The follower reported LEFT RUNNING at
12:18:13 and the session was ended by `svooc-session.sh 0 end` at
12:20:32 ("SuperVOOC finished", state idle, Fast [Standard], brick back
at 4.98 V × 2.99 A, 80 %). A first attempt wrote "Standard" to the
wrong attribute — the policy knob is charge_types, plural, on the
sc8547-svooc supply, and an unmatched glob sent the write to /charge_type
on the rootfs (removed) — a runbook line.

**Then the third non-session silent reset.** At 12:20:42–47, ten seconds
after "finished", the tablet reset at or within seconds of the unplug:
the owner, across the room, recalls the reboot after the cable came out
("not 100 percent sure"); the host record puts the death before the
"unplug now" call was even sent (journal, status stream and firmware
stream all stop at 12:20:42, the tablet's 5 s sync loop bounding the
journal's loss), and the firmware's last flush (uptime 6131.94, the
stream died mid-line right after it) still shows the cable present with
the post-VOOC re-init under way — TCPC VbusPresent
1, CC1 connected, ICL set 2000 then 2500, the buck's switching frequency
chosen for 5 V in, S_ICM_NCP_STBY → S_ICM_SCP_SVS, collapse status 0.
The journal's last line is 12:20:41.204 (a witness read of the debugfs
status), the last status sample 12:20:42 (Standard, 4.94 V × 2.99 A,
pumps idle, cell 31 °C). New boot up at ≈ 12:21:20, battery Good, 81 %,
no kernel line, no watchdog, no reset reason — the known signature. The
load at the time: the four host witnesses cost about 700 forks per
second on the tablet (chg.sh every second plus the debugfs read plus the
system line), two clusters at 3.6 GHz, the cpu-0-4-0 zone at 53.5 °C.
The three non-session resets now read: 15:40 11-03 (desktop under the
discharge load, no input), 10:36:20 11-04 (72 s into the discharge load,
no input, right after D1's end), 12:20:42 11-04 (ten seconds after D2's
end, in Standard, at or within seconds of the unplug, under the witness
load). Common factor: a heavy, bursty CPU load around a power-path
transition (a load step, an input removal — the likelier reading of
today's — or the buck's re-enable). Not the 46 W mechanism (pumps
off, no frames). Working hypothesis: a rail collapsing below the kernel
under load. Discriminators before D3, cheapest first: a backlight-only
drain (today's thirty minutes survived that way); the session-end
transition with the witnesses stopped first; a cpufreq ceiling under a
stress load on battery. The witness scripts get lighter before D3
regardless (the status stream every two seconds, fewer forks per line).
After the reboot the tablet runs the shipped #46 modules again
(/run/flight is tmpfs), policy Standard, no opt-in flag.

Decisions and records: 0078 enters the series (kernel/patches/0078,
README and upstreaming rows); the flight record is
build/pps-work/d-series/flight-sheet-D2.md. Also today, the owner's
decision on the audio DSP: the full sensor and SpeakerBoost path is
committed after the charging sprint (bringup-plan.md section SB, order
of record P → CHECKPOINT → Q → S → SB → C6 → D; audio-plan.md §7 with
rail A7; sensors-plan G3; firmware-manifest), on the strength of a
single-agent research report (build/audio-work, never committed): stock's
protection is two Goodix modules the ADSP loads dynamically into its
audio PD through the FastRPC file server, registered from the OPLUS ACDB,
with 74 calibration parameters per use-case variant and the per-unit
Re25/F0 in persist — and an rx module without its sense (tx) graph runs
open-loop while still applying its gains, which is the one rule the
plan is built around.

## 2026-11-04 — Flight D3 PASS: 0079–0084 cross both steps and the sags at a 4.4 V cell, taper to the driver's own 90 % end, no reset through two discriminators

The drain was the first discriminator: 86 minutes of backlight-only
discharge (discharge-backlight.sh, no CPU load, no latency hold),
81 → 54 % at 1.0–2.9 A with the owner using the tablet part of the
time, cell 28 → 35 °C, no reset — uptime continuous from the 12:21 boot.
The D3 module set (the whole *-d4-0084-* bundle: oplus_svooc cf3e7ea7,
sc8547_direct_policy 6611e1e8, sc8547_svooc 6d67c18d and sc8547_charger
0d89169b) was swapped in while on battery. 0082 exports sc8547_stop()
from the pump driver and the session module needs it, so the pump
driver had to be reloaded, which brings 0083's charger-side register
changes along: D3 and D4 merged into one flight, the PHY trace telling
0083's two register changes apart. The first swap hit a race — udev
autoloads the shipped sc8547_svooc the moment the reloaded pump driver
re-creates the vooc-phy device, so the flight copy failed with "File
exists" and the script restored the shipped set, which came back up in
Fast (a re-probed driver's default; Standard written at once). The swap
script now unloads an autoloaded copy and retries; the second run went
through, the debugfs status showing the new `class` and `strays/unknown/
reasks/over` fields. The host witnesses sample every 2 s now (the 1 s
version cost ≈ 700 forks/s on the tablet in D2).

The flight, 14:04:39–15:15:55, 54 → 90 %, one unbroken session of
91 316 frames, error 0, every counter zero:

- Start: "SuperVOOC adapter 24 (55 W) at 5000 mA"; limit = applied =
  taper 5.0 A; 9.3–9.5 A into the pack by +6 s (2.63 + 2.52 A, 8.73 V).
- 0083 on the wire: at setup `0x3a ← 0x60` and no write to 0x34 at all;
  at the enable `0x09 ← 0x13` and `0x07 ← 0x84` — the vendor HAL's
  values. Not one frame of the session carried an error flag (the
  decoder's single hit is the PHY's idle read before the first frame).
- +5:00 (14:09:41–45) and +16:00 (14:20:42): the brick's two steps, 5.2 →
  4.1 → 3.05 A on the bus, both crossed, nothing but GET_VBAT on the
  wire, deep-idle sum flat (2324974 from the enable to the end).
- **0084 confirmed by direct evidence.** 14:33–14:41 (75 → 79 %, gauge
  4.34–4.42 V) the pump ADC saw the same sags that ended D2 four times:
  VBUS minima 8625 mV twice (pump VBAT 4.306/4.330 V), 8655, 8659,
  8662 mV. The old gauge-referenced bound (2 × 4.39 − 0.1 = 8.68 V) would
  have tripped on every one; the two-reading bound (8.51 V) held them
  with 110–150 mV to spare. No -ERANGE, no restart, one session.
- The voltage taper engaged on its own: three GET_CURRENT pairs (the
  ask and the TX_DONE-only confirm) at 14:33:46, 14:36:03 and 14:38:14
  took the request 5 → 4 → 3 → 2 A (the brick, already at 3.05 A,
  followed only the last), then 1.5 A from 14:53; `reasks 0`, `over 0`.
  The second pump stayed on throughout (0.76 + 0.74 A at the end; the
  total never fell below 0082's 1.1 A release).
- Thermals: battcon peaked at 48.0 °C just before the first step and was
  31 °C at the end; cell 27–31 °C all session.
- The window script's normal end (14:57) only stops its logging — only
  its aborts write Standard — so the session ran on to the driver's own
  end: "SuperVOOC finished" at 90 %, 71 minutes after the enable; the
  first 90 % end on the patched driver (the stage 1/2 ends of 2026-11-03
  were the shipped module's).

The ending as written for this flight: `svooc-session.sh 0 end`
(Standard, flag cleared), the host witnesses stopped and the two
leftover tablet-side trace readers killed (load 0.6), a quiet minute on
the brick in Standard, then the owner's unplug — which came 21 minutes
later (Standard charging had taken the cell to 95 %) and was followed by
no reset: the second discriminator. The 12:20:42 reset's two remaining
readings — an input-removal transient or the session-end transition,
either under the witness load — both involve a heavy CPU load; a
deliberate unplug under a controlled load, on a day with nothing else
at stake, settles it.

Verdict: D3 PASS. Exercised: 0078, 0083, 0084, the taper, the 90 % end,
0077's hold, 0082's join. Flown without incident but not exercised
(nothing triggered them): 0079's thermal rows and budget deadband (cool
cell, 47 W), 0080's stray handling (no NULL frame this handshake), 0081's
re-arm and re-ask (no TX_FAILED, no over-current), 0082's release and
retry. All remain KUnit-pinned. 0079–0084 enter the series (kernel/
patches, README and upstreaming rows). Notes for the runbook: chg.sh's
field parser is off by the new debugfs line; the window script does not
end a session; a re-probed session driver comes up Fast.

Next: bundle #47 = 0001–0084 + the pogo keyboard set 0087–0090 (the PD
PPS pair keeps 0085/0086), RAM boot, the staged validation on the
flashed driver (2 A above 85 %, 3 A from 56 %, the class-capped stage at
≤ 55 %), the 24 h soak, then Fast as the default.

## 2026-11-04 — The pen's window-drag anchor: the controller blinks proximity before every contact and mutter 50.1 starts the grab from its sprite; patch 0091

While #47 built, the owner asked for the GNOME stylus calibration to
go back to factory (done: the `area` matrix and the output mapping
under org/gnome/desktop/peripherals/tablets/0603:6536 reset; the
pressure curves were already default) and reported that the pointer
tracks the pen correctly but a window grabbed by its title bar with the
pen anchors at the window's lower-right corner — the desktop's
rubber-band selection and a YouTube scrub anchor perfectly.

Evidence, in order: the pen's Bluetooth HID link (a 3-button relative
mouse and a keyboard, by its report descriptor) emitted nothing during
a minute of taps and drags, so the double-report theory went. An evtest
capture of the digitizer shows the controller's sequence at every
touch: hover frames with BTN_TOOL_PEN set and ABS_DISTANCE 1, then a
frame with the tool out, then 37 ms of nothing, then one frame with
BTN_TOUCH, the pressure and BTN_TOOL_PEN back together. In mutter 50.1
(the Ubuntu orig tarball, src/compositor/meta-window-drag.c:1999)
meta_window_drag_begin takes the grab's start position not from the
event but from clutter_seat_query_state on the tool's sprite; after a
proximity-out that sprite's position is stale or reset (Ubuntu's own
50.1-0ubuntu2.5 carries "clutter: Reset tablet tool sprite's clear area
on PROXIMITY_OUT" and two tool-grab patches from upstream MR 5043 — the
same code is being fixed for other stylus symptoms), and the relative
anchor computed from it clamps to (1, 1): the window's far corner under
the pen. The shell's gestures use the event's coordinates, hence
unaffected. Other GNOME 50 users report a "ghost cursor at (0,0)" after
proximity-out — the vendor driver's "no pen" frame zeroes ABS_X/ABS_Y.

Patch 0091 (the driver side, ours): hold the tool in proximity for 80 ms
after a frame that says it has gone, a delayed work under the driver's
lock that the next pen frame cancels, so the blink is never reported and
a real lift is reported 80 ms late; the "no pen" frame reports the tip,
the buttons and the pressure at once and leaves the position where the
pen was; the release paths drop a pending hold without waiting, remove
and shutdown wait for it. checkpatch 0/0/0 with --strict; nt36536_ts.ko
built against the #47 config in a scratch object directory (sha
32c2e496, vermagic 7.3.0+) — the touch module cannot be swapped live
(the UAF rule), so it rides the #47 RAM boot in the installed module
tree and the test is the owner's drag of a maximized and of a small
window. The mutter side (start a tablet-tool grab from the event's
position) is an upstream report to file once the driver side is
confirmed. Also before the boot: the #46 module tree backed up
(tablet-modules-7.3.0+-kernel46-20261104-1612.tar.gz, 944 modules, on
the tablet and under /srv/ubuntu-iceland/backups), and the pogo module
blacklisted for the first boot (rung K loads it by hand).

## 2026-11-04 — Bundle #47 RAM-booted twice: the pen's drag anchor needed a second half (the barrel button's path, 0092 and two daemon rules), then the 3 A stage passed on the patched driver

Build #47 (87 patches, nothing dropped) was bundled as boot-47-7b8bb53d
with the same initramfs as #46, the module tree with 0091's touch module
installed, and the RAM boot went on the first `fastboot boot` at
16:50:28. Census at 32 s of uptime: the four charging modules from the
installed tree with the new debugfs fields, policy Standard from the
boot-time unit, uart17 and the pogo regulator registered with the
keyboard child on the serdev bus and no driver (the blacklist honoured),
touch, pen, Stylo Pro, the audio card, Wi-Fi, Bluetooth and the pen
charger all up, only the known benign errors.

The pen: after the login the owner's drags anchored under the tip
("pen is fixed") — until a barrel right-click, after which they
desynced again and nothing reset them. Three captures (the raw driver
stream, libinput's view and the pen daemon's log, 17:03–17:08) gave the
second half. The barrel button does not come from the digitizer at all:
the pen reports it over Bluetooth, the bridge daemon writes it into the
driver, and the driver (patch 0042) reported BTN_STYLUS at once in a
frame of its own, in or out of proximity. libinput releases a tool's
buttons at proximity-out and takes no button event while the tool is
out, so a change delivered then is lost or mistimed. Worse, the pen's
link drops releases — three quick presses arrived as 02 02 02 03, and a
press at 17:02:07 had no release for four seconds — and reports the
release of a long hold as 04 instead of 03 (census: 02 at 17:08:08.5,
04 at 17:08:11.5), which the daemon mapped to nothing. The driver then
re-asserted "stylus button held" in every frame, libinput delivered
"PROXIMITY in" and "BTN_STYLUS pressed" at the same instant at every
approach — the stale-sprite case with a button — and mutter kept the
grab state of that episode for every later touch. Barrel vocabulary: 02
press, 03 short release, 04 long-hold release, a double press is two
pairs about 90 ms apart with no code of its own.

Patch 0092: an injected button is reported at once only while the tool
is in proximity (out of range it waits for the first frame that brings
the pen back, which the frame path already carries), and the deferred
proximity-out releases the buttons in the kernel's state and clears the
injected state, so a lost release cannot outlive a lift; a button still
held comes back with the pen's next press report. The daemon (repo and
tablet): any non-press code on the barrel characteristic is a release,
a press while the button is down is release-then-press, unknown codes
are logged as warnings. The owner asked whether the release should
rather be generated when the pen next appears, so a context menu
survives a lift: it does — libinput itself releases at proximity-out,
GTK keeps a menu open until a click elsewhere, and what must not happen
is a held state coming back as a press at every approach. Module
29d77257 installed, the second RAM boot of the same image at 17:09:40
(first try), the daemon's rules installed after it. The owner: **"Pen
all seems to work great now"**. 0091 and 0092 go into the next kernel
build formally; the mutter report (start a tablet-tool grab from the
event's position) remains to file; a distinct long-press action and the
double-press gesture are pen polish.

The 3 A stage on the patched driver, 17:12:27–17:54:50: the brick in at
77 %, "SuperVOOC adapter 24 (55 W) at 3000 mA", 1.57 + 1.51 A at
8.85 V, the taper 3.0 → 2.0 → 1.5 A, "SuperVOOC finished" at 90 % after
42 minutes, 54 547 frames, every counter zero, worst reply 2.4 ms, both
pumps on to the end, thermistors ≤ 34.5 °C, cell 31–32 °C. PASS. One
new fact at the end: the brick cycles its own output when SuperVOOC
ends — for about two seconds the USB read 0.19 V with the port offline
and the pack discharging, then it returned as the 5 V × 2.99 A BrickID
source. Every session end is therefore an input-removal transient on
this adapter, which belongs next to the 12:20:42 reset (ten seconds
after a session end, under the witness load). The controlled ending
(the session script's end, the witnesses off, a quiet minute in
Standard, then the unplug) follows; the 2 A stage comes after a
backlight-only drain to 88 %.

## 2026-11-04 — The fourth silent reset, at an unplug four minutes after a session end with no load; the 2 A stage passes; the hazard window is the minutes after a session

The ending after the 3 A stage was done by the book: the session
script's end, the host witnesses stopped, the tablet-side readers and
the sync loop killed, a quiet minute in Standard (load 0.26–0.77, the
owner using the pen), then the owner's unplug at ≈ 17:58:54. The tablet
reset within seconds — the host lost it by 17:59:17 and the new boot
was up at ≈ 18:01:20, on the flashed #46 kernel (a RAM boot does not
survive a reset). No load this time, so the CPU-load reading of the
12:20:42 event is gone. What the two unplug resets share is an unplug
within minutes of a SuperVOOC session end (12:20: 10 s after; 17:59:
4 min after, and 4 min after the brick's own output cycle); D3's unplug
21 min after its end did not reset, and today's 86-minute load-free
drain had no session before it.

Witness lesson: the persisted journal of a boot that ends in one of
these resets holds no kernel message after early boot (1983 lines, the
last at 8.9 s; the 12:20 census showed the same), while the running
boot's journal has every kernel line — the kernel lines of the last
minutes do not reach the disk. And the sync loop went with the
witnesses. So the firmware log stream and a kernel-log stream (`dmesg
-w` to the host) must run across the next unplug — lightweight, not
the chg.sh status stream — and the sync loop stays.

The 2 A stage then ran on the #46 boot with the #47 module tree (the
same charging modules; the kernels differ only in the pogo device
tree): the brick in at 88 % after a backlight-only drain, "SuperVOOC
adapter 24 (55 W) at 2000 mA" at 18:10:08, both pumps at 1.03 + 0.98 A
(0082's join above 1.4 A total), the taper 2.0 → 1.5 A, "SuperVOOC
finished" at 18:16:33 — 88 → 90 % in 6.5 minutes, 8300 frames, every
counter zero, thermistors ≤ 35.6 °C, the brick's output cycle at the end
again. PASS. All three stages — 2 A, 3 A and the class-capped one —
have now passed on the patched driver (D3 and #47).

The ending this time kept the firmware and kernel streams and two sync
loops running and armed the reset watcher; the owner's unplug came at
18:46:55, thirty minutes after the end rather than the two or three
intended, and the tablet stayed up (no reset in 150 s). That is the
third unplug twenty or more minutes after a session end with no reset,
against two within four minutes that reset. The witnessed early unplug
remains owed for a day with a drained battery; it is the next
experiment on the reset item, ahead of the CPU-load one.

State at the end of the day: the tablet on battery at 90 % on the
flashed #46 kernel with the #47 module tree (0091, 0092), policy
Standard; bundle boot-47-7b8bb53d RAM-booted twice with a green census
and the stages passed, the flash to boot_b the owner's decision; rung K
(the keyboard) needs the #47 kernel; the 24 h soak and the Fast default
follow the flash.

Later the same evening, on the owner's green light: **#47 flashed to
boot_b at 19:38:12** — "Writing 'boot_b' OKAY" on the first try,
`fastboot reboot`, the tablet up on Wi-Fi within 40 s. Lock-in PASS:
kernel #47 in `uname`, boot_b's sha256 equals the bundle
(7b8bb53d…), boot_a is the stock reference (1f11e2c6…) untouched, slot
b current, qbootctl active, policy Standard from the boot-time unit,
uart17 and the pogo regulator live with the driver held back by the
flight blacklist, the 0092 touch module on disk. The 24 h soak runs
from here; rung K, the witnessed early unplug and the Fast default
follow. (The partition names on Ubuntu are /dev/disk/by-partlabel/…,
not Android's /dev/block/by-name — a runbook line.)

## 2026-11-04 — Rung K, the keyboard's first contact: the dock stayed in its hello phase until the host said it was awake; with Fedora's 0280 (our 0093) keys, touchpad, media keys and backlight work

With the dock off, `modprobe oneplus_pogo_keyboard` (the flight blacklist
holds it back from autoloading) probed cleanly: "UART at 921600 baud, data
line high: no dock", debugfs under /sys/kernel/debug/oneplus-pogo with
status, trace, send and selftest, the supply off, the detect interrupt
armed. The dock attached at 19:43:27: the line went low, the supply came
on, one second later the hello frame named it "OnePlus Pad 4 Smart
Keyboard", the driver asked its version (firmware
KA031_A_1.3.1_PT_A_31_TP_A_16) and registered the keyboard (event8) and
touchpad (event9, 107 × 58 mm) devices and a backlight LED. Then nothing:
four captures over twenty minutes saw no key, media or touchpad frame,
and the status told why — sync: hello 6474, heartbeat 0. The dock
repeated its hello every 100 ms and the driver, reading each hello as
"the dock restarted", re-sent the LED parameter once a second (the one
frame per second in the trace). A dock that keeps saying hello has not
left its plug-in phase and reports nothing. Sent by hand through the
debugfs node, the general command 0x3a sub-command 0x02 "awake" got the
dock's acknowledgement and its first heartbeat within milliseconds.

The Fedora queue already had the fix: 0280 "tell the dock the host is
awake on attach" (2026-10-10), crediting SuperTurtleDev's finding in a
different driver for the same dock; their FEATURES.md records the owner
confirming keys, touchpad, lamps and backlight on 2026-10-22. It had not
come along in the afternoon because a file listing was cut at five
entries. Adopted byte-identical as 0093, the module built against the
#47 tree and reloaded with the dock attached: hello → version → the wake
40 µs after the version reply → acknowledgement → LED parameter → the
first heartbeat within 50 ms, three frames sent, no resend. The keys
still seemed silent for a while — the captures were empty because nothing
had been typed into them yet — and then the owner: the backlight lit at
the LED device's command, "the brightness keys work now", "hey its
working", and a few minutes later "now the mouse works too". The driver
counted 44 key and 8 media reports by 20:06; the first key frame in the
trace is a plain boot report. Keys, media keys, touchpad and backlight:
rung K's first contact passes on #47.

Bring-up notes for mzak: most general sub-commands get no answer from
this firmware (touchpad status 0c, battery 0e, brightness 1c, and 03,
08, 09, 1b, 21 all time out), three (11, 17, 19) are acked with 01; the
status field read as "touchpad-disabled" from a heartbeat byte showed 75
after those queries. The flight blacklist was lifted the same evening so
the driver autoloads from the next boot; a detach/re-attach cycle and a
reboot census with the autoload remain the rung's last checks.

## 2026-11-04 — The keyboard's second evening: GNOME never knew the backlight existed, the legends send stock-OS codes, the touchpad key is a toggle inside the dock, and the padlock had nothing to bind to

Four things the owner noticed within an hour of using the dock, each with a small cause.

**The keyboard light stayed on when the screen blanked.** UPower enumerates keyboard backlights once at its own start, and gsd-power asks UPower once at the session's start; a LED that only exists while the dock is attached was unknown to both (gsd-power's Keyboard.Brightness property was simply absent). Kernel patch 0097 registers the LED at probe and keeps it across attach and detach — a write with no dock records the level, the attach path applies it, and the driver starts at 100 because a dock lights itself fully and cannot be asked where it is. Verified on the hand-built module after restarting UPower and gsd-power (the latter refuses a manual restart; a SIGKILL and its Restart=on-failure do it): at the 20:48:21 blank GNOME drove the LED to 0 for the first time, later cycles dimmed it to 30 with the screen and restored it on touch, and the Quick Settings slider appeared. A set through UPower's own SetBrightness is not reflected in gsd-power's property; the GNOME path is the one that matters.

**The legends.** The owner's photos against the census: the Esc key sends AC Back, the microphone key F13, the padlock F24, Fn arrives as Help (usage 0x75) and is held through its layer — Fn+Esc, Fn+F1..F12 and Fn+Del arrive as the plain keys, so the dock applies the Fn layer itself. A hwdb keyed on the driver's ids (BUS_HOST 22d9:3869; scancode = HID usage, 0x100 + the media-table index for consumer usages) maps them; the keymap lands on the event node, which carries no name attribute, so the package's re-trigger walks the dock's device subtree.

**The touchpad key took four presses.** With it mapped to a plain toggle GNOME flipped out of step with the dock. Six presses with the remap off, the dock's status and its raw frames logged: every press flips the dock's own touchpad (it stops its reports, sends a 0x3b/0x0c notification and carries the state in each heartbeat), and the key report names the new state — F16 when it just disabled the pad, F17 when it just enabled it, a synthetic 1 ms F18 when a finger lands on the disabled pad. Mapped to XF86TouchpadOff/On, GNOME's indicator and its send-events setting follow the dock.

**The padlock did nothing, and the reason is a mutter bug.** Its presses reached libinput as KEY_SCREENLOCK, the compositor keymap turned keycode 160 into XF86ScreenSaver, gsd-media-keys held a granted grab on 'XF86ScreenSaver' (its static binding; the bus trace showed the grant), the accessibility manager passed the key by, and the press arrived at the focused application as "ScreenSaver" — while the same key mapped to the calculator code opened the calculator, and binding the keysym to mutter's own run-dialog action failed identically. mutter's accelerator parser resolves names with libxkbcommon's case-insensitive lookup, and libxkbcommon 1.13 also carries XF86Screensaver (lower-case s, the kernel's KEY_SCREENSAVER), which that lookup returns, so every lock binding in this GNOME listens for a keycode no ordinary keyboard sends. The dock's padlock now sends KEY_SCREENSAVER from the hwdb and the stock binding works; the finding goes to mutter with the transcript.

Device package 0.2.35 carries the hwdb, the dconf binding and a logind lid policy (`HandleLidSwitch=lock`, since suspend is masked until C6) for the lid switch that 0094–0096 add (Fedora's 0030 rediffed by hand, 0115 and 0116 as they are); the DTB compiles with the switch on TLMM 98 and kernel #49 flies it. The cursor-after-detach report did not reproduce (the pen's HID-over-GATT mouse, a permanent pointer device, sent nothing; mutter re-evaluates visibility only when the removed device was the last used).

## 2026-11-04 — Kernel #49 RAM-booted: the lid switch works, the keyboard backlight is known to GNOME from boot, and the padlock locks

Build #49 (94 patches: the series through 0097) RAM-booted from fastboot at 22:09 with the #47 module tree still in place (same config, same vermagic): up in 24 s, gpio-keys advertising SW_LID, the dock driver autoloaded with its backlight LED present before any attach and known to UPower and gsd-power with no restart, touch and pen present, charging on Standard. The early clock warnings are the same sixteen the #47 boot has. The cover test was one clean event: closed at 22:10:46 — logind "Lid closed", the session locked, the panel and the keyboard light off; opened twelve seconds later — panel and light back, the unlock prompt waiting. Audio keeps playing while closed, as it must while suspend stays masked. The #49 module tree then went in (the #47-plus-hand-built tree backed up on the tablet), the dock driver reloaded from it, and the padlock, now sent as KEY_SCREENSAVER by device 0.2.35, locks the screen through GNOME's own binding. Flash to boot_b waits on the owner's word.

## 2026-11-04 — PPS sprint, C1 rebased onto the D-series: four additive conflicts, every D-series path re-read in the merged tree

The PD PPS back-end (C1, revision 3 with its 44 review findings taken, staged on 2026-11-03) no longer applied: 0077 to 0084 had rewritten the session driver and the policy library after it was written. The rebase was four three-way merges with the staged revision-3 files as the far side and the series as the near one — C0 (the pump driver's latched-status accessor) merged without conflict against 0083, C1 with four conflicts, all additive: both sides' new policy functions and declarations, the D-series' eleven new session fields ported into the shared header C1 introduces, both sides' session-start resets. An automated audit then looked for every line the D-series added to the session driver in the merged files; the two it could not find are the later forms of themselves (0081 extended 0080's status line, 0084 replaced 0081's two-sense comment). KUnit on the host runs 30 of 30 on the rebased policy library, both Kconfig builds are W=1 clean, the 96-patch series applies in lexical order on the pin and yields the rebased tree byte for byte, and the option-off module carries no PD PPS string.

The owner asked for the D-series paths to be read over in full, and they were, in the merged tree: the CPU-idle hold (0077) is taken after the link is set up and released at DONE and at teardown; the power class (0078) bounds limit and taper from the grant; the cold rows (0079) carry their half-degree hysteresis through the library from the entry current and every regulate tick; a stray frame (0080) is forgiven once after a battery query and never with a change in flight; a failed current reply (0081) is re-asked three times and the over-current rule gives one second plus one re-ask — tighter than the factory's ten seconds, by the patch's own stated choice, and the first suspect should a soak ever end a session with -ERANGE at the brick's step; the second pump (0082) joins, settles, shares or is held with the single-pump current, and a faulted one is disabled rather than verified-stopped; the two battery senses (0084) set the running window's floor and ceiling and refuse a disagreeing pump at VBUS_OK. C1 sits between SUSPEND and GRANTED in the state order, so every shared guard keyed on that order still does what it did. One nit for C2: the restore loop repeats the VOOC D+/D- deselect every 100 ms while it waits, idempotent but noisy if it ever fails.

0085 and 0086 are in the series with the option off; the flight modules with it on are built (pps-flight-c1-0df3a860) for F5a to F5c with the Anker, the owner present. Because the option-off module changes the SuperVOOC seam (release and retry operations), a short 3 A brick session re-flies before any bundle that carries the two patches is flashed.

## 2026-11-04 — F5a: the lift and the hold with the pumps off pass on the third attempt, and the firmware's charger log shows why the first two did not

Three attempts in forty minutes, the owner present with the Anker, each ending in the driver's own clean exit to the 9 V contract and none asking above the 9.5 V cap or reading above 9.514 V on the bus. Attempt 1 stepped the request +2 V twice within two seconds on a bus the source had not yet moved, landed at the cap and was stopped by three polls of a single overshoot; revision 4 gates an upward step on the bus arriving at the request in force and counts an overshoot once per excursion. Attempt 2 then took one step, 7.5 V, and the bus stayed at 5.0 V for five seconds until the keep-alive re-wrote the same request, which the source followed at once; the driver read the late arrival as the contract moving and stopped. The firmware's charger log, captured for the first time through the pmic_pdcharger_ulog trace event, explained both: right after the host's APDO entry the source re-advertises its capabilities, and the firmware's policy engine re-evaluates them on its own and requests the fixed 5 V object ("Request PDO position change, from 5 to 1") while the supply keeps reporting online 2, so a request written during that renegotiation takes effect only when written again. That is also what F2.3 saw on November 3rd as "5.00 V under the 5.5 V entry". Revision 5 re-writes a request the bus has not followed within 1.5 s, up to three times per step, and treats a move that lands within 200 mV of the request as the arrival. Attempt 3: the lift to 2·VBAT + 150 mV in four steps in 3.8 s (RDOs 7.5, 7.7, 7.9, 8.0 V at 1 A in the firmware's log), the pump's registers on record through the latch (VBUS inside the 2:1 window, no protection flag, watchdog off), a 60 s hold within 16 mV of the request with the keep-alive every 5 s, "PD PPS finished", the input released at 4.99 V, the buck back at 9 V. 0086 is revision 5 in the series. A design note for C2: the back-end should answer the battmgr's source-capabilities notification directly rather than by timing.

## 2026-11-04 — F5b and F5c pass: the sweep to the 9.5 V cap and the cable pull; C1 is flown

F5b lifted to 8.1 V in three steps, one nudge covering the firmware's fallback after entry, then swept the held request from 8.3 to 9.5 V in 200 mV steps five seconds apart, the source following each within a second and the bus never above 9.519 V, held at the cap for its minute, and exited to the 9 V contract. F5c lifted the same way and held until the owner pulled the Anker's cable two minutes in: the driver saw the contract lost, asked the absent source for its 5 V object, released the input with the bus at 0.19 V, cleared the attempt record two seconds after the source was gone, and the script wrote Standard before the replug, which started no session (the scripted census window closed before the replug; the census was taken by hand). During every hold the adapter showed 0 W and the tablet ran from its battery, as C1 intends: no pump is enabled before C2. The three flights took an hour and twenty minutes with two revisions of the lift in between.

## 2026-11-05 — C2: the first switching under PD PPS, and F6 passes three runs

C2 (0098) enables the main pump in the lift window with the request current at the entry's 1 A and holds it under stock's voltage law, with two bench knobs: `switch_ua` and a `stall_ms` that starves the pump's watchdog on purpose. Written after midnight on the flown C1, KUnit 31 of 31, both builds W=1 clean. The owner drilled the hard-reset gesture first (Power with Volume-Up, about 12 s to the reset, 6 s more to the login screen; Power alone does nothing; Power with Volume-Down is fastboot). Run 1 switched the pump within a second of the enable and held 0.9 to 1.1 A for a minute with the law stepping 40 mV both ways around its band, the Anker's meter reading 7 W, the battery charging net positive with the screen on; its first attempt had been stopped at 39 s by an over-RDO check written per sample, which one 1.32 A reading tripped — the stop now wants a second of excess, as the SuperVOOC rule does. Run 2 pulled the cable at 1 A: the driver's lost rule ended the session, both pumps verified off, the exit with the source gone released the input at 0.17 V, and the connector decayed through 156, 99 and 66 mV over three seconds, so the pump's permanently set OTG_EN sources nothing back (Q25). Run 3 starved the pump's watchdog: the SC8547D stopped the pump itself 1.2 s after its samples ceased, the bus sat at the request with the pump off, and the driver stopped the session at its first sample after the stall and exited to the 9 V contract, the buck resuming by itself (Q27, the backstop the unattended-safety argument rests on). Its first attempt was refused by the enable gate on 1.25 mV of ADC noise, now given half a law step of tolerance; its second was ended by the bench script's own fault witness before the driver could react, now expected during a stall. C2 is flown at revision 3; C3 is next.

## 2026-11-05, night and morning — PD PPS C3: the current law flown (F7a attempts 1–5), the pump's own window found

The C3 flight modules (0099 draft) went up five times on the OnePlus Pad 4 with the Anker on its 5–11 V 5 A APDO,
each attempt one revision further, every stop traced to its register-level cause before the next build. The
host kept a heartbeat for the bench's dead-man timer, a kernel-journal mirror, the charger firmware's log through
`pmic_pdcharger_ulog`, and from attempt 2 on the regmap trace events filtered to the two pumps: every register
read and write of the SC8547Ds at the session's 20 Hz, decoded afterwards into STATUS/PROTECTION/MODE and the
frozen ADC (IBUS, VBUS, VAC, VOUT, VBAT, die).

- **Attempt 1 (C3 draft, 60 %):** lift 7.5 → 8.2 V, the pump on at the 1 A RDO, the current law 1.5/2.0/2.5/3.0 A in
  four polls, the voltage law +40 mV per poll to 9.04 V with IBUS following to 2.9 A, the battery +4.1 A — then
  `stopped in running: -5` with nothing else logged. Every path the frame's error can take was read: the one silent
  -EIO is the shared running check's "main pump not switching" — the pump had stopped on its own, no fault latched,
  no witness.
- **Attempt 2 (same modules, trace on):** 25 W at the source, 15 s at 3.0–3.1 A, the law hunting 2.9 ↔ 3.1 A on
  40 mV steps (one step moves ≈ 0.5 A at 3 A), then a 52 ms frame with IBUS 2.98 → 3.44 A as the pump's output sagged
  21 mV (a 2:1 pump doubles a sag at its input) tripped the shared 3.3 A-per-pump rule on one sample: -ERANGE.
- **Revision 2a** kept the pump's STATUS byte in every sample and logged it when a session ends for a stopped pump,
  and debounced the shared current/power rules to four samples in a row (200 ms), the hardware OCP (3.6 A) being the
  spike's guard as the plan's H4 row meant. **Attempt 3:** the same stop as attempt 1, now witnessed — STATUS 0x12,
  the VBUS-high comparator, read 52 ms after the event.
- **Revision 2b** gave the RDO a 300 mA margin over the setpoint (the source's current limit no longer the operating
  point), regulated the measured current to the setpoint with a ±150 mA band and 20 mV steps near it, made the pump
  driver's interrupt log STATUS the moment a running pump stops, and kept the session's own line to the running
  state. **Attempt 4:** the law held 2.87–3.02 A for 2.5 minutes with no hunting; then the interrupt read STATUS 0x12
  21 ms after the last switching frame. Across all stops the pump's input stood at **1.030 × twice its output**; it
  had run for minutes at 1.027. A fit over 3110 frames: VBUS − 2·VOUT = 14 mV + 74 mΩ × IBUS, so the SC8547D's
  VBUS_IN_RANGE ceiling sits near 3.2 A for one pump on this board. The factory driver disables that window only on
  its slave pump (`oplus,use_slave_cp`, REG 0x3C) and keeps its master under ≈ 2.5 A.
- **Revision 2c:** one pump is asked for 2.5 A at most under PPS (1.0234 by the fit, twice the worst transient's
  margin), and the voltage law also reads the pump's own input and output: no climb past 1.0245 × 2·VOUT, down past
  1.0265. A first cut with thresholds that would have capped the law near 2.1 A was caught by the KUnit vector for
  the 1 A point. **Attempt 5:** 24 min 27 s at the setpoint — IBUS 2.36–2.50 A (mean 2.38), ≈ 21 W into the pump,
  the battery +3.4 to +4.5 A, 65 → 77 %, cell ≤ 25 °C, die ≤ 32.5 °C, no hunting — ended 5.5 min short when the PMIC
  ADC returned its invalid marker on a thermistor channel and the session treated the read error as fatal; the
  CL-stall rule had also misread four 20 mV steps once.
- **Revision 2d:** a failed thermistor conversion keeps the last reading (stale after 3 s); the stall rule counts
  millivolts asked (160 mV). Built, KUnit 33/33, staged; swapped in this morning.

Findings carried into the plan: the pump's 2:1 window (Q22's high threshold), the interrupt witness (Q28/Q31), the
Anker's current limit above 3.12 A at a 3.0 A RDO (Q30), and **Q32: one silent reset overnight at 100 % on the
Anker, 06:03:33, idle, no unplug, with the rev 2c flight modules loaded and the driver idle** (a second abrupt boot at
09:27:01 came while the owner was using the tablet on the charger, with the shipped modules; whether it was a restart
or a reset is not known) — the PMIC PON block's bytes were read on the new boot and await decoding; a ramoops
region is wanted, and the flight modules cannot be excluded for it. The module-link lesson: the kernel's directory make target
compiles but does not relink `.ko`; the single-target form does, and `M=` litters the source tree.

## 2026-11-05, midday — the pump's window is the SC8547D's own; the audit; the in-session restart (C3 rev 3, 0100)

Three more F7a attempts after the night's five, each one revision on, and an audit of the vendor driver that this board
binds, the register header and our own research report, by four parallel readers over 1.4 M tokens of source.

- **Attempt 6 (rev 2d, the Anker on, the owner at the UI):** the pump stopped 57 s in when the Power settings page was
  opened; the frames show the source's output dipping 56 mV at a steady 2.47 A, the pump off 15 ms later, and the Anker
  sending two PD Alert messages — its current limit at the 2.8 A RDO. **Rev 2e** put the RDO 500 mA over the setpoint.
- **Attempt 7 (rev 2e):** the owner opened Chrome; the pack sagged 105 mV in 200 ms and the pump's input went 2.44 → 3.47 A
  while its VBUS/2·VOUT ratio went 1.023 → 1.037; the chip stopped at 1.030 again. From a steady 1.023 the ceiling is 30 mV
  of pack sag away at any setpoint; no margin reaches it. **Rev 2f** wrote the vendor's "Disable VBUS_IN_RANGE" bit (REG
  0x3C bit 6, written and read back on both pumps); **attempt 8** stopped the same way at 1.0295 — the bit does not disarm
  the running comparator on this part.
- **The audit** (readers over `oplus_hal_sc8547d.c`, its slave variant, `oplus_sc8547.h`, `oplus_chg_pps.c`,
  `oplus_virtual_cp.c`, our report): the bound stock driver never writes 0x3C in a 2:1 session on either pump, never
  disarms or masks the comparators on its main pump, and never starts a stopped pump again — a pump found not switching is
  an "abnormal close" and the session ends on PD 5 V with no automatic re-entry; stock stays under the window by budget
  (≤ 2.5 A per pump). It also found two register-mapping errors in our pump driver, both from D7/0083 citing the plain
  SC8547 drivers instead of the SC8547D one: the VOOC PHY timing byte written to 0x3A instead of 0x34, and CONTROL bit 2
  set where stock-D writes 0x80/0x81; and an instrumentation gap: our fault latch read the live STAT register 0x0E and
  never the latched flags at 0x0F or the PMID2OUT flags at 0x0D, which stock classifies as faults. Register facts and the
  report reconciliation are in the C-series flight sheet.
- **Rev 3 (0099):** a main pump stopped with no fault latched is a soft stop: the session lifts the bus again, re-checks
  the enable condition and starts the pump, the RDO kept; six times in ten minutes, then the stop stands. **0100:** the
  register map as the vendor's own driver has it, and the 0x06–0x0F block read with the flags on record. Both strict
  checkpatch clean, both Kconfig builds clean, KUnit 33/33 unchanged; the 99-patch series applies on the pin; flight modules
  `pps-flight-c3r3-b820882d` loaded. The restart's flight (attempt 9, the owner using the tablet) and F7a.2 are next.

## 2026-11-05, afternoon — F7a passes: the stops were the OCP; the vendor's 5.7 A; the source's fold; the reboot run

- **Attempt 9 (rev 3 + 0100, the status block on record):** the owner opened Firefox; the latched flag register read 0x08,
  IBUS_OCP, and the interrupt's block read showed the chip clearing its own enable bit. Every stop since the night before
  had been the SC8547D's hardware input over-current protection at the device tree's 3.6 A — the instantaneous current of a
  pack sag crossing it between 52 ms frames — and the "1.030 window" was that current seen through the path resistance.
  The vendor's driver sets this pump's limit at 5.7 A (main) and 5.4 A (second). **0101** puts those in the device tree;
  the #49 boot image still carries 3.6 A, so the flight modules carry a flight-only module override until #50.
- **Attempt 10 (OCP 5.7 A):** the pump rode YouTube's start through at 3.26 A with no flag; the Anker's current limit at the
  3.0 A RDO folded its output 660 mV and the "contract lost" rule read a single low sample as the source gone (-ENOLINK).
  **Rev 5** makes that rule wait 300 ms; a fold that outlasts the pump's own low-side comparator becomes a rev 3 restart.
- **Attempt 11 (rev 5) — F7a.1 passes:** 30.0 min in running, 2.12–3.29 A (mean 2.42 A, ≈ 21 W into the pump), battery
  +3.2 A mean, 66 → 79 %, cell ≤ 32 °C, the owner starting and stopping YouTube and launching Firefox, zero stops, zero
  restarts, a clean finish. **F7a.2 passes:** `systemctl reboot` with the session running at 2.45 A; the driver's shutdown
  path stopped the pumps, asked for 5 V and released the input within 0.25 s; the tablet was back in 25 s on the firmware's
  9 V fixed contract, the buck charging, the shipped modules loaded.
- The PON PBS block after this clean reboot is byte-for-byte the dump after the 06:03 reset: it does not record the
  previous shutdown's reason; ramoops in #50 is the Q32 witness.
- Open single-variable revisions before C4: the RDO margin 1.0 A (rev 6), the single-pump setpoint back to 3.0 A and the
  window guard re-based now that the OCP is the understood limit (rev 7).
- **Attempt 12 (rev 6, the RDO 1.0 A over the setpoint):** 30 minutes, zero stops and zero restarts with Chrome and
  high-resolution YouTube launched on the tablet; the largest input-current frame 3.38 A, absorbed. Past 85 % the ladder
  and the taper took the target to the 1.5 A minimum and the request reached the 9.5 V cap at 4.46 V — the first flight of
  both, and the cap's first bite.
- **Rev 6 exported with its comments corrected (16:30):** the C3 code still described the stops as the SC8547D's
  VBUS comparator ceiling at 1.030 × 2·VOUT; the full fault-latch read of 0100 had shown them to be the input OCP.
  The comments and the commit message now say so; the window guard stays as a second ceiling on the input current
  (a ratio is a current through the path's 74 mΩ). Rebuilt modules differ from the flown ones only in debug line
  tables. The C3 message carries revs 5 and 6 and the two passing soaks.

## 2026-11-05, evening — kernel #50 built: the ramoops witness and the pumps' OCP in the device tree

The third silent reset of the day (16:17, the owner present, the Anker attached, the pumps idle) had no witness: no kernel
message, no shutdown sequence, the charger firmware ordinary to its last second, the APSS watchdog's boot status clear, and a
kernel that hangs on panic rather than reboot — so not a panic; bootconfig mode "normal", so not a charger-mode cold boot;
the PON bytes readable from HLOS identical to a clean reboot's. The abrupt boots spend 36–48 s in firmware against 6 s for a
clean reboot. Patch 0102 gives the kernel the pstore backend its config already had: a 3 MB `ramoops` at the top of this
unit's DRAM (the bootloader's memory node ends at 0xb_0000_0000; stock keeps a dynamic 2.25 MB `qcom,ramoops` the same
way). Kernel #50 (101 patches, 946 modules, config identical to #49) built in 55 min and was bundled as boot-50-a64593c6 with
the same initramfs input as #49; the DTB carries the ramoops node and the 5.7/5.4 A OCP; the only modules differing from the
tablet's tree are the three sc8547 ones. The flight-only OCP override retires with this kernel. Pending the owner: RAM boot,
boot_b, the three modules, and a pmsg write-and-reboot as the no-crash proof that the region persists. Noted in passing: the
tablet's init_boot_b ramdisk matches none of the host's four initrd files (2,529,580 bytes, sha db86bcb0…); nothing flashes
init_boot until it is identified.

## 2026-11-05, evening — #50 RAM-booted and flashed; ramoops is in but a software reboot power-cycles DRAM; the reset witness moves to SMEM

`fastboot boot boot-50-a64593c6` at 17:49:24 came up to ssh in 14 s: kernel #50, `ramoops: using 0x300000@0xaffc00000`, pstore
registered and mounted with the console mirrored into it, the live device tree carrying the ramoops node and the pumps' OCP at
5.7/5.4 A, the #49 module tree loaded, zero failed units, and every error signature of the boot present in the previous #49
boot with the same count. `fastboot flash boot_b` at 17:57:24 (2.9 s), `fastboot reboot`, lock-in at 14 s: boot_b a64593c6,
boot_a 1f11e2c6 untouched, slot b, qbootctl active, zero failed units. The three sc8547 modules then went in from #50's tree
(the #49 tree backed up on the tablet and under backups/), depmod clean, no module differing from the build. Charging on the
Anker's 9 V contract afterwards: +1.55 A at 89 %.

The no-crash proof of ramoops failed in an instructive way: a pmsg line written before a clean `systemctl reboot` was gone at
the next boot, and so was the console zone. The boot chain's power-on status record (SMEM item 403, read by a 40-line flight-only
module, since HLOS cannot read a gen3 PON's reasons) reads `01 02 80 02 80 00 00 00 00 40 00 …` after that reboot — on the
PM8998-era bit map, PON_REASON1 HARD_RESET with PS_HOLD as the trigger: the firmware answers the kernel's reboot with a PMIC
hard reset, which power-cycles DRAM. So pstore will hold a log only after a reset that keeps DRAM (a watchdog bite, a hypervisor
or TrustZone reset that goes warm), and the first-line witness for the silent resets is now the SMEM record itself, dumped at
every boot by boot-census.sh together with the bootloader's mode (which reads "reboot" only after a `fastboot reboot`, "normal"
after both a `systemctl reboot` and the silent resets, so it does not discriminate) and kernel-0. The record's layout is to be
decoded by differencing boots of known kinds and from the downstream gen3 PON driver. The networkd-wait-online unit failed once
on this boot (a timeout; it failed on an earlier #49 boot too) — not kernel-related.

## 2026-11-06, morning — rev 8 passes F7a at 3.0 A; the silent resets are PS_HOLD warm resets, and the PMIC's own log says so

Rev 7 (the plan's 3.0 A on one pump, the ratio guard removed) had been stopped at 57 s by the shared current rule — four
samples over 3.3 A as a Chrome launch sagged the pack 95 mV and the 2:1 pump answered with 0.8 A more at its input, the source
steady, the OCP 2 A away. The rule was written for a current-source adapter; a PPS source follows the load, and the voltage
law answers every 500 ms. Rev 8 makes the run length the adapter's: four samples for SuperVOOC, twenty (one second) under PPS,
the ceiling unchanged. It ran the full 30 minutes at ≈ 3.0 A (26 W) with Chrome and YouTube launched; the longest excursion
over 3.3 A lasted 0.95 s. Rev 9 will add a fast-down step at the tick.

The overnight brought two more silent resets, both on battery, which killed the charger correlation and the flight modules as
causes. The bootloader's log partition and then the PMIC's own event ring (SDAM 5/6, decoded with the layout the Fedora port
documented) agree: each silent reset is a PS_HOLD reset of type WARM, after which XBL fails to reload the AOP and hard-resets;
clean reboots are direct hard resets. The PMIC's PS_HOLD type is configured warm, so the events are a SoC-side drop of
PS_HOLD outside the kernel's reboot path — watchdog-class or secure-world. A single research agent ranked the hypotheses
(deep idle, the hypervisor-managed GPU, the display, PCIe, DMA, a secure watchdog) and found that the Fedora port boots with
clk_ignore_unused pd_ignore_unused regulator_ignore_unused and runs the APSS watchdog; ours disables unused clocks and power
domains at late init. Soak tests, one variable a night, start tonight.

## 2026-11-06, afternoon — F7b: the second pump joins under PD PPS; C4 and C5 flown, rung Q's code complete

The second pump under PD PPS (0104) flew in five attempts on the Anker between 12:48 and 14:12, each attempt teaching one
thing. The first found the charger itself: with another device on its second port the Anker advertises a 3.3 A PPS object and
re-advertises the 5 A one 300 ms after our contract; the session had read the first and bounded the target by it, correctly,
on the wrong object, so the launcher now waits 30 s after a contract and wants a 4.3 A object, and a re-read of the object on a
re-advertisement is a design item. The second found that once the RDO had arrived the current law's ramp rule, 100 mA every
three seconds, governed the join's climb to the pair's RDO, and the join timed out at five seconds; the join now runs the RDO
ahead at the law's full step. The third found that the core drove the join's preparation only while the join condition held,
while the paused voltage law let the main pump's current sag under the threshold, so the preparation never advanced; a join
begun is now driven every tick. The fourth joined — 1.1 s from the join's beginning to the second pump switching — and was
ended by the bench script's own guard from the single-pump era, which wrote Standard when the second pump switched.

The fifth, attempt 15e from 72 %, is the pass. The join came at 13:33:25, ten seconds after the enable: RDO 4.0 A, the request
down 60 mV, the second pump sharing from its first sample. The pair ran 27 minutes within 0.18 A of each other, their VBUS
readings within 30 mV, the sum regulated to the ladder's 3.0 A at ≈ 26 W (at this charge level the ladder bounds the pair; the
4.0 A dual target belongs to a lower charge level). The 20 Hz register trace has no frame over 3.3 A on either pump; the peaks
were 2.0 A. The taper stepped the target to 2.0 A at 80 % and 1.5 A at 85 %, the sum fell under the 1.6 A off threshold and
the core released the second pump at 14:01, the main carried on alone, and after the bench's 1800 s hold the driver finished
itself at 88 %: no restart, no over-tick, no battery-read message, no pump thermal zone (0105/0106 flew with it). The repo
marks 0104–0106 flown. What remains for rung Q is C6, the option turned on in the port's config fragment and a kernel to carry
it (#52, RAM-booted before it is flashed, the SuperVOOC re-test on the OEM charger first), plus three design items: the APDO
re-read, a fast-down step at the tick for a large excursion, and the second pump's idle ADC reading while held.

Kernel #52 followed the same afternoon: the series through 0106 with the PPS back-end built into the SuperVOOC module
(`CONFIG_CHARGER_SC8547_PPS=y` in the charging fragment), bundled as boot-52-ff2e3c66 with the initramfs #50 and #51 carry.
Against the tablet's #50 module tree exactly three modules differ, the sc8547 trio, and the shipped SuperVOOC module is the
flight module's source built once more. It waits for a RAM boot, then the flash, after the SuperVOOC re-test on the OEM
charger. The protocols mask still defaults to vooc, so a PD PPS session remains an opt-in; making it automatic is a decision
on its own, since it means a session nobody is watching every time a PPS source is plugged in.

## 2026-11-06, night — the SuperVOOC re-test on the OEM brick passes on the C-series code; the flash gate for #52 is cleared

The brick went in at 55 % on the flight modules that are kernel #52's charging code. The firmware typed it in nineteen seconds,
the handshake on the corrected register map identified a 55 W adapter at 5.0 A at the first attempt, and both pumps switched and
shared within eighty milliamps of each other for the whole run: ten amps into the battery at the start by the gauge, about 44 W
at the input. The brick lowered its own output twice, to 4.15 A after five minutes and 3.08 A after fifteen, while the driver
kept asking for 5.0 A; the taper from 4.40 V then stepped the request 4.0, 3.0, 2.0 and 1.5 A, and at 90 % the driver ended the
session itself and the buck took the brick back at 5 V. Seventy-four minutes, 95 thousand protocol frames, no error, no fault, no
re-ask, no connector above 47 °C, the cell under 30 °C, no register frame near the pumps' OCP, and no reset, where the same stage
had died twice in five minutes on the 3rd. What remains for kernel #52 is the cable: a RAM boot, the lock-in, the flash.

Two more silent resets came earlier in the evening, at 19:34 and 20:57, both on battery and idle, with the same PS_HOLD warm
signature in the PMIC's ring and the bootloader's log and nothing in the kernel's journal; seven in thirty-nine hours now. The
bootloader's log partition keeps three events, so the boot census will pull it after each one.

## 2026-11-07, morning — the first two Q32 soaks answer differently; kernel #52 flashed

The night's first soak RAM-booted a test build with `clk_ignore_unused pd_ignore_unused regulator_ignore_unused`, the flags
the Fedora port boots with, and the eighth silent reset came three hours and twenty minutes later, idle on battery, with the
same PS_HOLD warm signature in the PMIC's event ring and the bootloader's log and nothing in the kernel's journal. Leaving
unused clocks and power domains on is not what the resets are about. The second soak took the other half of the same
hypothesis: the cores' retention idle state disabled at runtime, so that the clusters and the system power domain can never
power down. Seven hours and forty minutes idle, then a day of use, and no reset so far. One quiet stretch is not proof, and
the soak continues; the next cut is to re-enable the cores' retention and hold only the domain states off.

Kernel #52 then went on in daylight by the usual steps: a RAM boot and its census, the flash to boot_b, the lock-in with the
partition hash and boot_a untouched, the three charging modules installed over the backed-up #50 tree, and a normal reboot.
The shipped SuperVOOC module now carries the PD PPS back-end, still opt-in through the protocols mask, and registers no
thermal zone for the pumps' dies. A reset no longer removes the charging code from the tablet.

## 2026-11-07, afternoon and evening — the pen's 144 Hz question answered, double tap to wake built and flashed, the cursor's lag found

The 144 Hz mode ran the display cleanly but left the pen dead: the touch controller in this display IC scans the pen only in
the long-blanking timings. A sweep with the pen hovering made it plain — about 200 reports a second at 120, 60 and 30 Hz, none
at 90 or 144 — and the research into the stock stack found no refresh-rate command anywhere, a pen protocol built around 120 Hz,
and stock logs in which the pen never ran at 144. The owner's decision: no refresh rate the pen does not work at is offered, and
none is switched behind the user's back; the two 144 Hz patches are kept aside.

Double tap to wake needed two changes. The panel driver cut the display IC's power on every blank, which also powered off the
touch controller; it now keeps the supplies on and the reset line alone while unprepared (a module parameter). The touch driver
had set up but never sent its deep-sleep command; it now puts the controller into the firmware's black-screen gesture mode on the
blank, keeps its interrupt as a wake source, and reports a double tap as a wake key on a key device of its own. Kernel #56 carries
both; on its RAM boot the idle blank armed the mode and a double tap woke the display through GNOME's own idle path. #56 was
flashed to boot_b with the three changed modules installed; #52 and #53 remain the fallbacks.

The pen cursor's lag has two parts. The GPU runtime-suspends 66 ms after each job and idles at its lowest clock, so each cursor
move after a pause pays a wake and a ramp; device package 0.2.37 sets a one-second autosuspend delay and a 342 MHz floor, which the
owner felt as about half the lag gone. The other half is the compositor: mutter has one hardware-cursor renderer per seat, owned
by the mouse pointer for the life of the session, so a pen's cursor is always composited in software — the touchpad pointer rides
the hardware plane with no perceptible lag. A mutter patch handing the renderer to the pen while the pointer is hidden is in
preparation.

## 2026-11-07, evening — the on-screen keyboard and the missing tablet-mode switch

With the Smart Keyboard docked the on-screen keyboard still rose at the login screen and in every text field touched. GNOME
Shell shows it on its own only in mutter's touch mode, and mutter decides touch mode from a tablet-mode switch: with a
touchscreen and no switch, touch mode is simply on. Laptops with touchscreens get their switch from firmware; this tablet
had none. The dock driver knows exactly when a keyboard is there, so it now registers a switch device at probe, like its
backlight LED, and reports tablet mode set until a dock's input devices exist and clear while they do (patch 0112). A
userspace stand-in through uinput confirmed the classification first; the real module went in as a live reload on #56,
the switch reading "keyboard docked" the moment the dock answered. Detaching the keyboard puts the shell back into touch
mode, where the on-screen keyboard belongs. The owner confirmed it: with the keyboard docked the on-screen keyboard
stays down.

## 2026-11-07, night — the pen rides the hardware cursor plane

The second half of the cursor lag was the compositor's. mutter 50.1 keeps one native cursor renderer per seat, and
the hidden mouse pointer re-claims it every frame, so a pen's cursor is always composited a frame behind the pen.
A patch to the seat's ownership rules hands the renderer to a tablet sprite while the pointer is hidden and back
when it shows, with the hand-over ordered so no frame lacks or doubles a cursor and a new signal so Wayland cursor
surfaces follow their sprite. Three independent reviewers found no defect in it; the one confirmed item is a race
mutter 50.1 already has on tablet device removal, now exposed more often, left for a second patch. Built on the
tablet in three minutes as 50.1-0ubuntu2.5+pen1, installed and held with the stock packages kept for rollback.
The proof came from the display controller itself: sampled at 10 Hz, cursor plane 94 followed the hovering pen,
went empty when it lifted, and took the arrow back when the touchpad moved. The owner felt no lag at all.

## 2026-11-07, late evening — the first suspend, and the power key as a tablet expects it

The owner asked for a short power-key press to suspend and a long one to open the power menu. GNOME acts on the
key's press alone, and the tablet had never suspended: the kernel's default sleep state is "deep", which this SoC
does not do, and the sleep targets had been masked since 0.2.21 for that reason. So the first suspend flight came
first. With the Anker out, the PCIe wake interrupt disarmed and the Wi-Fi radio off, a 30-second s2idle with an RTC
alarm went in and came out cleanly (suspend statistics 0/0 to 1/0, entry to exit 33 s); the second pass with Wi-Fi
left up did the same and the connection re-associated within a second of waking. The only noise is a PCIe link that
does not reach L2 on the way down and the Wi-Fi driver re-registering its debugfs on the way up.

Device package 0.2.38 then ships the policy: a per-session daemon reads the PMIC power key itself (a udev rule
grants the seat user that one device), suspends on a short press, opens GNOME's power menu when the key is held
for 600 ms, leaves a press on a blanked screen to GNOME (which wakes the display), and ignores the press that woke
the tablet; GNOME's own action is set to nothing, logind's fallback to suspend, the sleep state is pinned to s2idle
and the PCIe wake disarmed at every boot, and the sleep targets are back. mutter 0002 (+pen2) closes the KMS sprite
race the review found, narrowed by a second review to the sprites that can reach the KMS thread, so a finger lift
never waits on it. Both installed; the stress test, the power key and the stylus ghost after sleep are the next
session's tests.

## 2026-11-08, after midnight — a hard reset, and the power key made single-minded

The first attach flight of the sensors rung never got off the ground: the tablet had gone sluggish just before, an
accidental short press asked for a suspend, the owner pressed again at once to wake it, and the suspend transition
never completed. Further presses piled requests behind it, the power menu's Power Off was refused by the inhibitor
the pending suspend held, the package install hung without reaching dpkg, and the scripted reboot queued behind the
same job. A hard reset and a fastboot reboot brought the same #56 back; nothing was flashed and nothing from the
sensors work had run. The kernel's side of that boot was lost: journald syncs to disk every five minutes, and the
user journal, which survived, is what told the story.

Three things changed. The journal now flushes every ten seconds. The power-key daemon asks for one suspend at a
time and clears that hold-off on resume. And two flaws in the daemon's first day came out in controlled runs: it
had taken GNOME's screensaver "active" for "display off", so a short press on the lit lock screen did nothing, and
GNOME's media-keys daemon was still suspending on the same key from the lock screen through its static binding, two
agents on one key. The daemon now reads the panel's own DPMS state and GNOME receives no power key at all. The
baseline suspend, the double-tap race twice, a charger-attached cycle and a suspend from the lock screen all came
through clean. What stalled the tablet before that first press is still unknown; the next time it happens, the
kernel's account will be on disk.

## 2026-11-08, 01:50–02:01 — the sensor hub answers, and the desktop rotates

With the hub's file tree, hexagonrpcd, libssc and iio-sensor-proxy built the evening before, the first attach went in
after a clean reboot: hexagonrpcd, started by hand two and a half minutes after boot against the secure FastRPC node,
served the sensors PD its files while the hub asked for them, and the ADSP kept the battery readout and audio alive.
Minutes later `ssccli` read gravity from the accelerometer and a dim room from the light sensor. iio-sensor-proxy saw
all four sensors but the accelerometer's orientation stayed undefined: two of the Fedora port's patches explained
it (a sensor claimed during the slow discovery is never polled, and mutter 50 never claims the accelerometer when the
proxy is already up in tablet mode), and with the four patches built in the proxy reported "normal, vertical" for the
tablet in its stand. Then the owner pulled the keyboard off and turned the tablet, the proxy went to right-up and the
compositor set the panel's rotation. Auto-rotation works, gated by the dock exactly as the tablet-mode switch intends.
The kernel line that exposes the unprivileged FastRPC node, and packaging the pieces, remain for #57.

## 2026-11-08, morning — the misdrawn frames

Once the tablet had a light sensor, GNOME turned its automatic brightness on, and every so often one frame showed
vertical-line artifacts from some row to the bottom. Turning automatic brightness off ended it, which pointed at the
backlight path: our driver writes each brightness step over I2C straight into the two KTZ8869 chips' current
registers, so a step lands at an arbitrary point of the scan, and those chips also generate the panel's bias rails.
The chips themselves showed the intended design: their PWM readback holds exactly the duty the panel's init
sequence commands with DCS 0x51, while their own registers held the sysfs value, two brightness controls
multiplied. Stock sets brightness through the panel, applied in the vertical blanking and ramped by the chips on
their PWM input. Patch 0114 does the same, pins the chips at full scale and registers no second backlight device;
since the init value was 50 % of a 12-bit scale, the full range is also brighter than before. Kernel #58 carries
it, to fly after #57; automatic brightness stays off until then.

## 2026-11-09 — the silent resets, researched

Two more resets without a word in the kernel log, both on boots where the reboot had quietly restored the CPU
retention idle state, sent the question to a research pass of its own: docs/q32-power-resets.md. It reads the PMIC's
event ring and the bootloader's log for every event (the SoC lets go of PS_HOLD with the reset type left at WARM; the
warm pass dies at the AOP load and the bootloader hard-resets; DDR is cold-initialised twice, which is why ramoops
never has anything), excludes a kernel reboot, a panic, a PMIC fault and the key, and ranks what remains. The top
hypothesis is a CPU that enters retention, or the cluster and system power-down retention unlocks, and never comes
back, the SoC running on half-alive for half a minute until a firmware watchdog drops the line; the Lenovo tablet port
on the same SoC caught exactly that in a memory dump. First step taken today: the retention state is now disabled at
every boot by the device package, and the journal keeps a gigabyte so an event boot survives. Then instrumentation
that streams to the host, a calibration watchdog bite, and a ladder of 48-hour steps.

## 2026-11-09, 16:38–17:05 — kernel #61 flown: the torn frame rarer, not gone; the other half of the cure found

#61 (= #57 + 0114, the USB controller keeping its interconnect votes across runtime suspend) RAM-booted at
16:37 with automatic brightness on and the host cable out: the owner saw the torn frame "fewer / less frequent
than before", not gone. The kernel side was silent — the DPU's underrun counter (debugfs `encoder-0/status`)
read 1 on each DSI interface since the first frame and did not move with the glitches, so the frame is not a
memory-fetch underrun, and nothing in the kernel log changed at glitch time (the 24 "warnings" were the boot's
splash-handover SMMU faults and the DSI PLL probe noise). The I2C buses all autosuspend after 250 ms; the
interconnect summary showed the USB votes held as 0114 intends.

The Fedora iceland port's kernel queue, fetched to tag q91k (branch `iceland-7.3-rc7-next`; the local clone had
only the two base series), has the mechanism in q90c (21 Oct 2026, mzak): the display clock controller's PLLs run
on the MX rail (the vendor tree gives dispcc vdd_mm and vdd_mx) and nothing on the display path votes MX once
MDSS has taken over from the boot splash. MX then follows the other voters — the USB controller's CX vote at
NOM (carried to MX by the RPMh dependency rule) while that controller is active, otherwise the ADSP's changing
votes as the sensor hub streams — and the panel shows a frame torn from a row downwards while the MDP PLL runs
at up to 1.95 GHz. That is why the host cable in hides the glitch and why 0114 alone only thins it. Fedora's
record (CHANGELOG, 30 Oct) is that q90c plus q90d (= our 0114) cure it with the rails in auto mode; their earlier
`glitchfix-rails` device-tree variant (LDOs in high-power mode) was a diagnostic from before the cause was found.

0116 re-diffs q90c: dispcc `power-domains` MMCX + MX, `required-opps` low_svs + nom (the clock framework in our
tree attaches both domains and sets each required OPP; the display GDSCs keep the controller runtime-active, so
the vote is held exactly while the display is powered). The binding update is not carried. The #62 build (0115
alone) was stopped at 42 % and restarted as #63 = #61 + 0115 + 0116 at 17:02 — the two changes act in disjoint
conditions (0115 only when the Type-C mux is missing at the deferred-probe timeout) and 0115 keeps its own
reproduction boot with `initcall_blacklist=wcd939x_usbss_driver_init`. Fedora extras seen and not taken:
q90k/0012 (bonded video CTL flushed once per kickoff, a switch), the 0003-glitchfix panel power-timing switches
(stock power edges, backlight after the first frame; q90p makes them iceland defaults), `dpu_bw_floor_pct`,
q91e (dispcc DSI branches at disable-unused), q91b (DSC_CMN_MAIN_CNF reset). Their diagnostics
`tools/diagnostics/glitch-probe` and `als-modes` are worth a read before any further glitch work.

## 2026-11-09, 17:50–20:10 — kernel #63 flown (MX held, glitch stays); the stream alone does it; three display-engine defects found; #64 and #65

#63 RAM-booted at 17:50 with the MX vote working (`mx on 256`, held by the display clock controller) — and the owner
saw glitches within minutes. Stage tests settled the trigger: with automatic brightness off and the brightness fixed,
`monitor-sensor --light` streaming the stk36c01 (on-change, 5 Hz as libssc requests it) through iio-sensor-proxy
reproduced the glitch, and killing that stream ended it at once ("I think that fixed it"). The owner's description:
not shifted or torn — the pixels are garbage from a row down, the whole frame glitches. One glitch was called out
seconds after the top-bar clock redraw at 18:18:00, i.e. it rides on frame updates.

A read-only multi-agent research pass (four readers, a synthesizer, two adversarial reviewers; notes and candidate
patches in build/display-work/underrun/, never committed) corrected two of the evening's conclusions and found the
rest: the DPU underrun counter is unreliable as a glitch detector — its interrupt is unregistered 58 ms after the last
frame (RC idle), the count is zeroed at every re-enable and gains 1/1 at every blank (the slave's cleanup resets the
shared CTL while the master scans out, Fedora 0363); and the display subsystem's SMMU stream (SID 0x800) took 626
context faults on the #63 boot, ten of them logged — a retired framebuffer unmapped while the frame in flight is still
fetched (Baryshkov's unmerged series "fd-kms-fix-smmu", Fedora 0375–0377). Fedora's own feature record names the
kernel that cured "the lower-quarter flicker whenever a sensor streamed through iio-sensor-proxy": q89k, whose two DPU
fixes are 0314 (the pending frame counted before the kickoff; without it the encoder never idles — our #63 showed the
vsync interrupt at 120/s on a static desktop) and 0315 (the frame-done timer). Fedora's 0347 (mzak) adds the third
defect: both DSC blocks reprogrammed and their flush bit set on every commit, which Fedora runs with `dpu_dsc_once`
on since q90p.

Ported, original authors kept, every object compiled: 0117 (DSC once, default on, `msm.dpu_dsc_once` runtime), 0118–0120
(framebuffer pin state serialised, the refcount leak, release after a vblank), 0121 (slave teardown after both timing
engines stop), 0122–0123 (pending-frame count, frame-done timer). Kernel #64 = #63 + 0117 (boot-64-44cf771d) and
#65 = #64 + 0118–0123 (boot-65-c5a18d2d, 122 patches, uname #63) were bundled by 20:09. The research also showed that
Fedora's USB fix held their DDR at 1353 MHz through a SuperSpeed controller's 2.5 GB/s peak vote, which our
high-speed-only port does not have (our DDR sits at its 547 MHz floor with the display's 800 MB/s peak); a display
bandwidth floor patch is held as a later candidate. Device package 0.2.47 (the PCIe wake-line disarm as a udev rule,
after the tmpfiles write was found racing the root port) is built and waits for the owner's go.

## 2026-11-09, 20:24–21:00 — kernel #65: still glitching; the cure found live: a DDR floor while the display is on

#65 (DSC programmed once, the framebuffer released after a vblank, the slave teardown, the pending-frame fixes) RAM-booted
at 20:24 and glitched within two minutes with no sensor streaming. With a 10 Hz `watch` keeping the encoder out of idle
(so the underrun interrupt stayed registered), a called-out glitch at 20:43:35 left the underrun counter at 0 and the
SMMU fault count flat (all 580 faults on the boot are at 1.57 s — the splash handover); full-screen random noise and a
flat grey glitched at the same rate with automatic brightness on and not at all with it off. So: not a fetch underrun,
not a translation fault, not content; a disturbance of the display path past the fetch that follows the system's
activity when a sensor streams.

The research pass's F4 pointed the way: Fedora's cure (q90d, the USB controller keeping its interconnect votes) works
on their tablet because their controller is SuperSpeed and votes 2.5 GB/s peak, which holds DDR at its 1353 MHz level;
our port is high-speed only, votes 0.7 GB/s, and nothing holds DDR above its 547 MHz floor — the memory controller's
statistics showed 78 % of the boot there, with the frequency switching about once a second with the CPU bandwidth
monitors and the ADSP. At 20:45 the debugfs FIXED perf mode gave the display a 2500000 kB/s peak vote (ab 6071500, the
primary plus the cursor; core clock 650 MHz): the display row read 6071500/2500000 on the bus, ddr_stats recorded zero
time at 547 MHz, and the glitch stopped under the condition that produces it within minutes — the owner confirmed over
the following hour, through a suspend/resume as well. A control at 2100000 kB/s (below the 2188000 edge of the 547 MHz
step) was on the bus for a minute before the owner asked to keep the floor for a longer confirmation. The permanent form
is 0124: the kaanapali DPU catalog's `min_dram_ib` raised from 800000 to 2500000 kB/s — the identical vote, held only
while a CRTC is on and dropped with the display. Kernel #66 = #65 + 0124 builds from 20:54. The owner's decision: bake
the 1353 MHz floor; revisit the 547 MHz level later for power, once the mechanism (a CX-corner step under the DSI
PHY/PLL during the switch is the working guess) is understood. The DSC-level research pass keeps running for the
upstream story; whether the earlier display fixes (0117–0123) stay is a cleanup question, not a flight one.

Side findings: the Software Updater installed Ubuntu's Snapdragon X Elite laptop enablement (hwe-qcom-x1e-meta,
ubuntu-x1e-settings, -nogrub, with libcamera's PipeWire plugin and protection-domain-mapper) at 20:25 — harmless here
(pd-mapper masked by our postinst, no grub, our boot image carries its own initramfs) but useless; removed and pinned
off at 20:57 (device package 0.2.48 carries the pin and 0.2.47's PCIe wake udev rule). The power key's three refused
presses at 20:51 were logind's "BlockedByInhibit": the updater's sleep inhibitor; the fourth press suspended cleanly.

## 2026-11-09, 21:56–22:17 — kernel #66 flown and flashed: the glitch is gone

#66 (= #65 + 0124, the kaanapali DPU catalog's `min_dram_ib` 2500000) RAM-booted at 21:56: the floor now comes from the
kernel in the normal performance mode (display row 5275238/2500000 on the bus, `core_clk_rate` 650 MHz, `ddr_stats`
zero time at 547 MHz with the screen on), MX held, no underrun, the SMMU faults only the boot's 536. The owner's test with
automatic brightness on: "No glitches so far this boot" — "I think we finally got it". A lock produced no teardown underrun
(0121). The owner flashed boot_b at 22:14 (`flash-66.sh`, the #56 procedure: boot_b only, no slot switch; boot_b hash =
image, boot_a untouched), #66's one changed module went in, device package 0.2.48 followed (the PCIe wake disarm as a udev
rule — read `disabled` at the 22:16 boot with no hand write, the race of the tmpfiles write is closed — and the X1E laptop
packages pinned off), and the lock-in boot passed with zero failed units and every subsystem up. The #66 build itself had
died at the vmlinux link on the tmpfs quota of /tmp (another project's session holds 5 GB there); `kernel-66/finish-66.sh`
relinked with TMPDIR on disk and rebuilt the artifact layout the bundle checks.

Left open and written into the plan: whether the display's DDR vote drops with the screen (3 s after a blank it was still
on the bus — a power question for a longer blank), the mechanism behind the DDR-switch corruption (the DSC research's two
candidates and its CRC protocol), the separate upstream DSC 1.2 rate-control bug, and the power cost of DDR at 1353 MHz
with the screen on (to measure unplugged). The owner's next asks: the flashlight and the cameras (Fedora has both: the
SC1320CS/SC820CS sensor driver, the camera DT, libcamera; the rear flash LEDs as a torch), and the speakers' DSP engine
(the SpeakerBoost ladder of audio-plan.md §7; a preparation pass is turning it into compiled candidate patches and a
first-flight protocol under build/audio-work/sb-impl/).

## 2026-11-10, 01:00–01:30 — camera ladder opened: the owner's decisions D1–D3, and P0 (the reset pads are two-source pads)

The owner's decisions on the camera plan (build/camera-work/PLAN.md, its two reviews; full text in the media plan's
status block). **D1:** the SC1320CS/SC820CS driver lands publicly with its register files. Their "PRIVATE … not for
publication without the user's OK" lines are notes from mzak's tooling. The files are already in his public queue
(github.com/mzakamin-hub/iceland-linux, 0002-iceland/0175) under GPL-2.0-only, and they land with the CAM0a set as
published. **D2:** the torch ceiling is stock's DT value, 500 mA per die, "as long as that is correct and it is safe".
Correct: under mainline led-max-microamp is the node's total over its two channels (leds-qcom-flash.c:772), so 250 mA per
channel, clamp code 49, the same binding as stock's overlay. Safe: not provable on paper (stock's userspace thermal
guards do not exist here; mainline has no torch timer), so it is F-L1's ramp with thermal aborts. **D3:** the strobe is
allowed at stock's 2 A / 1.28 s per die, for a camera flash; it gets its own flight. F-L1 is therefore mzak's A0143 unchanged
(it becomes 0125), kernel #67; the ceiling patch of the night plan is dropped, and the flash-thermistor witness is its
own later flight.

**P0, 01:19–01:24, on #66, read-only** (record: build/camera-work/p0/P0.md). `/sys/kernel/debug/gpio`, then, with the owner's
OK, single-byte TYPE/SUBTYPE reads through the PMIC regmap debugfs (`dd bs=9 skip=<reg> count=1` on
regmap/0-0N/registers). PMH0110 G gpio13 (front reset) and gpio14 (rear reset): TYPE 0x10, **SUBTYPE 0x12 = LV_VIN2,
two power sources**; booted as inputs, low, 10 µA pull-down, vin-0, unclaimed. The calibration pads (PMH0110 D gpio7, F
gpio9, which #66's panel drives at source 2) read 0x15 = MV_VIN3_CLK, three sources, as the plan inferred. The MCLK pads,
PMK8850 gpio1/gpio2, read 0x12 too and sit idle at vin-0. The camera bus pads, TLMM gpio4/5, are unmuxed ("egpio"); the
TLMM cam_mclk0–7 and CCI pins are idle inputs, except gpio114–116/160, which other board functions hold as plain GPIOs.
**D-RST = power-source 0**: on a two-source pad stock's 2 is rejected before any register write (pinctrl-spmi-gpio.c:524-527),
both reviewers prescribe 0 for LV_VIN2, and 0 is what Fedora's sensors run on. A0136 stays as ported, and the two-line
DT change is not needed. Left for mzak: gpio11/12 of the same PMIC are the same subtype yet sit at VIN_SEL 2, driven
high, from before Linux. So the hardware field holds a 2 there, and what stock's "2" means on these pads is still
open; it changes nothing here. Two extra reads beyond the approved list, of the same identification bytes: PMH0110 G
gpio11/12 and the MCLK pads. A format check also read SID 6 registers 0x0000–0x0001; both failed harmlessly ("XX", no
log line).

Kernel #67 (#66 + 0125) is building from 01:18 in private dirs under build/camera-work/k67 (a scratch copy of the
repo's committed scripts/ and kernel/ plus the patch; TMPDIR on disk). The stale 11-06 build set (`*-test`, 7.5 GB)
was not removed: the auto-mode classifier refused the deletion. 9.5 GB free at the start. The tablet's taint 512 at
this boot is #66's baseline (the display-clock clk_core_disable/unprepare WARNs at 0.61 s).

## 2026-11-10, 01:05–01:34 — SpeakerBoost session 1: SB-P and SB2a flown, both PASS

The reviewers' fixes went into the runbooks first (build/audio-work/sb-impl/FLIGHTS.md §16, PLAN.md §3.2/§4; device-local,
never committed). Gate G-P1 now reads MultiMedia1/2/5's vol_ctrl at max 2056, MultiMedia6 at 65535 routed only to
DISPLAY_PORT_RX_0, and no other front end in the PRIMARY_TDM_RX_0 mixer. Gate G-2a reads the attach ioctl's own return
value under strace, because the daemon's start line prints before the ioctl. The H2 host build stayed out of the
session; its block now names fresh KERNEL_WORKTREE/KERNEL_BUILD_DIR/KERNEL_OUT_DIR/BUNDLE_OUT_DIR, the boot-66 INITRAMFS
and TMPDIR on disk. Staging found three more:
- amixer 1.2.15.2 asserts on `cget numid=N` (control.c:427), so controls are read by name;
- the runbook's `tar xzf … -C /` of the empty audio-PD tree carried `usr/` and `usr/share/` entries at 0775 and would
  have re-moded both as root; the empty tree is now four `install -d` directories;
- #66's DT has no `mode-bootloader`, so `systemctl reboot bootloader` cannot reach fastboot.

Flight 0, the census at 01:17, matched the plan:
- kernel #66: uname prints the kbuild counter "#65", but the build time matches #66's metadata, and the host Image
  (0a04beb5…) is #66's;
- device package 0.2.48; topology d8f4b5f3 (8192); UCM files ee7a7fba…/9ce16826…; ADSP image stock;
- `/dev/fastrpc-adsp` the only ADSP node; sensor hub and iio-sensor-proxy active; battery 88 % and charging;
- strace installed.

Flight 1 (SB-P, the −12 dB cap back) at 01:18–01:24, PASS:
- **Install.** Topology f9bfb173 went into /lib/firmware, and both UCM files were dpkg-diverted to `*.sb-8192`, one
  line changed in each (HiFi.conf:37, OnePlus-Pad4.conf:23, 8192 → 2056).
- **The A5 wipe is simpler than the runbook assumed.** alsa-restore.service never runs on this tablet: its condition
  `ConditionPathExistsGlob=/dev/snd/control*` is unmet at 07:55:33 because the card registers about 9 s into the boot.
  So nothing stores asound.state at shutdown (the file was stale since 11-02), and only udev's 90-alsa-restore restores
  it at card add. Deleting the file is the whole wipe.
- **Boot.** A storage boot of boot_b, the owner's choice (the same image as bc8f58ef).
- **G-P1.** No asound.state. MultiMedia1/2/5 at max 2056 and MultiMedia6 at 65535, the latter only in the
  DISPLAY_PORT_RX_0 mixer. PRIMARY_TDM_RX_0's inputs are exactly MM1/MM2/MM5, and MM1 reads 2056 from the UCM pin.
  MM2 and MM5 read 8192, above their max: every volume widget starts at unity, and 0021 applies `min(gain, max)` at
  POST_PMU, so 2056 is the most that reaches the DSP. The runbook's "value ≤ 2056" sub-check was wrong for widgets that
  have never powered. The boot's only stop-pattern lines (the PDR indication at 2.9 s, `CMD timeout for [1001021]` at
  8.16 s) are identical on the 8192 boot before it (known, :1191, :2486).
- **G-P2.** T1 at 01:20:36: all six amps at MANSTATE 9 with MANSCONF set inside the tone, valid TEMPS 27–36 °C, stopcheck
  clean. The owner heard every tone, clean, with the chassis cool. The 1 s left-only and right-only tones at −30 dBFS
  were too quiet to place by ear; the owner's own GNOME Test Speakers check placed left and right correctly. The owner
  raised the chain sink from 0.77 to 1.00, the level §3.4's bound assumes, and the replay of both, left and right
  (01:23:33–45) gave 234 amp samples at MANSTATE 9 with MANSCONF set, at most 37 °C.
- **A1 baselines.** The two idle snapshots are identical; the volatile set while playing is 0x15–0x18 and 0xd0. A play
  snapshot must wait until all six read MANSTATE 9: 0.3 s into a tone from a suspended sink is too early. 7-0037 is read
  last, lands in the post-tone tail (0x12 = 0x4709, TEMPS not valid), and read 9/27 °C inside the tone itself.

Flight 2 (SB2a, the audio-PD attach with no heap DT) ran on the same boot, 01:26:55–01:32:40, PASS:
- **Setup.** The reviewed daemon (2b04a673…, hexagonrpcd 0003–0008) ran on arm64 for the first time, side-installed at
  /usr/local/libexec/iceland-sb/ beside the untouched sensor-hub binary. It ran as a transient systemd-run unit, as user
  fastrpc, under `strace -f -e trace=ioctl`, serving an empty tree (root:fastrpc 0750).
- **G-2a, the attach.** `ioctl(3, FASTRPC_IOCTL_INIT_CREATE_STATIC, …) = 0`, and at 3 s and 5 min the daemon's kernel
  stack sits in `fastrpc_internal_invoke`'s wait, the listener, not in the create. The DSP accepts the static PD
  "audiopd" on the non-secure node with pageslen 0 (E10 yes; E11 part 1).
- **The remote heap.** It came from the default CMA, as review-1 R5 read the code: CmaFree fell 28,656 → 25,600 kB (the
  3 MiB). The CMA had shown 128 kB free on the 2:49-old boot before, so a long-running boot may need the heap DT or a
  fresh boot for this attach.
- **E2 at attach.** Two calls in five minutes and no unsupported method: `remotectl.open` (served, 0) and
  `apps_std.fopen_with_env` (method 19) for `oemconfig.so`, answered "not found". Stock ships no `oemconfig.so` (not in
  odm or vendor `/lib/rfsa/adsp`, nor the dsp partition's adsp/cdsp), so the refusal is likely stock's normal case [I].
- **E12, coexistence.** Battery readable, 86 → 84 % and charging. Sensor hub and proxy active. libssc streamed light
  (27.7 lux) and gravity (|g| ≈ 9.6 m/s²) with both daemons on the one ADSP channel, and the owner saw auto-rotation
  work off the dock. The proxy's HasAccelerometer reads false while docked (its patch 0002), and `monitor-sensor` from
  ssh is refused by polkit (not the active session), so neither is a flight result.
- **Audio with the PD attached.** The GPR probe passed at the attach and at 5 min. T1 with the PD attached played
  normally: 52 samples at MANSTATE 9, at most 38 °C. stopcheck was clean throughout.
- **End (review-1 R6).** A direct reboot at 01:32:40, no stop by hand. The unit stopped in 18 ms, and the rest of the
  journal holds no fastrpc, PDR, remoteproc, q6apm or GPR line. A wcd9390 parity error and a SoundWire bus clash
  followed 30 ms later, during the session teardown. That clash line (6ad0000) appears on the boots where 0.2.29's guard
  restarts WirePlumber (boots −4, −2, the SB-P boot at 17 s and again at 266 s while the owner was in the Sound panel)
  and on none of the others, so it predates SB and is not attributed to the release. The next boot (#66, storage) came
  up clean.

The owner's end state: SB-P stays, the 2056 cap with both diversions; the device package still ships 8192, so this is
local to the tablet, and Flights 4/5 need it. The SB binary and the empty tree stay inert: no unit, nothing at boot.
Evidence is device-local under build/audio-work/sb-impl/evidence/2026-11-10/.

Found in passing:
- /usr and /usr/share on the tablet are owned ubuntu:ubuntu 0775 (pre-existing);
- the kit's `since`/`stopcheck` match a mark label as a substring, so `sb2a` resets at `sb2a-tone`.

Next:
1. **H2, the host build**, with PLAN.md §3.2's corrected block. Settle the patch numbers first: the camera session
   claims 0125 and kernel #67, so the SB plumbing 0125–0130 is renumbered after it. Free about 7.5 GB, and add H4 (0127's
   `dev_info` on a successful registration, which review-2 R2b makes mandatory for SB3) and the heap DT patch as a real
   BSD-3-Clause file (review-2 R7).
2. **Session 2:**
   - Flight 3, SB2b: the reusable 12 MiB heap with VMIDs; decide review-2 R6's recovery-disable first;
   - Flight 4, SB1-K: the whole qdsp6 module set with the plain topology;
   - Flight 5, SB3: AMDB registration through the tx topology.

## 2026-11-10, 01:38–01:58 — /usr, /usr/share and the module tree belong to the desktop user: two ad-hoc tarballs did it, not the device package

SpeakerBoost session 1 found `/usr` and `/usr/share` at ubuntu:ubuntu 0775 and left them alone. This session did the
read-only census on the tablet (kernel #66, device 0.2.48) and the host-side trace; the owner then approved the fix,
which was applied at 01:53 and verified (below).

Census (`/` to depth 3, all of /usr /etc /lib /var /opt /boot, against `dpkg-statoverride --list` and base-files):
- The eight statoverrides match, and so do `/`, /etc, /var, /boot, /opt, /root, /usr/local, /tmp, /var/tmp, /var/mail
  and /var/crash. /etc holds nothing group- or world-writable.
- **Wrong, ubuntu:ubuntu 0775:** `/usr`, `/usr/share`, `/usr/share/qcom`, `/usr/share/qcom/kaanapali`,
  `/usr/share/qcom/kaanapali/OnePlus` (five directories). And the whole module tree `/usr/lib/modules/7.3.0+`: 1,195
  paths, 251 directories at 0775 and 944 files at 0664. Their `.ko.zst` are loaded by root's modprobe/udev.
- **Wrong, minor:** `/usr/lib/modules` itself root:root 0775 (no user can use the group bit); the drop-in directory
  `/usr/lib/systemd/system/serial-getty@ttyGS0.service.d` root:root 0775 (the device package carries it at 0755; who
  made it 0775 is not found, its birth time 2026-09-16 08:13 being a pre-sync boot clock); three backup files in /var/backups/iceland
  ubuntu-owned 0664.
- Ubuntu's own, not defects: sssd, tss, snapd assertions 0664, /var/lib/AccountsService 0775, /var/log root:syslog
  0775, /usr/share/ppd/custom, /var/lib/BrlAPI 1777, gdm3's seat0 uid.
- The user `ubuntu` has passwordless sudo, so this takes nothing from the owner; it is hygiene against anything running
  as `ubuntu` without sudo (a browser, a build) that could now add a file under /usr or replace a module root loads.

**Cause 1, the five directories: the sensors rung's `dsp-tree.tar.gz`.** The host tarball (out/dsp-tree.tar.gz, made
2026-11-07 23:15 from make-dsp-tree.sh's output by the unprivileged builder) begins with the entries `usr/`,
`usr/share/`, `usr/share/qcom/`, `usr/share/qcom/kaanapali/` and `.../OnePlus/`, all jstockdale/jstockdale 0775 (`mkdir
-p` under umask 0002), mtime 23:08:57. Uid 1000 is `ubuntu` on the tablet. The S-series notes' S2 runbook says "unpack
/var/tmp/dsp-tree.tar.gz to / (root; then chgrp -R fastrpc + chmod …)". tar run by root applies every entry's owner,
mode and mtime, ancestors included. The evidence, since the command itself is in no log (the tablet's auth.log has no
sudo line but a heartbeat loop's between 2026-11-07 23:10 and 2026-11-08 00:07, the stretch before the 00:04 incident):
- `/usr`, `/usr/share/qcom` and `/usr/share/qcom/kaanapali` carry mtime 2026-11-07 23:08:57.000000000, a whole second,
  where the host staging directories read 23:08:57.274: a tar-restored mtime, not a write on the tablet;
- `/usr/share/qcom`, `kaanapali` and `OnePlus/iceland` have the same birth time, 2026-11-08 00:03:26.376: one extraction
  created all three;
- the leaf was fixed and the ancestors never were: auth.log 2026-11-08 01:03:52 holds `chown -R root:fastrpc` and the
  0750/0640 `find … chmod`, all on `…/OnePlus/iceland` only, and the boot-time tmpfiles `Z` line covers the same subtree.
  That is why the leaf is root:fastrpc 0750 and its parents are ubuntu:ubuntu 0775.

**Cause 2, the module tree: `tablet-modules-7.3.0+-kernelNN.tar.gz`.** These host tarballs (entries `lib/modules/7.3.0+/…`
at jstockdale 0775/0664, made by no script in the repo) were unpacked as root onto the tablet. The tree's directory and
file mtimes are 2026-11-04 22:03–22:04, whole seconds, the kernel #49 tarball's; five modules (nt36536_ts, the pogo
keyboard, the three sc8547) and every `modules.*` file depmod writes are root-owned from later hand installs and
depmod runs. The 0775 on `/usr/lib/modules` itself (root:root, whole-second mtime from 10-30, the image's date) is what the
rootfs build's module stage (build-ubuntu-rootfs.sh) and the overlay merge (build-rootfs-image.sh) produce: they force
`--owner=0` but keep the builder's modes.

**Not the cause: the device package.** build-device-package.sh already uses `--root-owner-group` and pins 0755/0644;
the 0.2.48 deb has 54 directory entries, all root/root 0755, and the tablet's copy has the same sha256 as the host's.
Installing 0.2.48 at 22:15 on 11-09 left `/usr` at 0775 and the serial-getty drop-in directory at 0775: dpkg keeps the
metadata of a directory that already exists, so no package version will repair this, and none caused it. The rootfs
overlay shows no group-writable directory within four levels.

**Fix on the tablet (applied 01:53 with the owner's go).** Metadata only, ctime moves and mtime does not; the SpeakerBoost paths
(`OnePlus/iceland-audiopd`, /var/tmp/sb, /usr/local/libexec/iceland-sb) are not named, and `OnePlus` is changed without
`-R`, so the root:fastrpc 0750 children stay as they are:
```
sudo chown root:root /usr /usr/share /usr/share/qcom /usr/share/qcom/kaanapali /usr/share/qcom/kaanapali/OnePlus
sudo chmod 0755      /usr /usr/share /usr/share/qcom /usr/share/qcom/kaanapali /usr/share/qcom/kaanapali/OnePlus
sudo chown -R root:root /usr/lib/modules
sudo find /usr/lib/modules -xdev -type d -exec chmod 0755 {} +
sudo find /usr/lib/modules -xdev -type f -exec chmod 0644 {} +
sudo chmod 0755 '/usr/lib/systemd/system/serial-getty@ttyGS0.service.d'
sudo chown root:root /var/backups/iceland/*.prev /var/backups/iceland/nt36536_ts.ko.zst.42
sudo chmod 0644      /var/backups/iceland/*.prev /var/backups/iceland/nt36536_ts.ko.zst.42
```
After it, anything that copies into /usr/lib/modules as `ubuntu` needs sudo, as the depmod step already does.

Verified on the tablet afterwards, by a fresh census and not by the script's own report: the five directories, the
drop-in directory and `/usr/lib/modules` are root:root 0755; the module tree has 0 paths that are not root:root with
directories 0755 and files 0644 (1,196 before); nothing under /usr or /var/backups has a uid or gid of 1000 or more;
`/usr` still has its tar-restored mtime 23:08:57.000, so only ctime moved; `OnePlus/iceland` and `iceland-audiopd`
are still root:fastrpc 0750 with unchanged mtimes, and /var/tmp/sb and /usr/local/libexec/iceland-sb are untouched;
no failed unit, `systemctl is-system-running` = running, the sensor hub and the proxy active, `modinfo` resolves a
module, `depmod -n` clean. The two ubuntu-owned files left in /var/crash are apport's, owned by the user whose process
crashed, as Ubuntu makes them.

**Fix in the repo (committed, host only).**
- scripts/pack-tablet-tree.sh packs a staged tree for a root extraction: leaf paths only (it refuses fewer than three
  components, so no system directory is ever an entry), `--owner=0 --group=0 --numeric-owner --mode=go-w`, then verifies
  the finished archive (root-owned, no group/other write, no entry outside the named paths). The install line is
  `tar -C / --no-overwrite-dir -xzf`, which keeps the metadata of directories that already exist.
- scripts/make-dsp-tree.sh now ends by calling it for `iceland/`, so `out/dsp-tree.tar.gz` is regenerated clean. The
  faulty out/dsp-tree.tar.gz was repacked at 01:57 from the staged tree (manifest verified before and after: 553 files,
  563 entries, root-owned, no ancestors, 0600). The tablet's /var/tmp/dsp-tree.tar.gz, the old copy (ubuntu-owned 0664, holding
  this unit's calibration), was removed at 01:59 on the owner's word; nothing referenced it and the installed tree
  (553 files) is untouched.
- build-ubuntu-rootfs.sh (module stage) and build-rootfs-image.sh (overlay merge) gained `--mode=go-w`, so the next image
  has `/usr/lib/modules` at 0755.
- tests/check-pack-tablet-tree.sh builds the umask-0002 tree and proves the archive; it also ran against the real
  dsp-tree (563 entries) and modules-root (1,211 entries) into scratch.

**For the sessions that install trees (camera #67, SpeakerBoost H2):** any module or file tarball extracted as root
needs `pack-tablet-tree.sh` and `--no-overwrite-dir`; the old `tar -czf … lib` form re-owns `/usr/lib/modules/7.3.0+`
again, whatever the tablet's state is by then.

## 2026-11-10, 10:00 (found 15:40) — the audio PD stopped answering after a logout and re-login (#67 boot); fixed by a reboot

The owner reported no sound. The tablet was on kernel #67 (`#1 … Tue Nov 10 01:57:42`), booted at 02:42. The card was
present and the ADSP running, but WirePlumber had no ALSA sink or source.

What happened, from the kernel log and the journal:
- **09:59:40** the desktop session was logged out; the owner logged back in at 09:59:46.
- **09:59:41–09:59:50** the gdm-greeter's own PipeWire, filter-chain and WirePlumber started and held the card, then
  stopped once the owner's PipeWire was up (09:59:48).
- **10:00:01** (uptime 26,247 s) the APM stopped answering: `CMD timeout for [1001004]` (GRAPH_CLOSE), then `[1001003]`
  (GRAPH_STOP), then `qcom-prm` timeouts for `[1001010]` and `[100100f]` (hardware-resource release and request),
  18 timeouts until 10:01:15.
- That gave `No graph found with id 0` (the card dead for the rest of the boot), `lpass-lpi-pinctrl … failed to enable
  clk … -110`, SoundWire 7630000 "link failed to connect", WCD capture `-61` errors with WARN traces in
  `swrm_runtime_suspend`, and at 10:01:07 WirePlumber's "Failed to create …HiFi__Speaker__sink" and "…HiFi__Mic__source".

What still worked: battmgr (battery 100 % and charging), the sensor hub (libssc light 87 lux), no PDR, no remoteproc
event. No SpeakerBoost daemon ran on that boot. The topology was the plain 2056 build (f9bfb173), and the loaded qdsp6
modules were #66's (snd-q6apm ae62dc93…). None of the five boots before has these timeouts, and nothing in the docs
records the APM hanging at a graph close before. Unknown: whether the logout → greeter → re-login handover alone causes
it (a repeat on a known kernel would tell), or whether #67 has a part in it.

The owner chose a reboot at 15:44. Audio came back: the speaker sink, the chain sink as the default, only the two known
boot lines, battery 99 %, sensors up. That plain reboot came up on #67, not #66: boot_b's first 100,663,296 B hash to
3492407e…, not boot-66's bc8f58ef…, so boot_b was re-flashed outside this session; the flash is the camera track's to
record.

Evidence is device-local under build/audio-work/sb-impl/evidence/2026-11-10/k67-apm-hang/. Next for the audio track:
log out and back in once on purpose, with `dmesg -w` running, to see whether the handover reproduces the hang.

## 2026-11-10, 01:36–15:46 — F-L1 and F-L2: the rear flashlight works (kernel #67 flashed, device 0.2.49–0.2.51)

**Build.** The host was shared with another -j8 kernel build and a qemu job (projected 2.3 h), so #67 was built natively
on the tablet at the owner's suggestion (SpeakerBoost session's OK; the owner's go for `apt install clang lld llvm flex
bison` — the host's own compiler, Ubuntu clang 21.1.8-6ubuntu1). The source was the host's scratch worktree
(camera-work/k67: Perpetua b7d639cfb282 + 0001–0124 + 0125), built under /var/tmp/k67 with `LOCALVERSION=+` (no git
metadata there, and setlocalversion only appends the plus from git) in 14.5 min. Gates (c-series/kernel-67/bundle-67.sh):
the config equals #66's except four toolchain probes (CC_CAN_LINK=y, PAHOLE_VERSION=0, no PAHOLE_HAS_BTF_TAG /
PAHOLE_HAS_LANG_EXCLUDE; nothing depends on them in this config, no BTF); all 946 modules byte-identical to #66's once
`.note.gnu.build-id` is removed (modcmp-67.sh — the linker hashes the debug info, which carries the build path, into the
note before the install strips it; the normalisation was fixed before the flight); the normalized DTB diff against #66
is exactly the 16 lines of led-controller@ee00, no new dtc warning, and the host-built DTB is byte-identical
(0416971446fbcc7e); the DTB sits verbatim in the Image and the bundle, #66's in neither. Bundle boot-67-3492407e.

**F-L1, RAM boot 02:10 (owner present).** G1/G2: leds-qcom-flash bound to pmic@1 led-controller@ee00, yellow:flash-0 and
white:flash-1 with max_brightness 255 and the flash class at stock's limits (max_flash_brightness 2000000,
max_flash_timeout 1280000); census and the kernel's warning set equal to #66's (8+8 display-clock WARNs, 10 SMMU faults,
taint 512). The warm die (yellow:flash-0, channels 1+4) lit at every step and went dark at 0: 10, 40, 100 (60 s), 200,
300 and 500 mA (10 s, the ceiling), the driver's "allowed flash current" equal to the request each time (no derating),
STATUS1/STATUS2 0x00, battery discharge up by 0.05/0.10/0.27/0.46 A at 100/200/300/500 mA, the warmest board thermistor
+0.8/+1.1/+1.9/+2.2 °C; the owner: "nice and bright", "not too hot". **The white die is not fitted**: with led-1 lit
nothing shows, the battery current does not move, and the PMIC's STATUS1 reads 0x28 = the odd per-channel bits of
exactly channels 2 and 3 (Qualcomm's downstream driver calls this register the channel open/short status; mainline
decodes only the even, short-circuit bits, so flash_fault stayed empty); the register dump shows the driver programming
both dies identically (ITARGET 3 per channel, CHAN_EN 0x09 vs 0x06, module enable). The owner sees one element in the
flash window. The off-hook (a transient unit's ExecStop) turned a lit die off; a plain `systemctl reboot` with the LED lit
and no hook left it dark through the reboot (a warm reset clears the flash module). Owner decisions: drop led-1 (patch
written and compiled, its DTB differs from #67's by the seven led-1 properties only; it flies with the next kernel);
the torch default at the slider's middle, 250 mA (brightness 128), auto-off 10 min (2 min at or above 300 mA), the slider
to the 500 mA ceiling.

**Flash.** The owner flashed boot_b at 02:42 (flash-67.sh: boot_b only; boot_b = 3492407e, boot_a untouched 1f11e2c6,
0 failed units, both LED devices, the DDR floor 2500000). No module step (identical modules).

**F-L2, 02:45–09:59.** logind's SetBrightness on the user's display session works from the desktop user with no polkit
prompt; "session/auto" is refused from ssh ("no seat") and works from inside the user manager. Device package 0.2.49
(the Quick Settings extension, /etc/iceland/torch.conf, the system-sleep and system-shutdown off-hooks, the `iceland-torch`
command and a "Flashlight" launcher; build-device-package.sh now sets 0755 on usr/bin and the systemd hook directories,
which skip a non-executable file silently). The owner's GNOME account had user extensions off; with the owner's OK,
disable-user-extensions=false and the extension added to enabled-extensions. Gates: the tile turns the torch on at 250 mA
and off, the 1-min test auto-off fired, the slider covers 10–500 mA; 0.2.50 smoothed it (one logind call in flight, the
latest value wins, 40 ms rate, and the read-back no longer moves the slider under the finger: 117 steps in a sweep, a
median 61 ms apart — "super smooth"); lock turns it off (02:55:15, in the same 0.2 s sample as LockedHint). **Logout
failed**: GNOME does not disable extensions when the shell exits, so the torch stayed on (at 370 mA) and its auto-off
timer died with the shell; turned off by hand at 02:56. 0.2.51 adds iceland-torch-guard (root, independent of GNOME):
both dies off on a seat0 active-session change, on PrepareForSleep/PrepareForShutdown, and after torch.conf's auto-off
(+30 s grace) as a backstop; the re-test passed (09:59:40 "torch off (seat0 active session changed)"). torch.conf back to
the packaged 10 min (`dpkg --verify` clean). Not testable here: suspend with the torch on (the sleep hook and the
guard's PrepareForSleep path are in place).

**Audio, for the SpeakerBoost track.** Sound was lost at 09:59:53, 13 s after that logout/login: qcom-apm/qcom-prm GPR
"CMD timeout" (opcodes 1001004/1001003/1001010/100100f), then q6apm-dai "No graph found" and ASoC −117 on MultiMedia1;
the boot had only its usual single 1001021 timeout before. Seven hours after the last package install (02:58), with SB-P's
topology and UCM pins on the rootfs; the owner rebooted at 15:44 and the speakers are back on #67 from boot_b.

Next rungs: F-L1s (one strobe at low current, then stock's 2 A / 1.28 s, on #67); the led-1 drop and the
flash-thermistor witness as their own DT-only RAM boots (the next free kernel numbers; #68 is SpeakerBoost H2's) before
any long soak above 100 mA; CAM0a once G0 is redone on its bundle (P0 done: reset pads at source 0).

## 2026-11-10, 15:49–15:53 — the logout hang, repeated twice on purpose: not reproduced

On #67 from boot_b (rebooted 15:44), with dmesg and the journal recorded live from the host and the torch off, the
owner logged out and back in twice.
- **Round A** (15:51:45–15:52:00), nothing playing. The greeter's PipeWire took the card at 15:51:46, the owner's
  started at 15:51:58, and the greeter's stopped at 15:52:00.
- **Round B** (15:52:54–15:53:11), Chrome playing through the chain sink at logout, closed by the logout and playing
  again after the re-login.

Both times the DSP kept answering. There was no `CMD timeout` beyond the boot's known `[1001021]`, the sink and source
came back, the silent mic probe opened and closed a graph 20 s after each handover, and the owner heard sound. The only
kernel lines were the known SoundWire 6ad0000 clash (with one wcd9390 parity error) at the re-login.

So the handover has run four times on #67 and hung once: at 02:55 (torch lit, no hang), at 09:59 (torch lit, hang),
and in A and B (torch off, no hang). Neither an open stream nor the torch is sufficient. It looks like an intermittent
race at the APM. Until it is understood:
- no logout or user switch during an SB flight;
- if it recurs, keep the boot as it is for evidence before the reboot.

Evidence is in build/audio-work/sb-impl/evidence/2026-11-10/logout-repro/.

## 2026-11-10, 15:55–16:17 — SpeakerBoost session 2: SB2b, SB1-K and SB3 flown, all PASS

**Inputs.** The H2 host build (sb-impl/PLAN.md §3.3; built 01:54–03:30 on the USB NVMe at the owner's choice) is kernel
#68, numbers provisional:
- #66's series (0001–0124);
- 0126–0131, the SpeakerBoost qdsp6 plumbing, renumbered from sb-impl's 0125–0130 and with the AMDB success
  `dev_info` (H4) folded in;
- 0132, the ADSP FastRPC remote heap: 12 MiB, reusable, `qcom,vmids = <0x16 0x25>`, BSD-3-Clause, Fedora 0170 (mzak)
  credited.

The camera track's 0125 is not in it. Gates:
- `.config` = #66's;
- System.map byte-equal up to `__dtb_start`, with only init data shifted after it (every per-cpu, `.data` and `.bss`
  symbol at #66's address);
- `.text` byte-identical;
- Module.symvers equal apart from one new qdsp6 export;
- the DTB rebuilt without 0132 = #66's 36da8dfa…;
- the 15 qdsp6 modules at #66's vermagic, `intree=Y`.

Boot image `boot-68-9466ef4c.img`. Before the flights, the kit's mark matching was fixed (a label no longer matches a
longer one), `sb-qdsp6.sh` was written for the module swap, and Flight 4's baselines were taken on #66 and #67 (equal).

**Flight 3 (SB2b, the remote heap), 15:57–16:03, PASS.** A RAM boot of boot-68; the owner caught fastboot with
Volume-Down through a restart, because a power-off with the cable in boots straight back up.
- Boot gates: `Reserved memory: created CMA memory pool at 0x00000000fec00000, size 12 MiB` (reusable,
  0xfec00000–0xff7fffff). The ADSP node reads "assigned reserved memory node adsp-rpc-remote-heap", and "no reserved
  DMA memory" remains only for the cdsp. CmaTotal 45,056 kB (+12,288).
- ADSP recovery was disabled for the boot (the owner's call, review-2 R6).
- The attach under strace: `INIT_CREATE_STATIC = 0` with the heap SCM-assigned to the DSP (pageslen 1, no "Failed to
  assign memory"). E11 part 2 answered.
- The PD made the same two calls as SB2a. Battery, sensor hub, libssc light and accelerometer, the mic probe all
  normal, and the ADSP alive at 5 min.
- The tone was heard clean ("not very loud", as the cap intends).
- The release at the reboot logged nothing on the DSP side.

The temperature gate was reworded. The six dies read 35–44 °C at the tone's first sample, with the board at 43–45 °C
(CPU) and 36 °C (battery), against 27–36 °C in session 1; the die follows the board. The gate is now the rise from
onset (≤ 5 °C, here 0) plus an absolute 60 °C ceiling.

**Flight 4 (SB1-K, the H2 qdsp6 set on the plain topology), 16:06–16:08, PASS.** Storage boot of #67, the owner's
choice; #67's audio baselines equal #66's.
- `sb-qdsp6.sh install` backed up /lib/modules/7.3.0+ (tablet and host), installed the 15 files, ran depmod, and
  proved that exactly those 15 differ from #66, each the H2 build's. The tree had been #66's exactly, 946 modules.
- G-K: `q6apm_amdb_register_modules` present in `[snd_q6apm]`; mixer controls identical (224, 5fa536c2…); the
  q6apm/GPR boot set identical (4 lines, 335b5adf…); no load-time plumbing message.
- Mic probe fine. Tone clean, no distortion; 44 °C at most, 1 °C rise.

**Flight 5 (SB3, AMDB registration of tfadsp_tx), 16:09–16:16, PASS.** The tx-stage topology (1a1050c6…,
device-local), then the wipe and a storage reboot.
- G-3: `device25.tfadsp_tx1: module 0x1700b912 registered with the AMDB` at 8.18 s. The DSP accepts
  AMDB_CMD_REGISTER_MODULES in-band from the kernel's APM port (E3).
- No AMDB, 0x0100101e or topology error. The card present with the new `MultiMedia7 Capture` (00-06), which nobody
  opened.
- The SB daemon, started afterwards as a monitor, logged no file request in 5 minutes: registration does not load the
  `.so` on the shipped SPF either (E3b).
- Tone clean; 45 °C at most, no rise. Battery and sensors fine.
- Rollback (X16): plain-2056 back, the wipe, a reboot. The next boot has no MM7 and no AMDB line.
- The owner keeps H2's qdsp6 set installed: inert on the plain topology (Flight 4), and SB4's starting point.

**Two side findings during Flight 5:**
- **GNOME Shell crashes with SIGSEGV when a torn-off Chrome tab is dragged back into its window** (16:13:47, 16:14:40,
  16:15:26). The owner narrowed it to the re-dock and repeated it at about 16:18 on the next boot, plain topology and
  no SB topology, so SB is not the cause. The log keeps a one-frame JS stack (`ui/init.js:20`), so the fault is native,
  in mutter's Wayland drag-and-drop. There is no core dump (no coredumpctl). It is not on the five boots before, but
  those may have had no tab re-dock. Suspect to rule out first: the torch quick-settings extension
  `iceland-torch@ubuntu-oneplus-pad-4`, enabled since 0.2.51. The owner's call is to fix it after the DSP work.
- **The audio DSP survived all three crash logouts.** That makes five clean handovers against this morning's one hang.
  One `CMD timeout for [1001002]` (GRAPH_START, "Failed to start APM port 24", −110 on PRIMARY_TDM_RX_0) came at
  16:16:18. The owner had logged in at 16:16:10, and the rollback's reboot was issued at 16:16:12.6, 0.7 s after the
  owner's PipeWire started, so the GRAPH_START was sent during the shutdown teardown. Inconclusive, and not counted as
  a second hang.

**End state.** #67 on boot_b; SB-P (plain-2056, both UCM diversions); H2's 15 qdsp6 modules; the inert SB daemon and
its empty tree. Backup of #66's module tree: `/srv/ubuntu-iceland/backups/tablet-modules-7.3.0+-pre-sb1k-20261110-1606.tar.gz`.
Evidence is device-local under build/audio-work/sb-impl/evidence/2026-11-10/.

**Next.**
1. Land 0126–0132 in kernel/patches (the numbers and #68 are the owner's go).
2. Host work for SB4: the TX-link DT patch (`PRIMARY_TDM_TX_0` link, codec, `dai@19`; X6), the `vi-capture` topology
   stage (TDM source → LOG → MM7, no Goodix code), and the E19 decision (which Re25 path SB5/SB6 use).
3. SB4a: the first V/I sense capture with plain modules (E4, the word layout).
4. SB4b: tfadsp_tx in the TX graph, the first Goodix code on the DSP, with the tree `--with tx`.

## 2026-11-10, evening — the touch tab tear-off crash: Ubuntu's mutter missing an upstream NULL check (+pen4)

The owner's report: dragging a tab out of a window and back into its tab bar by touch crashes GNOME; the mouse does not.
The apport core from 16:14:40 (read with the +pen3 debug symbols) says: SIGSEGV in `touch_can_grab_surface+8` of
libmutter-18, reached from xdg-activation (`activation_activate` → `token_can_activate` →
`meta_wayland_seat_get_grab_info` → `meta_wayland_touch_find_grab_sequence`) with a touch sequence whose
`focus_surface` is NULL. Ubuntu's 50.1-0ubuntu2.5 has upstream's focus/current touch-surface split but not the fix that
followed it: upstream main commit 13ed6cae "wayland/touch: Do not crash on empty focus surface" (Alessandro Astone,
2026-10-23). Our three pen patches do not touch that file; the torch Shell extension was installed but not enabled; the
flash LED driver has no path into the Wayland touch code. Backported as mutter +pen4 (packaging/mutter/0004, README
section) — built on the tablet; install at the owner's go, effective at the next login. A research agent had found the
backtrace before the account's spend limit stopped it; the rest was done here.

## 2026-11-10, 16:40–16:59 — a third "DSP does not answer" case after a USB unplug; torch and USB-C ruled out as triggers on their own

**The case.** On #67 (up since 16:16, H2's qdsp6 set, plain-2056), during the flashlight session's strobe flight
(reads only at that point), the owner unplugged the USB cable.
- At 1410.47 s a wcd9390 (sdw:2:0:0217:010e) "Parity error detected".
- 60 ms later a speaker GRAPH_START went out and was never answered: `CMD timeout for [1001002]`, "Failed to start APM
  port 24", −110 on PRIMARY_TDM_RX_0. PipeWire logged `snd_pcm_start: Connection timed out`.
- At 1411.2 s battmgr reported the unplug ("PD source stayed at 196000 uV").
- From then on, every first start after the sink went idle timed out after 5 s, and PipeWire's immediate retry then
  played. The owner heard Chrome, and all six amps were at MANSTATE 9. Two silent mic probes recorded nothing, each
  with a timeout.

There were no PRM timeouts and no "No graph found" latch, so this is milder than the 10:00 case. A reboot cleared it.

**The flash-LED hypothesis.** It came from the two clear cases following an LED write: the torch guard switched a lit
torch off at 09:59:40.67, and there was a refused strobe attempt at about 16:39:50. The five clean handovers had no LED
write (the guard writes only to lit LEDs).

**Tested on a fresh #67 boot (16:51–16:59), the owner's go.** A silent mic probe was taken only once the speaker PCM was
`closed`, since the failing operation is the first start after idle. Probes 1–12 all recorded and none timed out:
- torch on/off at level 5 (≈ 10 mA) for 5 s;
- torch on/off at level 192 (≈ 370 mA, this morning's level) for 5 s, pmh0101-thermal 37 °C after;
- a USB-C replug, then several plug and unplug events (PD source lines at 434–460 s), with the known SoundWire clash at
  the plug-in.

One probe in the middle of the cable events recorded an empty file, with no DSP timeout and no PipeWire line,
probably the mic node being rebuilt.

So neither the torch path nor a USB-C cable event triggers the hang by itself.

**Still untested:**
- **flash (strobe) mode**, the 16:39:50 case: the flashlight session's strobe ladder with a probe after each strobe
  settles it;
- **long uptime**: 7 h before the 10:00 case;
- the coincidence of a cable or codec-bus event with a graph start inside the same ~100 ms, as at 16:40.

Rule kept: an SB flight stops at the first `CMD timeout` and is not judged on that boot. Evidence is in
build/audio-work/sb-impl/evidence/2026-11-10/k67-apm-1640/.

**Correction (16:59 entry, from the flashlight session's exact record).**
- The 16:39:50 "refused strobe attempt" ran at 16:40:09.66, 14 s after the first GRAPH_START that got no answer
  (≈ 16:39:55.9). It wrote nothing: reads of the PMH0101 flash block, the temp alarm, the ADC and battmgr only.
- Nothing touched the tablet between 16:38:43.88 and 16:40:09.66.
- All LED register writes on that boot (strobes S1–S4, 16:42–16:44) came after the hang.
- iceland-torch-guard writes 0 to both LEDs on every trigger. Only its log line depends on a lit LED, and regmap skips
  unchanged values. So the clean handovers did write, with no register change.

The flash-LED hypothesis is withdrawn. Of the three cases, only 09:59:40 had a real LED transition (a lit 370 mA torch
turned off), and the 16:54 test repeated exactly that with no hang. What the clear cases share is **a graph operation
coinciding with codec-bus activity on LPASS**:
- at 16:39:55.8 the wcd9390 (USB-C audio mux) parity error from the unplug, then a speaker GRAPH_START 0.1 s later;
- at 10:00 the session handover, whose WirePlumber restarts the SoundWire 6ad0000 clash also accompanies.

In the 16:57–16:58 cable test no graph started within a fraction of a second of a cable event (each probe ran 2 s or
more after it). That leaves the coincidence itself untested. The morning case's PRM timeouts (hardware-resource
release/request, the LPASS clocks) make a clock-vote conflict inside the DSP the next thing to look at. A test would
start a tone or probe at the moment of an unplug.

**Confound for the 16:39 case (from the top session).** From 16:37:30 to about 16:40:30 a full mutter package build ran on
the tablet itself (`dpkg-buildpackage`, parallel = nproc, the +pen4 backport for the gnome-shell touch-DnD crash): all
CPUs saturated and the UFS busy. A host-side agent also read /var/crash and ran gdb on the tablet around 16:2x,
read-only. Neither changed display, audio, LED or module state. So the GRAPH_START at 16:39:55.9 met a USB unplug, a
codec-bus parity error **and** a fully loaded system. The failure outlasted the load: first starts after idle at 16:47,
16:48, 16:49 and 16:50 still timed out with the build finished, until the 16:51 reboot. So load can at most be part of
the trigger, not what kept the audio PD degraded. A reproduction attempt should vary load as one variable: the
coincident start under idle CPU first, then under a parallel build.

**Strobe mode ruled out (17:01–17:12, the flashlight session's F-L1s on the 16:51 boot).** Nine strobes ran on
yellow:flash-0: 100 mA for 50 ms and 1.28 s; 250 mA, 500 mA, 1 A, 1.5 A and 2 A for 200 ms; then 2 A for 640 ms and
1.28 s. A 100 mA torch check followed. The silent mic probe from idle after every step recorded 447–549 kB, with
0 timeouts. Codec-bus events also met graph starts three times without a hang: a wcd9390 parity error at 17:03:58.97,
a 6ad0000 SoundWire clash at 17:04:41.74, and both at 17:08:52.6, each at a probe's mic start. So none of these
triggers the audio-PD failure on its own: the flash LED (torch or strobe), a USB-C cable event, a codec-bus event at a
capture start. What 16:39 had and none of these did is a **speaker** start (PRIMARY_TDM_RX_0) at the moment of an
unplug on a fully loaded system. The 10:00 case adds 7 h of uptime and a session handover. Data: the camera track's
build/pps-work/c-series/kernel-67/fls-data/boot-1651/.

## 2026-11-10, 16:38–19:21 — F-L1s (the strobe) passes; kernels #69 (led-1 dropped) and #71 (the flash thermistor) flown, #71 flashed

**F-L1s, the strobe, on the flashed #67** (camera track; kit build/pps-work/c-series/kernel-67/fls-kit.sh, runbook
fls-67.md, data fls-data/). One variable: software strobes of the warm die (yellow:flash-0) through the LED flash class.
The kit times nothing itself; the PMIC's safety timer must end each pulse, with a software backstop behind it. It polls the
flash status registers (0xee06–0xee09 on regmap 0-01, ~4 ms) and takes "hardware end" as the moment 0xee09 shows the
timeout bits of channels 1 and 4 (0x41). It aborts on any STATUS1/STATUS2 bit or a thermal limit, enforces the ladder's
order and cool-downs, and stops after a failed or unconfirmed step. It was tested on the host against a fake sysfs and a
simulated timer first. The first run (boot of 16:16) passed S1–S4 and was paused at the SpeakerBoost session's request:
that boot had lost audio at 16:39:55.9, 0.1 s after the owner unplugged the USB cable and two minutes before the first
light (the SB entries above; no flash-LED write preceded it). The full ladder ran on the boot of 16:51, 17:01–17:11, with
SB's silent mic probe after every step:

| step | request | hardware end | allowed | battery in flash | probe |
|---|---|---|---|---|---|
| S1 / S2 | 100 mA, 50 ms / 1280 ms | 62 / 1218 ms | 100 mA | - / (noise) | 524 / 520 kB |
| S3 / S4 | 250 / 500 mA, 200 ms | 202 / 203 ms | as asked | - | 537 / 549 kB |
| S5 / S6 / S7 | 1 / 1.5 / 2 A, 200 ms | 203 / 203 / 202 ms | as asked | - | 533 / 533 / 447 kB |
| S8 / S9 | 2 A, 640 / 1280 ms | 618 / 1217 ms | 2000 mA | +2.26 / +2.34 A | 537 / 528 kB |

flash_fault read `flash-timeout-exceeded` after every pulse, STATUS1/STATUS2 stayed 0x00 in every sample, pmh0101-thermal
never left stage 0, the board thermistors peaked +1.8 °C (after S9), and every probe had 0 CMD timeouts. The owner saw a
short blink at S1, about 1.3 s at S2, and S8/S9 ending by themselves with nothing odd. The timer counts (n + 1) × ~9.5 ms
(n = timeout / 10 ms, 7 bits), so stock's "1.28 s" is 1.22 s here, and the backstop was never needed. A torch
spot-check afterwards shows the flash-mode settings do not leak into the torch (IRES back to 0x0f, ITARGET 9 = 100 mA).
Not covered: a strobe at low battery or with the charger in, rapid repeated flashes, and the camera stack's hardware-
strobe path.

**#69 = #67's tree + 0133 (led-1 dropped).** Built incrementally in #67's native tree on the tablet
(c-series/kernel-69/tablet-build-dt.sh: the source checked against #67's tarball with `tar -d` apart from the board DTS;
#67's config; only the DTBs and the link may rebuild, and exactly 8 objects did, in 16 s). It was **not** built from the
repo head, which carries SpeakerBoost's 0126–0132 since 924a28a, so one variable. Gates (bundle-dt.sh, against #67's
tablet build):
- config and all 946 modules byte-identical;
- the normalized DTB diff = the 7 led-1 lines;
- the DTB byte-identical to a host kbuild of the same source (8a940785);
- System.map identical through `__dtb_start`;
- bundle boot-69-6cf67cce.

RAM boot 17:20: only yellow:flash-0 (no white:flash-1), census = #67's on the same module tree (with SB H2's qdsp6 set),
torch tile and slider over levels 1–255 (ITARGET up to 0x31, channel enable 0x09, status clean), one strobe, SB probes clean.
The Quick Settings tile was missing at first: GNOME's `disable-user-extensions` had gone back to true (probably after the
shell crashes of 16:13–16:19, the mutter bug above), and the owner had it set to false again. The owner flashed #69 to boot_b at 17:27
(flash-69.sh, boot_b only). With led-1 gone, nothing writes channels 2/3 any more, so their registers keep the reset or
bootloader values (timer 0x93, flash resolution). Their channel enables stay 0.

**#70 = #69 + both stock flash thermistors (draft of 0134), RAM boot only, 17:41.** The SVOOC pump bound as before, its
four channels reading as on #69 (the review's C4 gate). flash_therm (0x14a) reads 36.6 °C and follows the LED:
- +2.5 °C after 60 s at 100 mA;
- +5.1 °C after 60 s at 250 mA (+3.7 °C in the first 11 s, then levelling off around +5.5 °C);
- back after off;
- no abort, SB probes 217 / 541 / 467 kB, 0 timeouts.

**cam_flash_therm (0x145) reads open:** a constant -40.96 °C, the bottom of the table. The raw code is 0xffcd of 0xffff,
so above 100 MΩ against the 100 kΩ pull-up, and it stays put while the LED is hot. The DT matches stock's
(the same reg, ratiometric, 200 µs; stock adds only `qcom,adc-tm-type`, and its ADC pinctrl does not touch PMH0101).
The SID and the scaling are proven by 0x14a beside it. Open question: either nothing is fitted on PMH0101's AMUX2_THM
input on this unit, or the dedicated THM inputs need a setup stock does elsewhere. The next test is a diagnostic DT with
stock's other PMH0101 THM channels (0x144, 0x146–0x149, 0x14b). Owner: treat it as not fitted for now and revisit before
a release.

**#71 = #69 + 0134 (0x14a only), 18:10 build, RAM boot 19:08, flashed 19:20.** Gates against #69:
- config and modules byte-identical;
- the DTB diff = the 4 channel@14a lines;
- the DTB = the host kbuild e621eee3;
- System.map identical through `__dtb_start`.

On the RAM boot the census matched #69's, with 7 thermistor channels and the SVOOC pump bound. flash_therm drifted 28.7 → 30.3 °C in
2 minutes with the torch off: a fresh boot's warm-up, beyond the sheet's 1 °C, so recorded as a deviation (the same
node as #70's). The torch checked, the probe was clean, and the owner flashed boot_b (flash-71.sh).
- **boot_b = boot-71-bdecf6d6** (sha256 bdecf6d6a3f68286…, read back), boot_a untouched.
- Post-flash: extension active, guard active, SVOOC bound, probe 561 kB, 0 timeouts.
- Running: `#4 SMP PREEMPT Tue Nov 10 18:10:12 PST 2026`, release 7.3.0+, the module tree unchanged (no install).

Open: 0x145; a flash_therm-based cutoff (nothing acts on the thermistor yet: the torch's protection is still the
auto-off and the guard); torch soaks above 100 mA (now possible: 250 mA levels off near +5.5 °C, so 500 mA may sit near
stock's 46 °C flash limit; the 2-minute auto-off at ≥ 300 mA stays until a soak says otherwise).

## 2026-11-30 — kernel #72 (0135, the USB role switch): a note written on 2026-12-09

No entry was written when #72 was built and flashed. What is on record: `boot-72-e46a455a.img` = #71 + 0135, a
DT-only build; boot_b held it on 2026-12-02 (the whole partition compared); `uname -v` reads
`#5 SMP PREEMPT Mon Nov 30 21:31:43 PST 2026`. Since then the tablet has run with a pass-through dock: hubs, serial
adapters, storage and USB Ethernet enumerate, with the port as data host and power sink.

One thing 0135's description does not match: it keeps `maximum-speed = "high-speed"` and calls SuperSpeed host "a
later, separate change", and the running device tree still has that property, but the dock enumerates at 10 Gbps
(`usb 2-1: new SuperSpeed Plus Gen 2x1`). The limit binds the gadget side only. So SuperSpeed host is in daily use
without ever having been a step of its own (see the dock entry of 2026-12-09).

## 2026-12-02 and 2026-12-04 — SB4a flown: the amplifiers' sense capture works, and the sense word is decoded

RAM boots only, the owner present for every tone (1 s at −30 dBFS, nothing above −20 dBFS, captures ≤ 5 s). Images:
`boot-sb4a-0135-ce4fd31a` (the series 0001–0135 + the sense back end, 0136) and `boot-sb4a-pd-83f47577` (+ the
sense line's pull-down, 0139). The full record is device-local (build/audio-work/sb-impl/FLIGHTS.md §18.6–18.11 and
the flight sheets); numbers only here.

**2026-12-02, four attempts at SB4a-2 (the `vi-capture` topology on the sense back end).**
1. The capture front end could not be opened (`snd_pcm_hw_constraints_complete failed`): q6apm-dai offered S16/S24 at
   2–4 channels, the front end asks for 8 × S32. → 0137.
2. The open passed and the front end's prepare failed (`Invalid channels (8)!`): the PCM modules' media format
   refused more than 4 channels. → 0138.
3. The capture ran alone, but with the sense port running the DSP refused to start the speaker port
   (`Failed to start APM port 24`, GRAPH_START status 1). The two endpoints of the PRIMARY interface differed in one
   TDM interface field: data-out enable was 0 on the sense endpoint, an inference of ours, and 1 on the speaker
   endpoint; the vendor calibration holds no TDM interface payload with 0. The topology token was set to 1.
4. Complete: MultiMedia7 at 8 channels S32_LE 48 kHz, 240,000 frames in 5 s without overrun; the capture and the
   playback start and stop in all four orders; no amplifier leaves its operating state and no amplifier register
   changes. Idle, all eight channels read zero.

**What the capture carries.**
- The DSP's MFC orders the slots by channel type, so the capture's channels are not the wire's slots: channel 3 =
  slot 5, 4 = slot 3, 5 = slot 4, 6 = slot 7, and channel 7 is a fill that equals channel 6.
- At flight level the amplifiers stay in their low-power mode and each slot carries die-temperature telemetry (the
  values 0, 1 and a marker, 0x95f0, in a 20-frame cycle), not voltage and current.
- With the amplifiers' low-power field at the value the vendor's calibration profile writes (written and restored
  around each capture, with the owner's go for each write) every slot carries one word, **I × 0x95f0 + V**. V, the
  low part (about 140–300), follows the PipeWire protection chain's computed gain to three digits at 200, 440, 1000
  and 2000 Hz, in the same phase on all six amplifiers, and reads a constant 0.897 on the middle pair. I, the high
  part (a code in an 11-bit range), differs per driver type and with frequency. Offsets: V 186–223, I 490–1310 per
  amplifier. Swapping the two source selectors on one amplifier changes nothing.
- The low-power field alone is the gate; the idle-power field only keeps an amplifier awake without signal. The
  vendor's playback profile leaves both automatic, so the hold is a measurement aid for the ladder (SB6), not part
  of normal operation.

**2026-12-04, the pull-down (0139).** The pin reads pull-down, the telemetry is bit-exact as before, playback is
unchanged. The words of ones in channels 6/7 (one physical slot) are still there while a right-side amplifier is
active, with a 20-frame period: not a floating line, and still unexplained.

**Seen in passing.** `SWR bus clsh detected` from the SoundWire controller about 1.1 s after each of the three
playback starts of the 2026-12-04 boot; not a stop pattern, not investigated.

**State.** The speakerboost `vi-capture` topology (data-out enable 1) and the two patched qdsp6 modules are
installed on the tablet; the stream cap is at 2056 (−12 dB) for the ladder, so the tablet plays 12 dB below the
shipped default until SB7 or a deliberate switch back. **SB4b is prepared and not flown** (the `tx` topology
rebuilt with the fix; two boots: a negative control with the module file absent, whose daemon trace shows how the
audio PD asks for a module file, then the module present).

## 2026-12-02 to 2026-12-04 — GPU hangs under Chromium and Electron; Mesa 26.2.4 on this tablet

The Adreno 840 hangs are the hardware hang-detect interrupt on ring 2 (normal priority); this kernel has no
devcoredump for a8xx, so the capture is debugfs `dri/0/hangrd` (one capture kept device-local). Reproduced in the
Claude app's browser pane, not in Chrome in three runs. Chrome falls back to software GL after three GPU-process
crashes in a run, which is what made YouTube stutter there; the Firefox snap brings its own Mesa and runs llvmpipe.
Gaps against Linux 7.4 in the a8xx driver, read from the source: the RPMh dependency votes use `gmu->dev`, no CLX,
no preempt-record reset, and the keepalive register at `a8xx_gpu.c:1141`. Mesa was upgraded on the tablet from
26.0.8 to 26.2.4 on 2026-12-04 (21 packages kept as a rollback kit, device-local); whether that stops the hangs is
not shown. Neither the Mesa floor nor a kernel backport is in the build yet.

## 2026-12-06 to 2026-12-09 — charging on the pass-through dock: 0 mA offers, the wedge, 0140

**The dock's offer follows its charger.** The offer the firmware reads is logged by 0072. On this dock its 20 V
entry tracked "the charger's wattage minus 15 W" (4.25, 3.75, 2.5, 1.5 A = 100, 90, 65, 45 W), and when the charger
gave the dock 15 W the offer became a single `5 V 0 mA`, which the tablet honours by drawing nothing: 04:04–11:41
on 2026-12-06 (100 % → 68 %), again on 2026-12-07 from 16:33. The owner confirmed a charger that could not give
enough; its port's rating rose from 45 W to 70 W at 20:59:19 when that was changed.

**The wedge, the tablet's own fault.** After such an episode the tablet drew 0 mA from good offers (9 V 2 A, 8.9 V
on the port, input limit 1.5 A): 18:47–20:38 and 20:51–20:55 on 2026-12-07, through dock re-plugs and through the
driver's charging work run by hand. The charger firmware's log (the 0069/0070 ulog module, a private tracing
instance) shows the input at 0 mA in its standby state, and `usb_suspend: 1` after a 0 mA offer. On 2026-12-08 it
happened three more times with no 0 mA offer logged, each time at a failed 9 V request, and twice cleared by
itself. Both earlier recoveries followed a PD PPS session on a charger plugged straight in, whose exit sends the
input release (input limit −1). The November flights had shown: limit 0 sets the firmware's suspend, a positive
limit leaves it set, −1 clears it; the stock host sends −1 on every plug-state change, ours only at a PPS exit.
Which firmware vote holds the input in the wedge is not on record.

**0140.** The charging work now sends the release on every plug event unless a direct charger holds the input.
Built as a module (only that function's code differs from #72's module), loaded on 2026-12-08 at 18:50 by a live
swap with the dock unplugged for 12 s (a self-firing script around `battmgr-swap.sh`, verified by the loaded
module's build ID) and installed on the root filesystem. Charging has been normal since, through one full dock
disconnect; **no wedge has occurred yet, so the cure is unproven.**

**Open on charging.** (1) The 9 V × 1.5 A ceiling for PD sources (stock's 13.5 W) is all the tablet takes: with a
busy system (7–13 W) the battery barely gains; it fell to 5 % on 2026-12-08. (2) With `protocols vooc,pps` and the
pump-switch current at its default 0, a PPS charger costs the lift plus a 60 s hold at 0 mA on every attach and
never direct-charges; the defaults need a decision. (3) The input falls to 0 mA for about a second every 20–45 s
while VBUS stays up, with 15–26 W from the battery in that second; seen before and after 0140, unexplained.

## 2026-12-09 — the dock's SuperSpeed link stalls the LAN adapter; flipping the plug cures it

02:20–02:59: `r8152 … Tx timeout` about every 8 s on the RTL8153 behind the dock, each followed by the driver's
device reset; ping to the gateway in 5–8 s stalls, 17 % lost. The same timeouts had run on the 10 GbE adapter on
2026-12-08, 18:50–20:00. The kernel has no usbmon; an xHCI trace of bulk URBs showed bulk IN flowing while bulk OUT
stopped completing within a second after each reset. EEE off on the adapters did not help. The tablet's SuperSpeed
port counted link errors at about the stall rate (`ports/port02/portli` in the xHCI debugfs: +4 in 61 s against +7
timeouts), the connector read `reverse` where it had read `normal` on 2026-12-06, and both episodes began when the
dock's plug had just been handled. The owner flipped the plug at 02:59: in the next ten minutes no timeout, no ping
above 5.3 ms, no dock reset, and three link errors. So this was the 10 Gbps link in that orientation or seating;
it is not clean yet, and SuperSpeed host has never been validated on this port (the #72 note above). Separately,
another session measured whole-dock resets tied to USB3 link power management on the dock's hubs and set the
no-LPM quirk for them at run time; making that permanent is a kernel command-line decision not yet taken.

## 2026-12-09 — a swap file behind zram (this tablet only)

zram (zstd, half of RAM, the device package's first tier) was 92 % full with 0.2 GB free, at about 4:1. A 16 GB
`/swapfile` at priority 10 was added behind it in `/etc/fstab` at the owner's request: the second tier the device
package's comment anticipates "once memory pressure has actually been observed". It is local to this tablet. The
kernel has no zswap and no zram writeback, so cold pages stay in zram and the overflow goes to flash.

## 2026-12-09 — kernel candidate "73c" built on the tablet; not flown, not flashed

The series through 0140 plus `kernel/config/config-usbmon-zswap.fragment` (USB_MON=m; ZSWAP=y, zstd, off by
default). A full native rebuild in its own object directory: 25 min at -j6, 6330 objects, no warnings; `uname -v`
will read `#8 SMP PREEMPT Wed Dec  9 15:00:38 PST 2026`; boot image `boot-73c-2d2e9aad.img` (sha256 2d2e9aad…cdb9e),
init_boot unchanged (bf545b35…). The repo's 0136–0140 applied to the 0135 tree give the tree that was built.

Gates against the build of the config of record (#72's):
- the DTB is byte-equal to the flown pull-down image's;
- Module.symvers gains `usb_mon_register` and `usb_mon_deregister`, loses nothing;
- the config differs in the ZSWAP and USB_MON lines, and in `CONFIG_RUSTC_*` detection values because a Rust
  compiler was installed on the tablet on 2026-12-07 (`CONFIG_RUST` is not enabled);
- of 947 modules, ignoring the build ID, 942 are unchanged, the three patched ones (0137, 0138, 0140) differ as
  intended, `cdns.ko` differs (it embeds `struct usb_bus`, which USB_MON grows; not loaded here), and `usbmon.ko`
  is new. Against the modules installed on the tablet only `cdns.ko` differs, so the candidate can boot on the
  present root filesystem.

**A lesson for the gates.** Every module's file hash changed, although 942 are the same code: the build ID is
computed before stripping and covers the debug information, which names the object directory. Module comparisons
across object directories have to ignore those 20 bytes. Without the two config options the kernel image is the
flown `boot-sb4a-pd-83f47577` (0140 touches a module only).

Next for it: a RAM boot with the usual lock-in check before any flash.
