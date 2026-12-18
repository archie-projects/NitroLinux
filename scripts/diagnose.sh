#!/usr/bin/env bash
# Collects hardware info + tests driver options. Paste /tmp/nitro-diag2.txt into a GitHub issue.
[ "$EUID" -ne 0 ] && exec sudo bash "$0"
O=/tmp/nitro-diag2.txt; : > $O
r(){ echo -e "\n\$ $*" >> $O; eval "$*" >> $O 2>&1; }
scan(){
  r "lsmod | grep -E 'linuwu|acer_wmi'"
  r "cat /sys/firmware/acpi/platform_profile_choices"
  r "find /sys/module/linuwu_sense /sys/devices/platform /sys/bus/hid/devices -maxdepth 5 \( -iname '*predator*' -o -iname '*nitro*' -o -iname '*zone*' -o -iname '*fan*' -o -iname '*kb*' -o -iname '*rgb*' -o -iname '*backlight*' -o -iname '*battery*' \) 2>/dev/null | grep -v -E 'power/|/proc'"
  r "ls /sys/bus/hid/devices/0018:0CF2:5130.*/"
  r "ls /sys/class/leds | grep -v -E 'input|enp|phy'"
  r "for h in /sys/class/hwmon/*; do [ \"\$(cat \$h/name)\" = acer ] && ls \$h; done"
  r "dmesg | tail -8"
}
r "modinfo -p linuwu_sense"
for P in "nitro_v4=1" "predator_v4=1" "nitro_v4=1 predator_v4=1"; do
  echo -e "\n\n########## linuwu_sense $P" >> $O
  modprobe -r linuwu_sense acer_wmi 2>>$O; modprobe linuwu_sense $P 2>>$O; sleep 1; scan
done
echo -e "\n\n########## acer_wmi stock nitro_v4=1" >> $O
modprobe -r linuwu_sense acer_wmi 2>>$O; modprobe acer_wmi nitro_v4=1 2>>$O; sleep 1; scan
modprobe -r acer_wmi; modprobe acer_wmi predator_v4=1
cat $O
echo -e "\n=== Saved to $O. Paste all of it back. ==="
