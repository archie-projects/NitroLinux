# Troubleshooting

## Build error: `unrecognized command-line option '-mllvm'` (or `-fms-anonymous-structs`)
Your kernel was built with clang (CachyOS). The installer detects this and uses `make LLVM=1`. For a manual build use `make LLVM=1 && sudo make LLVM=1 install`.

## `/lib/modules/<ver>/build/Makefile: No such file`
Headers don't match the running kernel (typically after a partial update). Run a full system update, **reboot**, check `uname -r`, then rerun `install.sh`.

## Status page shows red / `MISSING fan_speed`
The driver is loaded without `nitro_v4=1`.
```bash
cat /sys/module/linuwu_sense/parameters/nitro_v4      # must print Y
cat /etc/modprobe.d/linuwu_sense.conf                 # must be: options linuwu_sense nitro_v4=1
grep -r linuwu /etc/modprobe.d                        # remove other files passing different options (e.g. enable_all)
sudo modprobe -r linuwu_sense; sudo modprobe linuwu_sense nitro_v4=1
```

## `modprobe: Key was rejected by service` / module won't load
Secure Boot rejects the unsigned module. Enroll the MOK key DKMS generated (`/var/lib/dkms/mok.pub`):
```bash
sudo mokutil --import /var/lib/dkms/mok.pub   # set a password, reboot, choose "Enroll MOK"
```
or disable Secure Boot.

## App says "Service stopped"
```bash
systemctl status nitrolinux
journalctl -u nitrolinux -b --no-pager | tail -30
```
If the journal shows a `SyntaxError` in `/opt/nitrolinux/nitrolinux.py`, the file was overwritten. Rerun `sudo bash install.sh`.

## Keyboard goes back to the rainbow wave after reboot
The service re-applies your settings after the driver loads. Check `journalctl -u nitrolinux -b` for `settings applied` and ensure `/etc/nitrolinux.json` has a `kb` entry (change the colors once in the app and save).

## App won't open from the menu
Run `nitrolinux` in a terminal and read the error. Tkinter missing: install `python-tk` (Arch), `python3-tk` (Debian/Ubuntu) or `python3-tkinter` (Fedora).

## Still stuck
Run `sudo bash scripts/diagnose.sh` and attach `/tmp/nitro-diag2.txt` to a GitHub issue.
