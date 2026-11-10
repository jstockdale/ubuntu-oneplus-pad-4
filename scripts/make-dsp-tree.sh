#!/bin/bash
# SPDX-License-Identifier: BSD-3-Clause
# Assemble the sensor hub's file tree (sensors plan §4 item 1, gap G2) from the held stock
# images into out/dsp-tree/usr/share/qcom/kaanapali/OnePlus/iceland. hexagonrpcd serves it,
# read-only, to the ADSP's sensors PD. Inputs are never written. The result carries THIS
# UNIT's factory calibration (sensors/registry): private, never committed, never published.
set -euo pipefail
base=${UBUNTU_WORKDIR:-/srv/ubuntu-iceland}
stock=$base/stock/current; vendor=$base/stock/vendor-extracted
persist=$base/factory/fcap/part-persist.img
fedora_socinfo=$base/ref/iceland-firmware/root/usr/share/qcom/kaanapali/OnePlus/iceland/socinfo
out=${DSP_TREE_OUT:-$base/out/dsp-tree}
tree=$out/usr/share/qcom/kaanapali/OnePlus/iceland
work=$base/build/sensors-work/extract
for f in "$stock/odm.img" "$stock/dsp.img" "$persist" "$vendor/etc/sensors/sns_reg_config"; do
	[ -e "$f" ] || { echo "missing input: $f" >&2; exit 1; }
done
[ -d "$vendor/etc/sensors/config" ] || { echo "missing $vendor/etc/sensors/config" >&2; exit 1; }
mkdir -p "$work"; rm -rf "$tree"; mkdir -p "$tree"/{sensors,odm,dsp,socinfo}
echo "1. vendor: sensors/config, sensors/sns_reg.conf"
cp -a "$vendor/etc/sensors/config" "$tree/sensors/config"
cp -a "$vendor/etc/sensors/sns_reg_config" "$tree/sensors/sns_reg.conf"
echo "2. odm.img (EROFS): /etc/sensor -> odm/sensor (whole-image extraction, removed afterwards)"
if [ ! -d "$work/odm/etc/sensor" ]; then
	rm -rf "$work/odm"
	fsck.erofs --extract="$work/odm" --no-preserve-owner "$stock/odm.img" >"$work/odm-extract.log" 2>&1 || true
fi
[ -d "$work/odm/etc/sensor" ] || { echo "odm extraction failed (see $work/odm-extract.log)" >&2; exit 1; }
cp -a "$work/odm/etc/sensor" "$tree/odm/sensor"
echo "3. dsp.img (ext4): /adsp -> dsp/adsp"
debugfs -R "rdump /adsp $tree/dsp" "$stock/dsp.img" >/dev/null 2>&1
[ -d "$tree/dsp/adsp" ] || { echo "dsp rdump failed" >&2; exit 1; }
echo "4. persist: /sensors/registry/registry -> sensors/registry (this unit's calibration, 0600)"
debugfs -R "rdump /sensors/registry/registry $tree/sensors" "$persist" >/dev/null 2>&1
[ -d "$tree/sensors/registry" ] || { echo "registry rdump failed" >&2; exit 1; }
echo "5. socinfo: the values the hub's registry expects for this board"
if [ -d "$fedora_socinfo" ]; then cp -a "$fedora_socinfo/." "$tree/socinfo/"; else
	printf 'Snapdragon\n' >"$tree/socinfo/family"; printf 'MTP\n' >"$tree/socinfo/hw_platform"
	printf 'CANOEP\n' >"$tree/socinfo/machine"; printf 'Unknown\n' >"$tree/socinfo/platform_subtype"
	printf '0\n' >"$tree/socinfo/platform_subtype_id"; printf '65536\n' >"$tree/socinfo/platform_version"
	printf '2.0\n' >"$tree/socinfo/revision"; printf '661\n' >"$tree/socinfo/soc_id"
fi
find "$tree" -type d -exec chmod 0755 {} +; find "$tree" -type f -exec chmod 0644 {} +
chmod -R u=rwX,go= "$tree/sensors/registry"
(cd "$out" && find usr -type f -print0 | sort -z | xargs -0 sha256sum >MANIFEST.sha256)
rm -rf "$work/odm"
echo "6. tarball: the iceland/ subtree only, root-owned, no usr/ ancestors (see pack-tablet-tree.sh)"
"$(dirname "$0")/pack-tablet-tree.sh" "$out" "$out.tar.gz" usr/share/qcom/kaanapali/OnePlus/iceland
echo "tree: $tree ($(find "$tree" -type f | wc -l) files, $(du -sh "$tree" | cut -f1)); manifest $out/MANIFEST.sha256"
for d in sensors/config odm/sensor dsp/adsp sensors/registry socinfo; do printf '  %-18s %4d files\n' "$d" "$(find "$tree/$d" -type f | wc -l)"; done
