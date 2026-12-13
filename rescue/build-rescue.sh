#!/bin/bash
# SPDX-License-Identifier: BSD-3-Clause
# Build the iceland rescue image: the port's own kernel with a small initramfs built in under
# /ir, packed as an Android boot image for `fastboot boot`.  The image is RAM-booted only and
# is never flashed.  This script talks to no tablet; it writes files on the build host.
#
# usage: build-rescue.sh KSRC KOBJ ROOTFS OUT [NAME] [JOBS]
#   KSRC    the port's kernel tree: the pinned Perpetua commit with kernel/patches applied
#           (scripts/fetch-perpetua.sh, scripts/build-mainline-kernel.sh)
#   KOBJ    that tree's configured object directory (it holds .config)
#   ROOTFS  the port's arm64 root filesystem tree; busybox, e2fsprogs and the libraries they
#           need are copied from it unchanged
#   OUT     a new or empty directory for everything this script writes
#   NAME    label in the output file names (default: rescue)
#   JOBS    make -j (default: all CPUs)
#
# The kernel tree is edited in place and put back when the script ends, however it ends: the
# files it touches and .config are saved under OUT/saved first and restored from there.  It
# refuses to start when those files differ from the tree's git index, when another make runs
# in KOBJ, or when .config already names a built-in initramfs.
#
# What the build changes relative to the port's kernel (kernel/README says why):
#   kernel/0001, kernel/0002      two diagnostic patches (splash framebuffer as a console)
#   board DTS                     rescue command line; the splash framebuffer as a no-map region
#   arm-smmu-qcom.c               kaanapali-mdss gets an identity SMMU domain
#   .config                       the initramfs built in; the charger stack built in, not modules
#
# AVB_SALT, AVB_FINGERPRINT, AVB_OS_VERSION and AVB_SECURITY_PATCH describe the stock firmware
# the tablet runs.  The defaults are the values of the firmware the rescue flew on.
set -euo pipefail

[ $# -ge 4 ] || { sed -n '7,15p' "$0" | cut -c3- >&2; exit 2; }
here=$(cd "$(dirname "$0")" && pwd)
ksrc=$(realpath "$1"); kobj=$(realpath "$2"); rootfs=$(realpath "$3")
name=${5:-rescue}; jobs=${6:-$(nproc)}
mkdir -p "$4"; out=$(realpath "$4")
[ -z "$(ls -A "$out")" ] || { echo "OUT is not empty: $out" >&2; exit 1; }

salt=${AVB_SALT:-95fe608deace83e1e05d2ca4b2cdf78a}
fingerprint=${AVB_FINGERPRINT:-qti/canoe/canoe:16/BP2A.250605.015/1785760393823:user/release-keys}
os_version=${AVB_OS_VERSION:-16}
security_patch=${AVB_SECURITY_PATCH:-2026-08-01}
# boot_a/boot_b are 96 MiB on this tablet; the hash footer is placed for that size.
boot_partition_size=100663296

for t in git make clang ld.lld python3 aarch64-linux-gnu-gcc file mkbootimg unpack_bootimg avbtool; do
	command -v "$t" >/dev/null || { echo "missing tool: $t" >&2; exit 1; }
done

# The files this build edits, relative to KSRC.
dts=arch/arm64/boot/dts/qcom/kaanapali-oneplus-iceland.dts
smmu=drivers/iommu/arm/arm-smmu/arm-smmu-qcom.c
touched=(arch/arm64/kernel/fdt-handoff.c arch/arm64/kernel/setup.c "$dts" "$smmu")

for f in "${touched[@]}"; do
	[ -f "$ksrc/$f" ] || { echo "not the port's kernel tree, missing $f" >&2; exit 1; }
done
git -C "$ksrc" diff --quiet -- "${touched[@]}" || {
	echo "the kernel tree has unstaged changes in files this build edits; stop" >&2; exit 1; }
[ -f "$kobj/.config" ] || { echo "no .config in $kobj" >&2; exit 1; }
grep -q '^CONFIG_INITRAMFS_SOURCE=""$' "$kobj/.config" || {
	echo ".config already names a built-in initramfs (an interrupted rescue build?); stop" >&2; exit 1; }
if pgrep -f "O=$kobj" >/dev/null; then echo "another make is running in $kobj; stop" >&2; exit 1; fi

# --- 1. stage the initramfs -------------------------------------------------------------------
ir=$out/ir
mkdir -p "$ir/e2fs" "$out/tmp" "$out/saved"
export TMPDIR=$out/tmp

install -m 0755 "$rootfs/usr/bin/busybox" "$ir/busybox-static-arm64"
file -b "$ir/busybox-static-arm64" | grep -q 'ARM aarch64.*statically linked' || {
	echo "$rootfs/usr/bin/busybox is not a static arm64 binary (package busybox-static)" >&2; exit 1; }
# The relative source name is deliberate: with it, and the same compiler package, the result is
# bit-identical to the binary that flew.
( cd "$here/initramfs" && aarch64-linux-gnu-gcc -O2 -static -o "$ir/irfb" irfb.c )
install -m 0755 "$here/initramfs/init" "$here/initramfs/ir-fsck" "$here/initramfs/ir-e2" "$ir/"
for t in e2fsck debugfs dumpe2fs e2image e2undo; do
	install -m 0755 "$rootfs/usr/sbin/$t" "$ir/e2fs/$t"
done
for l in ld-linux-aarch64.so.1 libext2fs.so.2 libcom_err.so.2 libblkid.so.1 libuuid.so.1 \
	libe2p.so.2 libss.so.2 libc.so.6; do
	install -m 0755 "$rootfs/usr/lib/aarch64-linux-gnu/$l" "$ir/e2fs/$l"
done
install -m 0644 "$here/initramfs/e2fsck.conf" "$ir/e2fs/e2fsck.conf"
install -m 0644 "$here/initramfs/e2fs-SOURCE.txt" "$ir/e2fs/SOURCE.txt"
grep -v '^#' "$here/initramfs/initramfs.list.in" | sed "s#@IR@#$ir#g" > "$out/initramfs.list"

# For the record only: which staged files are the ones that flew as v25.  A difference is
# expected as soon as a script here or a package in the rootfs moves on.
( cd "$ir" && sha256sum -c "$here/initramfs/flown-v25.sha256" 2>/dev/null || true ) > "$out/compare-with-flown-v25.txt"
echo "staged files identical to flown v25: $(grep -c ': OK$' "$out/compare-with-flown-v25.txt" || true) of $(wc -l < "$here/initramfs/flown-v25.sha256")"
grep -v ': OK$' "$out/compare-with-flown-v25.txt" || true

# --- 2. edit the kernel tree, with a way back ---------------------------------------------------
for f in "${touched[@]}"; do
	mkdir -p "$out/saved/$(dirname "$f")"
	cp -p "$ksrc/$f" "$out/saved/$f"
done
cp -p "$kobj/.config" "$out/saved/config"
restore() {
	local bad=0
	for f in "${touched[@]}"; do cp -p "$out/saved/$f" "$ksrc/$f"; touch "$ksrc/$f"; done
	cp -p "$out/saved/config" "$kobj/.config"; touch "$kobj/.config"
	git -C "$ksrc" diff --quiet -- "${touched[@]}" || bad=1
	cmp -s "$out/saved/config" "$kobj/.config" || bad=1
	if [ $bad = 0 ]; then echo "kernel tree and .config restored"; else echo "RESTORE FAILED: compare $ksrc and $kobj/.config with $out/saved" >&2; fi
}
trap restore EXIT

git -C "$ksrc" apply "$here"/kernel/0001-*.patch
git -C "$ksrc" apply "$here"/kernel/0002-*.patch
python3 - "$ksrc/$dts" "$ksrc/$smmu" <<'PY'
import sys
# Board DTS: the rescue's command line, and the bootloader's splash framebuffer as a no-map region.
p = sys.argv[1]; s = open(p).read()
old = '\tchosen {\n\t\tbootargs = "rdinit=/rescue/mainline-init loglevel=7 log_buf_len=2M bootconfig";\n'
new = ('\tchosen {\n\t\tbootargs = "rdinit=/ir/init loglevel=7 log_buf_len=2M bootconfig earlycon=efifb keep_bootcon '
       'initcall_blacklist=msm_drm_register,disp_cc_kaanapali_driver_init panic=10 clk_ignore_unused '
       'pd_ignore_unused regulator_ignore_unused arm-smmu.disable_bypass=0";\n')
assert s.count(old) == 1, 'the board DTS no longer has the bootargs line this build replaces'
s = s.replace(old, new)
old = '\treserved-memory {\n'
new = old + '\t\tsplash@fc800000 {\n\t\t\treg = <0x0 0xfc800000 0x0 0x2b00000>;\n\t\t\tno-map;\n\t\t};\n\n'
assert s.count(old) == 1, 'the board DTS no longer has exactly one reserved-memory node'
open(p, 'w').write(s.replace(old, new))
# SMMU: the display subsystem keeps an identity domain, so the splash the bootloader lit stays up.
p = sys.argv[2]; s = open(p).read()
old = '\t{ .compatible = "qcom,glymur-mdss" },\n'
assert s.count(old) == 1, 'arm-smmu-qcom.c no longer has the glymur-mdss line this build extends'
open(p, 'w').write(s.replace(old, old + '\t{ .compatible = "qcom,kaanapali-mdss" },\n'))
PY

cfg() { "$ksrc/scripts/config" --file "$kobj/.config" "$@"; }
cfg --set-str INITRAMFS_SOURCE "$out/initramfs.list"
# The charger stack, built in: the initramfs carries no modules, and without these the tablet
# neither charges nor asks its supply for 9 V while the rescue runs.
charger="QRTR QRTR_SMD QCOM_SYSMON QCOM_PD_MAPPER QCOM_PIL_INFO QCOM_RPROC_COMMON QCOM_Q6V5_COMMON
	QCOM_Q6V5_PAS RPMSG_QCOM_GLINK_SMEM BATTERY_QCOM_BATTMGR"
for o in $charger; do cfg --enable "$o"; done
# What init, irfb and the console rely on and the port's configuration already has.
relied="DEVTMPFS CONFIGFS_FS USB_CONFIGFS USB_CONFIGFS_ACM USB_CONFIGFS_MASS_STORAGE DEVMEM HOTPLUG_CPU
	EFI_EARLYCON SCSI_UFS_QCOM QCOM_WDT BLK_DEV_INITRD RD_GZIP DEBUG_FS"

make -C "$ksrc" ARCH=arm64 LLVM=1 O="$kobj" olddefconfig > "$out/build.log" 2>&1
for o in $charger $relied; do
	grep -q "^CONFIG_$o=y" "$kobj/.config" || { echo "CONFIG_$o is not =y after olddefconfig; stop" >&2; exit 1; }
done
cp "$kobj/.config" "$out/config-$name"
make -C "$ksrc" ARCH=arm64 LLVM=1 O="$kobj" -j"$jobs" Image >> "$out/build.log" 2>&1 || {
	echo "kernel build failed, see $out/build.log" >&2; exit 1; }
cp "$kobj/arch/arm64/boot/Image" "$out/Image-$name"

# --- 3. boot image ------------------------------------------------------------------------------
# Header v4, kernel only, empty command line: the command line is in the built-in device tree and
# the bootloader ignores the ramdisk of a `fastboot boot` image anyway.  The hash footer is the
# stock boot image's, without a signature (the bootloader is unlocked).
img=$out/ir-$name.img
mkbootimg --header_version 4 --kernel "$out/Image-$name" --cmdline "" -o "$img"
avbtool add_hash_footer --image "$img" --partition_size $boot_partition_size --partition_name boot \
	--hash_algorithm sha256 --algorithm NONE --salt "$salt" \
	--prop "com.android.build.boot.os_version:$os_version" \
	--prop "com.android.build.boot.fingerprint:$fingerprint" \
	--prop "com.android.build.boot.security_patch:$security_patch"
unpack_bootimg --boot_img "$img" --out "$out/unpacked" > /dev/null
cmp "$out/unpacked/kernel" "$out/Image-$name"
( cd "$out" && sha256sum "Image-$name" "ir-$name.img" "config-$name" initramfs.list > SHA256SUMS )
echo "built and verified: $img"
echo "RAM-boot it from fastboot mode with:  fastboot boot $img"
