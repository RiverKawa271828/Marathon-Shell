# Meizu 20 (m2381) — Marathon bring-up

**Earlier milestone: owner smoke test passed on image `26121302`.** The owner flashed
the image with Shell `r603`, Deckard `r70`, and Meizu overlay `1.0.0-r12`,
and reported no issues in use. The measured boot-time reference is 32 seconds
on `26121102`. See the [handoff](HANDOFF.md) for the release and device records.

## Current workflow

1. Follow the [upstream porting checklist](../../../docs/DEVICE_OVERLAYS.md#checklist-adding-a-new-device).
   Put Meizu-specific settings in the device manifest or overlay, and shared
   SM8550 defaults in the SoC manifest. Prefer runtime detection for hardware
   the Shell can probe. Generate the device profile from the manifests.
2. Before building, run `python3 tools/devices/devices.py check` and
   `python3 scripts/ci/check-power-regressions.py`, plus tests for the parts
   changed that round. Build through `scripts/build-meizu20-image.sh` or its
   CI device target and verify the release gate, build commit and checksums.
3. Meizu uses the [Mu-Silicium ESP and root image pair](../../../docs/install/MEIZU20.md#how-the-phone-boots).
   Verify Mu has the VolumeHandle fix before updating the ESP. Use the ESP
   and ext4 root from the same build. The main entry loads
   `\nura\sm8550-meizu-20.dtb` from the ESP with the initramfs and
   `root=UUID=…`. Rescue uses Mu’s pinned DTB and the kernel command line
   without an initramfs. Keep `boot_b` intact. Optional offline layers are
   described in the [install guide](../../../docs/install/MEIZU20.md#optional-offline-layer-build).
4. Use the [upstream smoke tests](../../../docs/RELEASING.md#5-device-test-over-the-air-from-a-local-feed)
   where the hardware supports them. On Meizu, also verify fresh setup across
   the automatic screen timeout, manual power-key blank and wake, the cold
   boot time, and Android scaling, touch and keyboard in the updated image.
   Record the tested image and observed results in the handoff. Remove
   completed items from the active queue after device acceptance.

## Overlay r12 acceptance

The overlay ports the mixer controls from Nura `1717e13a`. Mic1 and Mic2
each mirror their selected DMIC to both capture channels at the existing
gain. Earpiece uses RCV `375/3`, the same gain as RCV in the stereo speaker
route. The `r11` calibration fix remains in the protection path.

- Record from each input in a PipeWire client with the same external sound
  source and distance. Both channels should carry the selected mic, and a
  mono recording should retain its level relative to either channel.
- Start reference speech at low stream volume on the earpiece. Verify the
  `375/3` mixer values, `Protection` firmware and `DSP_TX1` path, then
  compare intelligibility with the r10 baseline.
- From a cold boot, check that `meizu-wowlan.service` enables `magic-packet`
  on `phy0` and that the session reaches the desktop near the 32-second
  baseline. Verify Wi-Fi association and address after s2idle. The service
  allows up to 30 seconds for PHY startup without a netdev dependency.

## Original port design

The following baseline was assembled from measurements by the
[nura-meizu-m2381](https://github.com/RiverKawa271828/nura-meizu-m2381)
project (postmarketOS + Plasma Mobile, kernel 7.3.0-rc6, 2026-12-04 state)
and Marathon's device model. Use the handoff for current device results.

The device is a good candidate. It already boots mainline Linux through a
standard UEFI chain, and it has a working DRM/KMS panel driver, touch,
freedreno, PipeWire-capable audio hardware, ModemManager cellular, WCN7850
Wi-Fi/Bluetooth, GNSS and SSC sensors. What it does not have is a Marathon
image, a PipeWire audio stack (nura still runs PulseAudio), or the boot
layout that the default Marathon pipeline expects. The boot chain is the
one part that needs care: Mu-Silicium passes neither a command line nor an
initramfs, so the first images should keep nura's boot contract instead of
trying to make the phone look like a Librem 5.

## Hardware

| Part | This phone | State in nura | Marathon consequence |
|---|---|---|---|
| SoC | Qualcomm Snapdragon 8 Gen 2 (SM8550, kalama) | mainline 7.3 fork boots | new `socs/sm8550.toml`; `mesa-freedreno` |
| CPU | 1× Cortex-X3, 4× A715/A710, 3× A510 | all 8 CPUs, cpuidle states enabled | `cpu_governor = "schedutil"` |
| GPU | Adreno 740 | freedreno, kwin + gamescope, UBWC | `gles_level = "3.2"`; MSAA needs measuring |
| RAM / storage | 12 GB / 512 GB (the unit nura runs) | zram (lzo-rle), ext4 root on `sda22` | `runner_pool = 2`; do not use lz4 zram blindly |
| Display | BOE B5011A05 AMOLED, 1080×2400, 4-lane DSI, DSC, 60/90/120/144 Hz | `panel-boe-meizu20` driver, brightness, multi-rate | KMS output `DSI-1`, `panel_orientation = "none"` |
| Touch | Goodix GT9916 on i2c4 0x5d, 1080×2400 native | `goodix_berlin_i2c`, works | evdevtouch; keep nura's geni-i2c bind rule |
| Audio | 2× Cirrus CS35L45 (SPK/RCV) + VA/TX macros, card `MEIZU20` | UCM2 Speaker/Earpiece/Mic1/Mic2, direct-drive operating point | PipeWire + WirePlumber + `marathon-audiod`; UCM must be carried |
| Modem | SM8550 integrated 5G (MPSS) over QRTR/QMI | registered 5G, data + SMS, dual-SIM single-active | ModemManager + nura's QRTR/mcfg services |
| GNSS | modem LOC engine (AFW-gated) | ModemManager patch + XTRA, geoclue `modem-gps` | works through MM; keep the qrtr-wait unit |
| Wi-Fi | Qualcomm WCN7850 (ath12k) | 2.4/5 GHz, WoWLAN resume | firmware + board-2.bin; keep WoWLAN unit |
| Bluetooth | WCN7850 (`hci_uart`, btqca) | BlueZ, HID/audio verified | standard BlueZ |
| Sensors | SSC on the ADSP (accel/gyro/mag) | hexagonrpcd + forked iio-sensor-proxy | must carry the SSC fork; no upstream IIO nodes |
| Proximity / light | dual ToF (VL53L1 + Adaps ai11ba), no ALS | not driven | Marathon proximity/pocket features stay off |
| Camera | S5K3P9 ultrawide, S5KGN5 main, S5KGD2 front, S5K5E9 depth | CAMSS + libcamera; all four stream, GUI partial | Four libcamera inputs enumerate; streaming and app capture are next. |
| Haptics | AW8697 on i2c 0x5a | ff-memless, works | runtime probe; no profile key |
| Flash | dual SY7808 | torch/flash working | later; Marathon torch uses LED class |
| NFC | NCI controller on i2c0 0x28 | userspace masked by default | optional, after first light |
| Fingerprint | Qualcomm QFS4008 under-display ultrasonic | no mainline driver | no fprintd reader |
| USB | NCM gadget, PD; no DP (fsa4480 not fitted) | USB networking works | keep the gadget for development |
| Buttons | power, volume up/down | gpio-keys + PMIC | runtime probe |

## What nura already proves

- The boot chain works: XBL → ABL → `boot_b` Mu-UEFI → ESP
  `\EFI\BOOT\BOOTAA64.EFI` (the kernel's EFI stub) → systemd on the
  `sda22` ext4 root. See nura's
  [DESIGN.md](https://github.com/RiverKawa271828/nura-meizu-m2381/blob/master/docs/DESIGN.md).
- The DRM/KMS stack is a real compositor target: msm + the BOE panel driver
  modeset at 1080×2400, 60–144 Hz, with DSC and DCS backlight, and Plasma
  Mobile runs on it.
- Touch, GPU acceleration, Wi-Fi, Bluetooth, cellular data/SMS, GNSS,
  sensors, suspend (s2idle), haptics and camera capture have all run on
  the same kernel.
- The hard parts that usually block a port (panel, touch controller, ADSP
  firmware, modem firmware, ath12k board data) are already solved and
  packaged.

What is missing for Marathon is mostly userspace: the Qt 6.12 shell stack,
PipeWire/WirePlumber policy, Marathon's base configuration, and an image
layout that respects Mu's boot contract.

## Original nura boot chain (historical)

```
XBL -> ABL -> boot_b: Mu-Silicium (m2381Pkg, our DTB baked in)
                    -> recovery_a: FAT32 ESP, 100 MiB
                       \EFI\BOOT\BOOTAA64.EFI = kernel EFI stub (vmlinuz-efi)
                    -> root=/dev/sda22 (userdata, ext4, pmOS rootfs)
```

Three properties of this chain drive the whole port:

1. **Mu passes no command line and no initramfs.** nura's kernel carries
   its command line at build time (`root=/dev/sda22 rootwait rw`, plus the
   nura workarounds). A kernel that expects a bootloader-supplied
   `root=`/`initrd=` will not boot here without changing Mu or the kernel
   configuration.
2. **The device tree comes from Mu, not from `/boot/dtbs`.** Mu's FdtBlob
   is built from the same kernel apk as the kernel (`sm8550-meizu-20.dtb`);
   changing the DTS means rebuilding and reflashing `boot_b`. An image's
   own DTB files are ignored.
3. **Kernel and modules are two legs.** The ESP kernel and
   `/usr/lib/modules` in the rootfs must come from the same package build
   (`#N = pkgrel + 1`). Flashing one without the other produces a half-dead
   system.

The allowed write targets are `boot_b` (Mu), `recovery_a` (ESP) and
`userdata` (`sda22`). Never touch `xbl`, `abl`, `tz`, `modem`, `dtbo_b`,
`super`, `modemst*` or `persist`. Those are nura's red lines and they apply
to Marathon too.

### Four ways to put Marathon on the phone

| Path | What runs | Boot chain | Effort | Use |
|---|---|---|---|---|
| **A. Shell on the nura rootfs** | Marathon packages installed into the existing pmOS rootfs | unchanged | low | first light: display, touch, audio, logs |
| **B. Marathon rootfs on the nura chain** | Marathon rootfs image written to `sda22`; ESP keeps the EFI-stub kernel | unchanged | medium | first real image without touching Mu |
| **C. Standard UEFI** | Mu loads systemd-boot or a UKI from the ESP; loader entry/UKI supplies the command line | Mu unchanged | medium | the Marathon-native shape |
| **D. Android boot.img** | ABL loads a Linux Image with built-in DTB, embedded initramfs and forced command line | Mu removed | high | only if the goal is to drop Mu |

The details of the three standards, the Meizu 22 comparison and the exact
recipes are in [BOOT-CHAINS.md](BOOT-CHAINS.md). The short version:

**Path B is the recommended target for the first real image.** It keeps
the part that already works (Mu, the ESP, the baked command line, the
kernel package) and replaces only the root filesystem. Path A is useful
for a quick smoke test but is intrusive: `marathon-base-config` owns
`/etc/greetd/config.toml`, masks `getty@tty1`, changes zram and watchdog
policy, and Marathon pins Qt 6.12. Doing that on the daily Plasma rootfs
will fight Plasma and nura's device package. Use a disposable rootfs for
Path A, or go straight to B.

**Path C is the right shape for Marathon and is a concrete test, not a
redesign.** Mu already loads a PE image from the ESP, and its DXE set has
FAT, Partition, DiskIo, GraphicsConsole, console input and LoadImage.
The first thing to try is the **UniXNU boot manager**: it is already built
for m2381 (~151 KiB UEFI app), has a phone menu, and its `type = "linux"`
entries load an EFI-stub kernel with `args`, `initrd` and
`dtb = "firmware"` (Mu's FdtBlob). If it runs standalone from the ESP, it
replaces both systemd-boot and the UKI layer: one menu with nura, Marathon
and rescue entries, no Mu flash. If it does not, fall back to a UKI (or
systemd-boot + UKIs for multiple entries). The UKI/loader must carry the
full nura command line, because the kernel uses the bootloader command
line when one is present. A UKI with the current 14 MB `vmlinuz-efi` and a
normal initramfs fits the 100 MiB ESP. Start with the UniXNU menu or a
UKI and no initramfs to prove Mu → menu/UKI → kernel; then add the
initramfs. systemd-boot is only the fallback for multi-entry when UniXNU
does not work; do not add it just for symmetry. The first session's
execution card is [NEXT-SESSION-UEFI.md](NEXT-SESSION-UEFI.md).

**Path D is the Meizu 22 Linux route, not the Marathon route.** Their
Linux line boots a stock-format `boot.img` from ABL with the DTB, initramfs
and command line built into the Image; their UEFI repository is for the
separate UniXNU/XNU line. It is a clean Android chain, but nura's direct
ABL attempts died in seven combinations and this phone has never run it.
If we try it, use a rescue image and `fastboot boot`/`boot_a`, never
overwrite `boot_b` (Mu). It is not needed for Marathon.

### Path B in concrete terms

1. Build a root-only Marathon image for `meizu-meizu20` (duranium/mkosi or
   a pmbootstrap rootfs) that installs `linux-meizu-meizu20` at the same
   version as the kernel that will go on the ESP.
2. Keep the nura kernel command line: `root=/dev/sda22 rootwait rw`, plus
   `no_console_suspend`, `clk_ignore_unused`, `pd_ignore_unused`,
   `fw_devlink=off`, `icc-rpmh.qos_disable`, `oops=panic` and the nura
   debug switches. Do not add a root filesystem UUID unless the kernel is
   rebuilt.
3. Write the root filesystem to `sda22` and copy `boot/vmlinuz-efi` from
   the same kernel apk to the ESP as `\EFI\BOOT\BOOTAA64.EFI`.
4. Patch the image for the layout: `/etc/fstab` must not expect a separate
   `/boot` or the template's `mmcblk0p17`/`p18` + F2FS `/home` layout —
   this phone has one ext4 root on `sda22` and no F2FS — and
   `systemd-repart`, `systemd-boot-update` and `systemd-confext` must stay
   out of the way. The root must grow to fill `sda22`.
5. Keep the nura device services that the hardware needs (touch bind, amp
   bind, sndcard bind, sensors, WoWLAN, QRTR wait, qbootctl) in the
   Marathon overlay. They are listed in
   [NURA-NOTES.md](NURA-NOTES.md#userspace-inventory).

## Proposed manifests

The drafts are `socs/sm8550.toml.proposed` at the repo root and
`device.toml.proposed` beside this file. They are deliberately *not*
named `*.toml` so `tools/devices/devices.py check` does not pick them up
before the overlay, wrapper and flash scripts exist. Rename them when the
overlay is ready.

Key profile choices and why:

| Key | Value | Reason |
|---|---|---|
| `gpu_stack` | `mesa-freedreno` | Adreno 740 through msm/freedreno |
| `gles_level` | `3.2` | highest level freedreno exposes on a7xx |
| `gpu_msaa` | `0` initially | never measured on Marathon; raise after a frame-time test |
| `render_node` | `/dev/dri/renderD128` | msm is the only DRM driver (no simpledrm in the config) |
| `panel_dpi` | `402` | measured 403.4 × 401.1 dpi; 68 × 152 mm |
| `force_dpi` | `402` | physical scale (2.5125×). Try `450` for stock Android density, `336` for Jolla-phone-like UI |
| `panel_depth` | `10` | the panel is 10 bpc with DSC |
| `panel_dither` | `0` | 10-bit OLED; dithering only burns fill rate |
| `display_technology` | `oled` | AMOLED |
| `display_cutout` | `509,0,62,116` | Flyme's centred camera path, rounded outward, and stock top safe inset |
| `panel_orientation` | `none` | the panel is natively 1080×2400 portrait |
| `doze_dpms` | `1` | nura's driver does a real panel sleep again since r95; set `0` only if wake artifacts return |
| `brightness_floor` | `0.01` | driver clamps at 15/3515; measure the visible floor before shipping |
| `touch_filter` | `0` | Goodix reports at panel rate; evdevtouch's Kalman adds lag |
| `navigation_keys` | `0` | gesture phone, no capacitive back/home keys |
| `runner_pool` | `2` | 12 GB RAM |
| `cpu_governor` | `schedutil` | nura's daily governor; ondemand ramps too late |
| `wifi_powersave` | `1` | keep WoWLAN usable in doze |
| `screen_timeout_ms` | `300000` | shell default; the nura unit runs with autosuspend off |

## Overlay: `device-meizu-meizu20-marathon`

The overlay is the device's only rootfs-level seam. It should ship:

| File | Purpose |
|---|---|
| `device-profile.conf` | generated from the manifests, never checked in |
| `meizu20-shell-session` | per-device session wrapper: eglfs KMS config, `QT_QPA_EGLFS_KMS_CONFIG`, fallback to linuxfb if `/dev/dri/card0` or the panel is missing |
| `greetd-meizu20.toml` + drop-in | auto-login to the shell; keep nura's `getty@tty1` handling in mind |
| `eglfs-kms.json` | `{"device":"/dev/dri/card0","hwcursor":false,"outputs":[{"name":"DSI-1","mode":"current","primary":true}]}`; add `QT_QPA_EGLFS_KMS_ATOMIC=1` if legacy modeset misbehaves with DSC |
| `60-meizu20-touch.rules` | the shell's `71-marathon-touch.rules` already ignores touchscreens in libinput; keep it |
| `70-meizu20-touch-bind.service` | load `i2c_qcom_geni` with `drivers_autoprobe=0`, bind `a90000` (touch), `98c000` (camera hub), `988000` (pm8008i); **never bind `880000.i2c`** |
| `meizu20-amps.service` / `meizu20-retimer.service` | bind the CS35L45 amps and the retimer before audio |
| `meizu20-sndcard-bind.service` | bind `snd-sc8280xp` until card `MEIZU20` exists |
| `meizu20-audio-route.service` | pin the operating point; see the audio section |
| UCM `MEIZU20/HiFi.conf` | Speaker/Earpiece/Mic1/Mic2, carried from nura |
| `meizu20-sensorspd.service` + udev trigger | hexagonrpcd sensorspd on `/dev/fastrpc-adsp`; `ACCEL_MOUNT_MATRIX` 180° |
| `meizu20-sensors-ready.service` | wait for SSC, restart the forked iio-sensor-proxy |
| `meizu20-wowlan.service` | `iw dev wlan0 wowlan enable magic-packet` at boot |
| `meizu20-gnss-qrtr-wait.service` | start ModemManager only after the LOC QRTR service appears |
| `meizu20-gnss-xtra.timer` | XTRA injection (boot + 12 h) |
| patched `modemmanager` | the AFW/position-report patch; stock MM cannot drive this LOC engine |
| `meizu20-gnss.conf` | geoclue source configuration for the modem GPS |
| `qbootctl-meizu.service` | mark the ABL slot successful so the retry counter does not drop to fastboot |
| `meizu20-grow-rootfs.service` | grow the ext4 root to `sda22` |
| udev: `73-meizu20-dma-heap.rules` | give `video` access to dma-heap nodes (libcamera) |
| udev: `60-meizu20-uinput.rules` | `uinput` for Steam Input/gamepads |
| firmware depends | `firmware-meizu-meizu20` (GPU/DSP/modem/ath12k/BT/CS35L45) |

Use Marathon's Qt 6.12, Keel/Silica, Mesa/freedreno and libcamera packages,
not whatever the distribution happens to ship. nura's Mesa and libcamera
are built for its own stack and carry device patches; Marathon's versions
may differ, and mixing the two is a common way to get a black EGL surface
or a camera that cannot allocate buffers.

Do not carry nura's `meizu-audio.service`, `meizu-pas.service`,
`meizu-wfi.service` or the PulseAudio drop-ins unchanged. They are either
retired or Plasma-specific; their duties belong in the overlay or in
PipeWire/WirePlumber.

## Subsystem notes

The detailed, porting-oriented notes are in
[NURA-NOTES.md](NURA-NOTES.md). The short version:

- **Display**: the panel driver is good; use `DSI-1`, keep the current
  mode, and do not expect Marathon to switch refresh rates on its own.
  Panel corruption history and the `bloff` escape hatch are in
  [PANEL-CORRUPTION.md](https://github.com/RiverKawa271828/nura-meizu-m2381/blob/master/docs/PANEL-CORRUPTION.md).
- **Touch**: GT9916 is native 1080×2400. The geni-i2c selective bind is
  mandatory; binding `880000.i2c` hard-resets the phone.
- **Audio**: the card only appears after the ADSP, the amps and the
  machine driver are up (up to several minutes). nura's UCM is usable, but
  nura still runs PulseAudio; Marathon needs PipeWire/WirePlumber and must
  not undo the amp/UCM operating point. The CS35L45 protection path is
  still being aligned with stock; do not treat direct drive as the target.
- **Modem**: standard ModemManager works, but the modem needs QRTR, the
  `modem_pr` mcfg tree over tqftpserv, and the IPA IMEM mapping. nura's
  `cell-keeper`, `cell-mm-rescue` and `qbootctl` services are part of the
  port, not optional extras.
- **GNSS**: ModemManager's Fairphone-derived AFW/position-report patch is
  what makes the engine work; geoclue then uses `modem-gps`. XTRA is an
  ephemeris helper, not a fix inside buildings.
- **Sensors**: the ADSP sensor PD is served by hexagonrpcd; upstream
  iio-sensor-proxy sees nothing. nura's fork adds the SSC backend, the
  180° mount matrix and the orientation filters. Marathon's auto-rotate
  depends on this fork.
- **Wi-Fi/BT**: WCN7850 works, but ath12k resume without WoWLAN can hang
  for seconds or kill the link. Keep the WoWLAN unit and never `rmmod`
  ath12k at runtime.
- **Suspend**: s2idle only. nura needs `no_console_suspend`, watchdog
  drop-ins for udevd/logind, and `mem_sleep=s2idle`. Marathon's
  `marathon-base-config` enables a 15 s hardware watchdog
  (`RuntimeWatchdogSec=15s`); do not ship that unchanged until the
  qcom_wdt interaction is tested. See
  [SUSPEND-S2IDLE.md](https://github.com/RiverKawa271828/nura-meizu-m2381/blob/master/docs/SUSPEND-S2IDLE.md).

## Kernel configuration

The nura kernel already has what the shell needs for first light:
`CONFIG_DRM_MSM`, `CONFIG_DRM_PANEL_BOE_MEIZU20`, `CONFIG_INPUT_EVDEV`,
cgroup v2 freezer, PSI, user namespaces, seccomp, binder/binderfs, zram,
BFQ, ext4 and fbdev emulation.

For the UniXNU Linux entry, the boot side needs **no kernel change**:
`CONFIG_EFI_STUB`/`EFI_ZBOOT`, `EFI_DTB_TABLE`, the stub's `LoadFile2`
initrd path and ext4 are already in, and `CONFIG_CMDLINE_FORCE` is off.
The main entry supplies the command line and DTB path. Mu supplies the rescue DTB. See
[NEXT-SESSION-UEFI.md](NEXT-SESSION-UEFI.md#kernel-side).

Gaps to consider before calling the port complete:

| Option | State | Why it matters |
|---|---|---|
| `CONFIG_SECURITY_LANDLOCK` | off | Marathon's sandbox/security story prefers it; bwrap still works without it |
| `CONFIG_F2FS_FS` | off | only needed if a Marathon image uses F2FS for `/home`; the nura layout uses ext4 |
| `CONFIG_UDMABUF` | off | some sandboxed/Android paths; check Deckard before enabling |
| `CONFIG_PM_AUTOSLEEP` / `PM_WAKELOCKS` | off | not needed with systemd/logind; do not enable casually |

Also watch the zram algorithm: nura's kernel builds zram as a module and
its algorithm table does not contain every compressor at first use. nura
uses `lzo-rle`; Marathon's `zram-generator.conf` asks for `lz4`. On this
kernel, either load the lz4 module before zram or use `lzo-rle`.

## Original bring-up checklist

This sequence records the original bring-up plan. Use the current workflow
above and the handoff for acceptance of new candidates.

### Phase 0 — safety

- [ ] Back up the current `boot_b`, `recovery_a` and the root filesystem.
- [ ] Confirm the phone boots nura's current image before touching
      anything (the baseline is `#179` + device r100 + fw r5).
- [ ] Keep a working fastboot/EDL path. Do not repartition.

### Phase 1 — shell smoke test on a disposable rootfs (Path A)

- [ ] Build or install `marathon-shell`, `keel-silica`,
      `marathon-base-config` and `postmarketos-ui-marathon` with Marathon's
      Qt 6.12, not the distribution's Qt.
- [ ] Start the session manually from a VT/SSH with the nura display and
      touch services already running; do not enable greetd yet.
- [ ] Acceptance: the shell reaches the lock screen at 1080×2400; touch
      moves the UI; `journalctl` shows no missing QML modules.

### Phase 2 — display and input

- [ ] Pin `eglfs-kms.json` to `/dev/dri/card0`, output `DSI-1`, mode
      `current`; try `QT_QPA_EGLFS_KMS_ATOMIC=1` if modeset fails.
- [ ] Fall back to `linuxfb`/software if KMS cannot start; the phone must
      still show a UI for debugging.
- [ ] Verify 60/90/120/144 Hz modes are selectable by KMS (Marathon may
      not expose a switcher; use `modetest` for the check).
- [ ] Verify brightness and doze: screen off/on, no panel corruption, no
      lost touch after resume.
- [ ] Acceptance: 30 minutes of interaction with no compositor restart;
      `dmesg` free of msm/DSI errors.

### Phase 3 — GPU and frame timing

- [ ] Confirm `renderD128`, GLES 3.2 and dmabuf import.
- [ ] Measure MSAA 0/2/4 and `LIVE_BLUR`; set `gpu_msaa`/`live_blur` from
      measurements, not from the SoC's spec sheet.
- [ ] Acceptance: scrolling and the app grid hold a steady frame rate at
      the panel's current mode.

### Phase 4 — audio

- [ ] Bring up `MEIZU20` with PipeWire/WirePlumber; confirm the UCM
      Speaker and Earpiece devices enumerate.
- [ ] Keep nura's boot-time amp/sndcard/route operating point; do not let
      a raw `amixer` or a second routing daemon fight it.
- [ ] Acceptance: speaker playback, earpiece and both mics through the
      Marathon audio UI; no clipped "harsh voice" at normal volume.
- [ ] Then, and only then, continue the CS35L45 DSP protection work
      (BBPE preload, per-unit `CAL_R`, fast use case, `DACPCM` last).

### Phase 5 — network, modem, GNSS, sensors

- [ ] Wi-Fi 2.4/5 GHz and Bluetooth through NetworkManager/BlueZ.
- [ ] Modem: QRTR, MM, `modem_pr` mcfg, qbootctl; data and SMS.
- [ ] GNSS: the MM patch, qrtr-wait and XTRA; geoclue sees `modem-gps`.
- [ ] Sensors: hexagonrpcd sensorspd, the forked iio-sensor-proxy,
      180° matrix; auto-rotate works.
- [ ] Acceptance: a cold boot reaches all of the above without manual
      `systemctl start` commands.

### Phase 6 — suspend and power

- [ ] `mem_sleep=s2idle`, `no_console_suspend`, udevd/logind watchdog
      drop-ins, and no hardware watchdog until proven.
- [ ] Wake by power key and RTC; Wi-Fi stays associated through WoWLAN.
- [ ] Acceptance: a 10-minute s2idle cycle resumes with input and display
      intact, and the battery delta is in the nura range (≈0.45 W asleep).

### Phase 7 — camera, NFC, extras

- [ ] Verify S5KGN5 main-camera autofocus with the matching kernel and Mu
      firmware. Then verify Camera app capture across the main, ultrawide and
      front cameras. See the [camera handoff](HANDOFF.md#下轮首项--魅族-20-相机).
- [ ] Verify the Shell r604 torch toggle and camera torch on the device.
      Direct sysfs writes to the two SY7808 channels returned `17/17` on
      enable and `0/0` on disable.
- [ ] Verify haptics in use and the notification LED.
- [ ] NFC remains "not supported" until a driver exists.
- [ ] Continue QFS4008 development in the `qfs4008-linux` repository at
      `docs/meizu20/glm-handoff.md`. The signed TA initializes on the mainline
      kernel, and a finger press drives a real sensor capture. Enrollment is
      currently blocked at TA status `-160` from `enrollBegin` (104). Verify
      enrollment, matching and rejection of an unenrolled finger before
      integrating fprintd.
      Verify the on-screen target, wake behavior and PIN fallback on-device.

### Phase 8 — image and updates

- [ ] Turn Path B into a repeatable `scripts/build-meizu20-image.sh` +
      flash script; then decide whether Path C (systemd-boot/UKI +
      carrier, OTA) is worth the repartition.

## Open questions

- **ESP size.** The current ESP is 100 MiB. That fits systemd-boot + the
  14 MB `vmlinuz-efi` + a normal initramfs, which is enough for the first
  standard-UEFI image. A/B entries or several UKIs need a measurement
  before they are planned.
- **Scale.** `force_dpi = 402` is physically correct; stock Android uses
  density 450, and the Jolla phone uses 336 on a similar panel. Pick by
  eye, then keep `display.scale_dpi` and `profile.force_dpi` in sync.
- **Brightness floor.** The driver's 15/3515 is the electrical floor, not
  necessarily the comfortable one. Measure in a dark room.
- **MSAA/live blur.** Adreno 740 should handle both; measure before
  enabling them in the manifest.
- **Panel doze.** nura's driver now does a real sleep; if the panel shows
  wake corruption, `doze_dpms = 0` (backlight-only) is the escape hatch.
- **Audio architecture.** PipeWire replaces PulseAudio, but the CS35L45
  protection path is still being aligned with stock. The port should not
  freeze a direct-drive configuration as the final answer.
- **Marathon services vs nura services.** `marathon-base-config` changes
  greetd, zram, watchdog and firewall policy. The overlay must decide,
  service by service, which nura unit survives and which Marathon unit
  replaces it.

## References

Marathon:

- [Device overlays and the device manifest](../../../docs/DEVICE_OVERLAYS.md)
- [Device support matrix](../../../docs/DEVICE_SUPPORT.md)
- [Image build architecture](../../../docs/IMAGE_BUILD_ARCHITECTURE.md)

nura:

- nura boot chain and images:
  <https://github.com/RiverKawa271828/nura-meizu-m2381/blob/master/docs/DESIGN.md>
- nura suspend/s2idle findings:
  <https://github.com/RiverKawa271828/nura-meizu-m2381/blob/master/docs/SUSPEND-S2IDLE.md>
- nura audio methodology:
  <https://github.com/RiverKawa271828/nura-meizu-m2381/blob/master/docs/AUDIO-METHOD.md>
- nura panel corruption case book:
  <https://github.com/RiverKawa271828/nura-meizu-m2381/blob/master/docs/PANEL-CORRUPTION.md>
- nura technical debt (cmdline, watchdog, ath12k, panel):
  <https://github.com/RiverKawa271828/nura-meizu-m2381/blob/master/docs/TECH-DEBT.md>
- nura kernel fork (branch `meizu20-t4b`):
  <https://github.com/RiverKawa271828/linux-mobile-ports>
- nura pmaports device package (branch `meizu20`):
  <https://github.com/RiverKawa271828/pmaports/tree/meizu20/device/downstream/device-meizu-meizu20>
- Mu-Silicium fork (branch `meizu20-mars-port`):
  <https://github.com/RiverKawa271828/Mu-Silicium/tree/meizu20-mars-port>
