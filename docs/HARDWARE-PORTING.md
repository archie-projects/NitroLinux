# Using NitroLinux on another Acer model

1. Run `sudo bash scripts/diagnose.sh`. It loads Linuwu-Sense with `nitro_v4=1`, `predator_v4=1` and both, and records what each exposes.
2. Look for `/sys/devices/platform/acer-wmi/{nitro_sense,predator_sense}/fan_speed` and `/sys/firmware/acpi/platform_profile_choices`.
   The app searches both `nitro_sense` and `predator_sense`. If your laptop needs `predator_v4=1`, change the option in `install.sh` (and `/etc/modprobe.d/linuwu_sense.conf`).
3. Keyboard: `ls /sys/class/hidraw/*/device/uevent` and look for your RGB controller.
   - ENE `0CF2:5130`, supported as is.
   - Other controller or a 4-zone sysfs interface (`four_zoned_kb`): edit `find_hidraw()` / `hid_send()` in `src/nitrolinux.py`.
4. Open an issue with your `product_name`, the diagnose output, and what worked.

Tested models:
| Model | Result |
|---|---|
| Nitro V 16S ANV16S-71 (Core 5 210H, RTX 5050) | perf modes, battery limit, fan RPM readout verified; fan/RGB see README |
