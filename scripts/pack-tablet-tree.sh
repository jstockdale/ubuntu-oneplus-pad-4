#!/bin/bash
# SPDX-License-Identifier: BSD-3-Clause
# Pack a staged tree into a tarball that is safe to extract as root onto the
# live tablet:  pack-tablet-tree.sh ROOT OUT.tar.gz RELPATH...
#
#   pack-tablet-tree.sh out/dsp-tree out/dsp-tree.tar.gz usr/share/qcom/kaanapali/OnePlus/iceland
#   pack-tablet-tree.sh out/kernel-iceland/modules-root out/tablet-modules-REL.tar.gz lib/modules/REL
#
# Install on the tablet, as root:   tar -C / --no-overwrite-dir -xzf FILE
# (the DSP tree then needs its root:fastrpc ~0750 policy applied:
# systemd-tmpfiles --create /usr/lib/tmpfiles.d/iceland-dsp-tree.conf)
#
# Why this exists: both ad-hoc tarballs the first sensors and kernel installs
# used were `tar -C <staging> -czf X usr` / `... lib`, built by the unprivileged
# builder (uid 1000, umask 0002).  Extracted by root, tar applies every entry's
# owner, mode and mtime, ancestors included, so /usr, /usr/share and
# /usr/share/qcom/kaanapali/OnePlus became ubuntu:ubuntu 0775 and the whole
# /usr/lib/modules/<release> tree ubuntu-owned 0775/0664 (uid 1000 is the
# tablet's desktop user as well).  dpkg never repairs it: it keeps the metadata
# of directories that already exist, so reinstalling the device package leaves
# /usr as it is.  Hence:
#   * name only leaf paths (at least three components), so no system directory
#     is ever an archive entry;
#   * force root ownership and strip group/other write, whoever the builder was
#     (a private 0600/0700 subtree stays as it is);
#   * install with --no-overwrite-dir as the second line of defence;
#   * verify the finished archive, never trust the flags.
set -euo pipefail

[ $# -ge 3 ] || { echo "usage: $0 ROOT OUT.tar.gz RELPATH..." >&2; exit 2; }
root=$1 out=$2
shift 2

[ -d "$root" ] || { echo "no such tree: $root" >&2; exit 1; }
for p in "$@"; do
	case $p in
	/* | *..*) echo "refusing $p: not a clean relative path" >&2; exit 2 ;;
	esac
	p=${p%/}
	[ "$(awk -F/ '{print NF}' <<<"$p")" -ge 3 ] || {
		echo "refusing $p: fewer than three components, a system directory would be in the archive" >&2
		exit 2
	}
	[ -d "$root/$p" ] || { echo "missing in the staged tree: $root/$p" >&2; exit 1; }
done

tmp=$(mktemp "$out.XXXXXX")
trap 'rm -f -- "$tmp"' EXIT
tar -C "$root" --owner=0 --group=0 --numeric-owner --mode=go-w --sort=name \
	-czf "$tmp" -- "$@"

# tar -tv: "drwxr-xr-x 0/0 0 DATE TIME path" (numeric owner, so no names);
# group write is mode character 6, other write 9.  Symlinks are always
# lrwxrwxrwx and ignored.
bad=$(tar -tvzf "$tmp" | awk '
	($2 != "0/0" && $2 != "root/root") ||
	(substr($1, 1, 1) != "l" && (substr($1, 6, 1) == "w" || substr($1, 9, 1) == "w"))' | head -5)
[ -z "$bad" ] || { echo "archive is not root-owned and non-writable:" >&2; echo "$bad" >&2; exit 1; }
# Every entry must lie under one of the named paths: no ancestor, no "./".
while IFS= read -r e; do
	ok=
	for p in "$@"; do
		case ${e%/} in "${p%/}" | "${p%/}"/*) ok=1 ;; esac
	done
	[ -n "$ok" ] || { echo "stray archive entry: $e" >&2; exit 1; }
done < <(tar -tzf "$tmp")

chmod 0600 "$tmp"   # the DSP tree carries this unit's calibration
mv -f -- "$tmp" "$out"
trap - EXIT
echo "packed $out ($(tar -tzf "$out" | wc -l) entries, root-owned, no ancestors)"
