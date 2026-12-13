#!/bin/bash
# SPDX-License-Identifier: BSD-3-Clause
# One battery, charger and CPU sample from the rescue shell over the ACM port.  Reads sysfs on
# the tablet, no storage.  Prints one line and, with LOGFILE, appends it there.
# usage: bat-sample.sh [LOGFILE]
# Run it from a loop on the host to see whether the tablet still answers and still charges:
#   while bat-sample.sh flight.log; do sleep 300; done
here=$(cd "$(dirname "$0")" && pwd)
l=$(python3 -I -B "$here/acm.py" 'B=/sys/class/power_supply/qcom-battmgr-bat; U=/sys/class/power_supply/qcom-battmgr-usb; echo "SAMPLE up=$(cut -d" " -f1 /proc/uptime) cpus=$(cat /sys/devices/system/cpu/online) bat_uV=$(cat $B/voltage_now) bat_uA=$(cat $B/current_now) st=$(cat $B/status) cap=$(cat $B/capacity) usb_uV=$(cat $U/voltage_now) usb_uA=$(cat $U/current_now) lim=$(cat $U/input_current_limit)"' 12 2>&1 | grep '^SAMPLE up=[0-9]' | tail -1)
line="$(date -u +%TZ) ${l:-NO ANSWER; gadget present: $(lsusb | grep -c 1d6b:0104)}"
if [ -n "${1:-}" ]; then echo "$line" | tee -a "$1"; else echo "$line"; fi
[ -n "$l" ]
