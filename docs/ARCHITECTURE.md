# Architecture

```
 GUI (Tkinter, your user) ──JSON over /run/nitrolinux.sock──▶ nitrolinux --daemon (root, systemd)
                                                                  │ writes
        ┌─────────────────────────────────────────────────────────┤
        ▼                                ▼                        ▼
 /sys/firmware/acpi/platform_profile   /sys/devices/platform/acer-wmi/nitro_sense/{fan_speed,battery_limiter}
                                          HID feature report to ENE5130 keyboard controller (/dev/hidrawN)
```
Everything is in one file: `src/nitrolinux.py`. With `--daemon` it is the root service, otherwise it is the GUI.

## Daemon
- Socket `/run/nitrolinux.sock`, mode 0666. The peer is checked with `SO_PEERCRED`, and only uid 0 or uid >= 1000 are accepted.
- Commands (one JSON line each): `ping`, `state`, `profile`, `fan`, `bat`, `zones`, `effect`. All inputs are validated (ranges, hex colors, mode names from the kernel's choices).
- State is saved to `/etc/nitrolinux.json` (world-readable) after every successful write.
- At start it loads the driver if needed, waits (up to 120 s) for sysfs and the HID device, applies saved settings, and applies them again 8 s later because the firmware restarts its default wave effect.
- A watcher detects suspend/resume (wall-clock jump > 25 s) and re-applies.

## Keyboard protocol
Taken from Linuwu-Sense (`acer-hid-rgb`). It is a 20-byte HID feature report sent with `HIDIOCSFEATURE(20)` (`ioctl 0xC0144806`):

| byte | meaning |
|---|---|
| 0 | `0xA4` |
| 1 | `0x21` |
| 2 | mode: `0x02` static, `0x04` breathing, `0x05` neon, `0x07` wave |
| 3 | brightness 0-100 |
| 6,7,8 | R, G, B |
| 9 | zone bitmask: 1, 2, 4, 8 or `0x0F` for all |

Device is found by scanning `/sys/class/hidraw/*/device/uevent` for vendor `0CF2` and product `5130`.

## Mode mapping
Quiet → `quiet`, Balanced → `balanced`, Performance → `balanced-performance`, Turbo → `performance`.

## Ideas / TODO
Fan curves by temperature · auto mode on AC/battery · tray icon · GPU power limit via `nvidia-smi` · PyQt6/GTK4 rewrite · history graphs · per-key RGB.
