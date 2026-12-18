#!/usr/bin/env bash
# Removes NitroLinux (keeps the Linuwu-Sense driver; remove with: sudo dkms remove linuwu_sense/1.0 --all)
[ "$EUID" -ne 0 ] && exec sudo bash "$0"
systemctl disable --now nitrolinux.service 2>/dev/null
rm -rf /opt/nitrolinux /usr/local/bin/nitrolinux /usr/share/applications/nitrolinux.desktop \
       /etc/systemd/system/nitrolinux.service /etc/nitrolinux.json /run/nitrolinux.sock \
       /etc/modprobe.d/nitrolinux-blacklist.conf /etc/modprobe.d/linuwu_sense.conf /etc/modules-load.d/linuwu_sense.conf
systemctl daemon-reload
echo "Removed. Reboot to go back to the stock acer_wmi driver."
