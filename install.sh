#!/usr/bin/env bash
# NitroLinux installer: driver (Linuwu-Sense) + root service + GUI.   Usage: sudo bash install.sh
set -e
[ "$EUID" -ne 0 ] && exec sudo bash "$0" "$@"
HERE="$(cd "$(dirname "$0")" && pwd)"
PY=$(command -v python3)
KVER=$(uname -r)

echo "== Model: $(cat /sys/class/dmi/id/product_name 2>/dev/null)  Kernel: $KVER"
case "$(cat /sys/class/dmi/id/sys_vendor 2>/dev/null)" in
  *Acer*) ;; *) echo "WARNING: this is not an Acer laptop. Continue at your own risk (Ctrl+C to abort)"; sleep 5;;
esac

echo "== [1/6] Dependencies"
if command -v pacman >/dev/null; then
  PKGBASE=$(cat "/usr/lib/modules/$KVER/pkgbase" 2>/dev/null || echo linux)
  pacman -S --needed --noconfirm git base-devel dkms python tk clang llvm lld "${PKGBASE}-headers"
elif command -v apt >/dev/null; then
  apt update && apt install -y git build-essential dkms python3 python3-tk "linux-headers-$KVER" clang lld llvm
elif command -v dnf >/dev/null; then
  dnf install -y git make gcc dkms python3 python3-tkinter "kernel-devel-$KVER" clang lld llvm
else
  echo "Unsupported distro: install git, make, gcc, dkms, kernel headers, python3 + tkinter manually."; exit 1
fi
[ -e "/lib/modules/$KVER/build/Makefile" ] || { echo "ERROR: headers for the RUNNING kernel ($KVER) are missing. Update + reboot, then rerun."; exit 1; }

echo "== [2/6] Build + install Linuwu-Sense driver"
rm -rf /tmp/Linuwu-Sense
git clone --depth 1 https://github.com/0x7375646F/Linuwu-Sense /tmp/Linuwu-Sense
cd /tmp/Linuwu-Sense
MK=""; grep -qi clang /proc/version && MK="LLVM=1" && echo "Kernel was built with clang -> LLVM=1"
make $MK
make $MK install || true
cd "$HERE"

echo "== [3/6] Module options (nitro_v4=1 is REQUIRED for Nitro V models)"
grep -l -r linuwu_sense /etc/modprobe.d/ 2>/dev/null | xargs -r rm -v
echo "options linuwu_sense nitro_v4=1" > /etc/modprobe.d/linuwu_sense.conf
echo "blacklist acer_wmi"              > /etc/modprobe.d/nitrolinux-blacklist.conf
echo "linuwu_sense"                    > /etc/modules-load.d/linuwu_sense.conf
modprobe -r linuwu_sense 2>/dev/null || true; modprobe -r acer_wmi 2>/dev/null || true
modprobe linuwu_sense nitro_v4=1 || { echo "ERROR: driver failed to load (Secure Boot unsigned module?). See docs/TROUBLESHOOTING.md"; dmesg | tail -15; exit 1; }
sleep 2

echo "== [4/6] Install app"
rm -f /usr/local/bin/nitrolinux /etc/sudoers.d/nitrolinux
install -d -m 755 /opt/nitrolinux
install -m 755 -o root -g root "$HERE/src/nitrolinux.py" /opt/nitrolinux/nitrolinux.py
printf '#!/bin/sh\nexec %s /opt/nitrolinux/nitrolinux.py "$@"\n' "$PY" > /usr/local/bin/nitrolinux
chmod 755 /usr/local/bin/nitrolinux
cat > /usr/share/applications/nitrolinux.desktop <<EOT
[Desktop Entry]
Name=NitroLinux
Comment=Performance mode, fan and keyboard RGB control
Exec=/usr/local/bin/nitrolinux
Icon=applications-games
Terminal=false
Type=Application
Categories=System;Settings;
EOT

echo "== [5/6] Root service (applies saved settings at boot/resume)"
cat > /etc/systemd/system/nitrolinux.service <<EOT
[Unit]
Description=NitroLinux hardware service
After=systemd-modules-load.service
[Service]
Type=simple
ExecStart=$PY /opt/nitrolinux/nitrolinux.py --daemon
Restart=on-failure
RestartSec=3
[Install]
WantedBy=multi-user.target
EOT
systemctl daemon-reload
systemctl enable nitrolinux.service
systemctl restart nitrolinux.service
update-desktop-database 2>/dev/null || true

echo "== [6/6] Verify"
sleep 2
systemctl is-active nitrolinux.service
for f in /sys/devices/platform/acer-wmi/nitro_sense/fan_speed /sys/devices/platform/acer-wmi/nitro_sense/battery_limiter /sys/firmware/acpi/platform_profile; do
  [ -e "$f" ] && echo "OK       $f" || echo "MISSING  $f"
done
echo; echo "Done. Launch 'NitroLinux' from your app menu or run: nitrolinux"
echo "Any MISSING above -> run scripts/diagnose.sh and open an issue."
