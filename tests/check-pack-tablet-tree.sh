#!/bin/bash
# SPDX-License-Identifier: BSD-3-Clause
# Prove pack-tablet-tree.sh on a synthetic tree built the way the unprivileged
# builder builds one (umask 0002, owner = the builder): the archive must be
# root-owned, carry no group/other write bit, and contain no ancestor of the
# named paths; a bare system directory must be refused.
#
# This exists because the first sensors and module installs extracted tarballs
# of such trees as root and left /usr, /usr/share and /usr/lib/modules/<rel>
# ubuntu-owned 0775 on the tablet (porting-log 2026-11-10).
set -euo pipefail

repo=$(cd "$(dirname "$0")/.." && pwd)
t=$(mktemp -d)
trap 'rm -rf -- "$t"' EXIT
pack=$repo/scripts/pack-tablet-tree.sh

umask 0002
mkdir -p "$t/stage/usr/share/qcom/kaanapali/OnePlus/iceland/sensors/registry" \
	"$t/stage/lib/modules/9.9.9/kernel/drivers"
echo cfg >"$t/stage/usr/share/qcom/kaanapali/OnePlus/iceland/sensors/cfg.json"
echo calib >"$t/stage/usr/share/qcom/kaanapali/OnePlus/iceland/sensors/registry/cal"
chmod 0700 "$t/stage/usr/share/qcom/kaanapali/OnePlus/iceland/sensors/registry"
chmod 0600 "$t/stage/usr/share/qcom/kaanapali/OnePlus/iceland/sensors/registry/cal"
echo ko >"$t/stage/lib/modules/9.9.9/kernel/drivers/x.ko.zst"
ln -s ../x.ko.zst "$t/stage/lib/modules/9.9.9/kernel/drivers/link"
chmod -R g+w "$t/stage/usr/share/qcom/kaanapali/OnePlus/iceland/sensors/cfg.json" \
	"$t/stage/lib/modules/9.9.9/kernel"
# precondition: the unprivileged tree really is group-writable
[ -w "$t/stage/usr" ] && [ "$(stat -c %a "$t/stage/usr")" = 775 ]

dsp=usr/share/qcom/kaanapali/OnePlus/iceland
"$pack" "$t/stage" "$t/dsp.tar.gz" "$dsp" >/dev/null
"$pack" "$t/stage" "$t/mod.tar.gz" lib/modules/9.9.9 >/dev/null

for f in dsp mod; do
	bad=$(tar -tvzf "$t/$f.tar.gz" | awk '$2 != "0/0" && $2 != "root/root"' | wc -l)
	[ "$bad" -eq 0 ] || { echo "FAIL: $f.tar.gz has non-root entries" >&2; exit 1; }
	w=$(tar -tvzf "$t/$f.tar.gz" | awk 'substr($1,1,1)!="l" && (substr($1,6,1)=="w" || substr($1,9,1)=="w")' | wc -l)
	[ "$w" -eq 0 ] || { echo "FAIL: $f.tar.gz has group/other-writable entries" >&2; exit 1; }
done
# no ancestor of the named paths
! tar -tzf "$t/dsp.tar.gz" | grep -qxE 'usr/|usr/share/|usr/share/qcom/|usr/share/qcom/kaanapali/|usr/share/qcom/kaanapali/OnePlus/' \
	|| { echo "FAIL: dsp.tar.gz carries system directories" >&2; exit 1; }
! tar -tzf "$t/mod.tar.gz" | grep -qxE 'lib/|lib/modules/' \
	|| { echo "FAIL: mod.tar.gz carries system directories" >&2; exit 1; }
# the private subtree keeps its 0700/0600
tar -tvzf "$t/dsp.tar.gz" | grep -qE '^drwx------ (0/0|root/root) .* '"$dsp"'/sensors/registry/$'
tar -tvzf "$t/dsp.tar.gz" | grep -qE '^-rw------- (0/0|root/root) .* '"$dsp"'/sensors/registry/cal$'
# a system directory is refused, and so is a path that escapes the tree
for bad in usr usr/share lib/modules /usr/share/qcom/x ../x; do
	if "$pack" "$t/stage" "$t/bad.tar.gz" "$bad" >/dev/null 2>&1; then
		echo "FAIL: pack-tablet-tree.sh accepted '$bad'" >&2
		exit 1
	fi
done
[ ! -e "$t/bad.tar.gz" ]
# --no-overwrite-dir leaves a pre-existing directory's mode alone
mkdir -p "$t/root/usr/share/qcom" "$t/root/lib/modules/9.9.9"
chmod 0750 "$t/root/usr/share/qcom" "$t/root/lib/modules/9.9.9"
tar -C "$t/root" --no-overwrite-dir -xzf "$t/dsp.tar.gz"
tar -C "$t/root" --no-overwrite-dir -xzf "$t/mod.tar.gz"
[ "$(stat -c %a "$t/root/usr/share/qcom")" = 750 ]
[ "$(stat -c %a "$t/root/lib/modules/9.9.9")" = 750 ]

echo 'pack-tablet-tree: ok'
