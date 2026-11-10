#!/bin/bash
# SPDX-License-Identifier: BSD-3-Clause
# Build the ubuntu-iceland-device .deb from packaging/ubuntu-iceland-device.
#
# Same contract as the gts9u port's package builders: deterministic
# permissions regardless of the checkout's umask, root-owned contents without
# needing a root checkout, and the output lands in the shared packages
# directory the rootfs build stages from.  Nothing is flashed.
set -euo pipefail

repo=$(cd "$(dirname "$0")/.." && pwd)
base=${UBUNTU_WORKDIR:-/srv/ubuntu-iceland}
src=$repo/packaging/ubuntu-iceland-device
out=${PACKAGES_OUT_DIR:-$base/out/packages}
build=$base/build/ubuntu-iceland-device

version=$(sed -n 's/^Version: //p' "$src/DEBIAN/control")
[ -n "$version" ] || { echo 'no Version in DEBIAN/control' >&2; exit 1; }

rm -rf -- "$build"
mkdir -p "$build" "$out"
cp -a "$src/." "$build/"

# Permissions are part of the package, not of the checkout.
find "$build" -type d -exec chmod 0755 {} +
find "$build" -type f -exec chmod 0644 {} +
# Executable bits are part of the package's behavior, not cosmetics:
# initramfs-tools SILENTLY skips a non-executable hook, which is how the
# first initramfs shipped without rescue/mainline-init.
find "$build"/usr/libexec -type f -exec chmod 0755 {} +
# The same for commands and systemd's hook directories, which skip a
# non-executable file just as silently (0.2.49: the torch's off-hooks).
find "$build"/usr/bin "$build"/usr/lib/systemd/system-sleep \
	"$build"/usr/lib/systemd/system-shutdown -type f -exec chmod 0755 {} + 2>/dev/null || true
chmod 0755 "$build"/DEBIAN/postinst "$build"/DEBIAN/postrm \
	"$build"/etc/initramfs-tools/hooks/* "$build"/etc/initramfs-tools/scripts/init-top/* 2>/dev/null || true

# dpkg-deb refuses stray editor droppings and so should we.
find "$build" -name '*~' -o -name '*.swp' | grep -q . && {
	echo 'editor temp files in the package tree' >&2
	exit 1
}

dpkg-deb --build --root-owner-group "$build" \
	"$out/ubuntu-iceland-device_${version}_arm64.deb" >/dev/null

echo "built $out/ubuntu-iceland-device_${version}_arm64.deb"
