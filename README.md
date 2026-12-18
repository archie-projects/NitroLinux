# NitroLinux

A NitroSense-style control app for **Acer Nitro laptops on Linux**: performance modes, fan speed, keyboard RGB, battery charge limit and live temperatures. It works without a password prompt, and your settings are restored at boot and after sleep.

> Built and tested on **Acer Nitro V 16S (ANV16S-71)** · Intel Core 5 210H · RTX 5050 · CachyOS (kernel 7.3, clang-built).
> Other Nitro V / Nitro 5 models may work; see [docs/HARDWARE-PORTING.md](docs/HARDWARE-PORTING.md).
> Unofficial, not affiliated with Acer. Use at your own risk.

## Features
| Feature | How |
|---|---|
| Performance modes: **Quiet · Balanced · Performance · Turbo** | kernel `platform_profile` |
| Fan control: Auto / fixed % per fan, presets | `nitro_sense/fan_speed` |
| 4-zone keyboard RGB, brightness, presets, effects (Static, Breathing, Neon, Wave) | direct HID commands to the ENE5130 controller |
| Battery charge limit (80%) | `nitro_sense/battery_limiter` |
| Live CPU/GPU temperature and fan RPM gauges | hwmon + `nvidia-smi` |
| Settings restored at boot and after suspend | root systemd service |
| No password to open the app | GUI runs as you, a small root service does the hardware writes |

## Requirements
- Acer Nitro laptop, a recent kernel (6.x or newer)
- Arch/CachyOS/Manjaro, Debian/Ubuntu or Fedora (others: install dependencies manually)
- Headers matching your **running** kernel. If you just updated the kernel, reboot first.
- Secure Boot: Linuwu-Sense signs its DKMS module with your enrolled MOK key. If you use Secure Boot with your own signing setup, make sure the module is signed. See [TROUBLESHOOTING](docs/TROUBLESHOOTING.md).

## Install
```bash
git clone https://github.com/archie-projects/NitroLinux.git
cd nitrolinux
sudo bash install.sh
```
Then open **NitroLinux** from your app menu, or run `nitrolinux`.

The installer will:
1. Install dependencies and headers (and clang/LLVM when your kernel was built with clang, as on CachyOS).
2. Build and install the [Linuwu-Sense](https://github.com/0x7375646F/Linuwu-Sense) kernel driver, a fork of `acer_wmi`.
3. Load it with `nitro_v4=1` and make that permanent. **Without this option the driver exposes nothing on Nitro V models.**
4. Install the app to `/opt/nitrolinux` and add a menu entry.
5. Enable the `nitrolinux.service` background service.

After installing, the Status page of the app should show all items green. Check the terminal output for `MISSING` lines.

## Uninstall
```bash
sudo bash uninstall.sh
```

## Documentation
- [How it works](docs/ARCHITECTURE.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Porting to other Nitro models](docs/HARDWARE-PORTING.md)

## Known limitations
- Fan sliders and RGB commands are only verified on the model above.
- Keyboard effects have no speed or direction control (not exposed by the protocol we use).
- Turbo and Performance modes map to the `performance` and `balanced-performance` kernel profiles, and their exact behavior is decided by your laptop's firmware.
- No tray icon or fan curves yet. Pull requests welcome (see ideas in ARCHITECTURE.md).

## Credits
- [Linuwu-Sense](https://github.com/0x7375646F/Linuwu-Sense) by 0x7375646F, the kernel driver and the source of the keyboard HID protocol used here.
- DAMX and the wider Linux Acer WMI community.

## License
MIT. See [LICENSE](LICENSE). The Linuwu-Sense driver is downloaded at install time and keeps its own license.
