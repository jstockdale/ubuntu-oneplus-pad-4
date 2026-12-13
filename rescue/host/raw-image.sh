#!/bin/bash
# SPDX-License-Identifier: BSD-3-Clause
# Raw image of every storage unit the iceland-rescue gadget exposes, taken with GNU ddrescue.
# Read-only on the tablet: refuses any unit that is not read-only on the host side, and only opens it for reading.
# Resumable: run it again with the same OUT_DIR on a later rescue boot; the map files carry the state.
# Both sides use direct I/O, so the host page cache never holds the data.
# Stops at the first read error instead of skipping ahead (a gadget dropout must not be recorded as bad sectors
# across the rest of the unit). After a stop: look, then rerun; areas hit by the stop are tried again (-A).
# usage: raw-image.sh OUT_DIR [unit ...]      default units: 1 2 3 4 5 0  (small ones first, userdata unit last)
set -u
OUT=${1:?output directory}; shift
UNITS=${*:-1 2 3 4 5 0}
say() { echo "$(date -u +%T) $*"; }
lsusb | grep -q 1d6b:0104 || { say "ABORT: rescue gadget is not present"; exit 4; }
mkdir -p "$OUT" || exit 2
for n in $UNITS; do
  disk=$(lsblk -dn -o NAME,MODEL 2>/dev/null | awk -v m="lun$n" '$2==m{print $1}')
  [ -n "$disk" ] || { say "ABORT: unit lun$n is not present"; exit 5; }
  [ "$(echo "$disk" | wc -w)" = 1 ] || { say "ABORT: more than one disk calls itself lun$n: $disk"; exit 5; }
  dev=/dev/$disk
  [ "$(cat /sys/block/$disk/ro)" = 1 ] || { say "ABORT: $dev (lun$n) is not read-only"; exit 5; }
  bs=$(cat /sys/block/$disk/queue/logical_block_size)
  size=$(lsblk -bdn -o SIZE $dev)
  [ "$size" -gt 0 ] || { say "skip lun$n: size 0"; continue; }
  head -c $bs $dev >/dev/null 2>&1 || { say "NEED-ACCESS: cannot read $dev. Owner runs:  sudo setfacl -m u:$(id -un):r $dev"; exit 3; }
  img=$OUT/lun$n.img; map=$OUT/lun$n.map; sz=$OUT/lun$n.size
  if [ -e "$sz" ]; then
    [ "$(cat "$sz")" = "$size $bs" ] || { say "ABORT: lun$n is $size bytes / $bs now, but $sz says $(cat "$sz")"; exit 6; }
  else
    [ ! -e "$img" ] && [ ! -e "$map" ] || { say "ABORT: $img or $map exists without $sz"; exit 6; }
    echo "$size $bs" > "$sz"
  fi
  free=$(df -B1 --output=avail "$OUT" | tail -1); have=$(stat -c %b*512 "$img" 2>/dev/null || echo 0)
  [ "$free" -gt $(( size - (have) + (20<<30) )) ] || { say "ABORT: not enough room for lun$n: free $((free>>30)) GiB"; exit 7; }
  if [ -e "$map" ] && ddrescuelog -D "$map" 2>/dev/null; then say "lun$n already complete ($size bytes)"; continue; fi
  say "lun$n: $dev, $size bytes, block $bs"
  ddrescue --idirect --odirect --sector-size=$bs --cluster-size=256 --try-again --no-scrape --max-read-errors=0 \
           --size=$size "$dev" "$img" "$map"; rc=$?
  say "lun$n: ddrescue exit $rc; $(ddrescuelog -t "$map" 2>/dev/null | grep -E 'rescued|non-tried|bad-sector|non-trimmed' | tr -s ' \n' ' ')"
  [ $rc = 0 ] && ddrescuelog -D "$map" || { say "STOPPED at lun$n: not complete. Gadget present: $(lsusb | grep -c 1d6b:0104)"; exit 8; }
  [ "$(stat -c %s "$img")" = "$size" ] || { say "ABORT: $img is $(stat -c %s "$img") bytes, expected $size"; exit 9; }
done
say "ALL UNITS COMPLETE: $UNITS"
