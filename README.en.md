<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/assets/png/marathon-lockup-horizontal-1200.png">
    <img src="docs/brand/assets/png/marathon-lockup-horizontal-ink-1200.png" alt="Marathon" width="340">
  </picture>
</p>

# Marathon OS for Meizu 20

[简体中文](README.md) · **English**

[Download Community Preview 1 · 27010103](https://github.com/RiverKawa271828/Marathon-Shell/releases/tag/meizu-meizu20-27010103) · [All releases](https://github.com/RiverKawa271828/Marathon-Shell/releases) · [Installation and recovery](docs/install/MEIZU20.md) · [Updates and rollback](scripts/meizu20-update/README.md)

This community port brings [Marathon OS](https://github.com/patrickjquinn/Marathon-Shell) to the **standard Meizu 20 (m2381, Snapdragon 8 Gen 2)**. It runs Linux on a postmarketOS base, boots through Mu-UEFI, and uses Qt 6 and Wayland for the desktop. Deckard runs Android apps.

> [!WARNING]
> Only the standard Meizu 20 is supported. Do not flash the 20 Pro or 20 INFINITY. A full flash erases `userdata`, including photos, apps, and personal files. Back up your data to a computer and have a working recovery environment and the official factory image ready. We recommend using a spare phone.

## Current device support

Most everyday features work. This table summarizes [tests on the m2381](devices/meizu/meizu20/HANDOFF.md) across several builds. Current work focuses on camera quality, autofocus, and standby power with the radios enabled.

| Feature | Status | Test results and limitations |
| --- | --- | --- |
| Display and touch | ✅ Working | 1080 × 2400 at 120 Hz. Automatic brightness, taps, and swipes work. |
| GPU · OpenGL ES | ✅ Working | Freedreno on Adreno 740 supports OpenGL ES 3.2. Quick Settings averaged 115.8 FPS over six open and close cycles. |
| GPU · Vulkan | ✅ Driver tested | Turnip exposed Vulkan 1.4.363 and scored 2429 in vkmark at 1080p offscreen. No GPU hangs or resets during a 15-minute stress test. |
| In-display fingerprint reader | ✅ Working | Enrollment and screen unlock work. Both enrolled fingers unlocked the phone after a reboot. |
| Haptics and lighting | ✅ Working | Vibration, touch feedback, and ring lighting tested. |
| Calls, SMS, and audio | ✅ Working | Calls, proximity sensing during calls, SMS in both directions, microphone input, and playback tested. |
| Mobile data | ✅ Working | Tested 5G registration, carrier DNS, and HTTPS over cellular. |
| Dual SIM | 🟡 Partial | Both SIMs are detected. The primary SIM reconnected after a hot swap. Dual standby and calls on the secondary SIM remain unverified. |
| Wi-Fi and Bluetooth | ✅ Working | Wi-Fi networking and Bluetooth connections tested. |
| GPS / GNSS | ✅ Working | Obtained a satellite fix near a window. Location services can take longer to start after a cold boot. |
| NFC and infrared | ✅ Working | Read, wrote, and restored data on a CUID test card. Infrared transmission passed an initial test. |
| Cameras | ✅ Still photos | The main, wide-angle, and front cameras take photos. Image quality and focus still need tuning. |
| USB and fast charging | ✅ Working | USB networking, SSH, and PD / PPS charging work. Peak USB input was about 36.9 W. |
| Android apps | ✅ Working | Tested launching and interacting with apps through Deckard. Compatibility varies by app. |
| In-place updates | ✅ Working | Toolbox self-update, offline system upgrade, and backup verification passed. A full rollback still needs testing on the phone. |
| Connected standby | 🟡 In progress | Averaged [237 mW](devices/meizu/meizu20/IDLE-INVESTIGATION.md) over 30 minutes with the screen off and cellular, Wi-Fi, and Bluetooth on. |

**Charging measurements** came from two wall-charger tests at different measurement points. Net power into the battery briefly reached **38.4 W** in the first test. In the second, USB input peaked at **18.489 V × 1.997 A ≈ 36.9 W**, and charge rose from 43% to 45% in 56 seconds. Peaks vary with battery level, temperature, and charger. [Measurement log](https://github.com/RiverKawa271828/Marathon-Shell/blob/1f1bb5b1b3edfdebad943cd8aaa4862b80ed94ee/devices/meizu/meizu20/HANDOFF.md#L3010-L3021)

## Installation and updates

**Version differences** — Community Preview 1 (`27010103`) includes Toolbox r76 and lacks Turnip. The Vulkan results above used a temporarily loaded driver. The next release will include Turnip and Toolbox r77. Automatic driver discovery still needs testing on the phone.

**The tested baseline is Flyme 12.6.0.0A** with the bootloader unlocked and the OTA installed on active slot `b`. Other firmware versions and partition layouts are untested. Do not force a slot change.

Download the matching `.mu.img.zip`, `.esp.img.zip`, `.root.ext4.zst.zip`, and `SHA256SUMS` from a single [release](https://github.com/RiverKawa271828/Marathon-Shell/releases) into an empty directory. Keep the original filenames. Do not mix in candidate files with identical names. On Linux, run `sha256sum -c SHA256SUMS` and confirm that all three ZIP files pass.

### Updating an existing Marathon OS installation

Copy all three ZIP files into one folder on the phone. Leave them zipped. Back up your data, connect power, and charge to at least 60%. We recommend keeping 12 GiB free after downloading the files.

Open **Toolbox → System update and self-check → Select and check update packages** (工具箱 → 系统升级与自检 → 选择升级包并检查). If prompted, update Toolbox first, reopen it, and check the same files again. Verify the target version and checksums before confirming installation. See the [update and rollback guide](scripts/meizu20-update/README.md).

### First installation or full reflash

The Marathon updater cannot migrate from Flyme or Nura while preserving user data. To set up Mu from Flyme, read the [Nura firmware and boot guide](https://github.com/RiverKawa271828/nura-meizu-m2381/blob/1d3cf15dee93c701b3e7b950b4b5aad08fce0913/docs/FLASHING.md) and the [Marathon boot and recovery guide](docs/install/MEIZU20.md) first. Continue only if you have a compatible Mu installation, a 100 MiB `recovery_a` partition, and backups of the original boot partitions.

1. Install `fastboot`, `unzip`, `zstd`, and `img2simg` on a Linux computer. Put the phone in fastboot mode and connect only this phone.
2. Run `fastboot devices` and `fastboot getvar current-slot`. Stop unless the correct device is listed and slot `b` is active.
3. Run these commands one at a time in the verified download directory. Keep `boot_b` intact if compatible Mu is already installed. Stop immediately if any command fails.

```bash
# Community Preview 1 (27010103) only
base=meizu20-duranium-20270101-1f1bb5b
unzip "$base.esp.img.zip"
unzip "$base.root.ext4.zst.zip"
zstd -d "$base.root.ext4.zst"
img2simg "$base.root.ext4" root.sparse.img
fastboot flash recovery_a "$base.esp.img"
# The next command erases all user data on the phone
fastboot flash userdata root.sparse.img
fastboot reboot
```

## About this project and development resources

This experimental project explores running Linux on the Meizu 20. The porting notes, test results, and flashing instructions are for reference only. Results may vary by device, base firmware, and OS version. We recommend using a spare phone.

- [Porting notes](devices/meizu/meizu20/HANDOFF.md) · [Camera](devices/meizu/meizu20/CAMERA-ISP.md) · [Haptics](devices/meizu/meizu20/HAPTICS.md) · [Standby power](devices/meizu/meizu20/IDLE-INVESTIGATION.md)
- Build images with [GitHub Actions · Image](https://github.com/RiverKawa271828/Marathon-Shell/actions/workflows/image.yml). Select branch `meizu20-port` and device `meizu-meizu20`.

Thanks to [Marathon Shell](https://github.com/patrickjquinn/Marathon-Shell), [Nura m2381](https://github.com/RiverKawa271828/nura-meizu-m2381), and the postmarketOS community.

## License

This project uses the [Apache License 2.0](LICENSE). [Maps](apps/maps/LICENSE.GPL-3.0-or-later) and [parts of the camera QML](apps/camera/LICENSE.BSD-3-Clause) have separate licenses. The bundled [Jolla CONNSYS firmware](packaging/packages/jp2601-connsys-firmware/LICENSE.firmware) is proprietary.
