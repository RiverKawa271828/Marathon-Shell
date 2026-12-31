# nura → Marathon: Meizu 20 porting notes

> **Historical reference.** For current firmware requirements and flashing,
> follow the [Meizu 20 install guide](../../../docs/install/MEIZU20.md#how-the-phone-boots).
> The main entry requires Mu with the VolumeHandle fix and loads the DTB
> from the ESP. Rescue uses Mu's internal DTB without an initramfs.

This file carries the device knowledge from the
[nura-meizu-m2381](https://github.com/RiverKawa271828/nura-meizu-m2381)
project that is easy to lose when the shell changes. It is written for
someone porting Marathon to the same phone, not as a general Meizu 20
description. The reference state is nura 2026-12-04: kernel
`7.3.0_rc6` `#179` (`pkgrel 178`), device package r100, firmware r5.

The short port plan and the proposed manifests are in
[BRINGUP.md](BRINGUP.md).

## Boot chain: what Mu does and does not give you

```
XBL -> ABL -> boot_b: Mu-Silicium m2381Pkg
                    -> recovery_a (FAT32 ESP, 100 MiB)
                       \EFI\BOOT\BOOTAA64.EFI = vmlinuz-efi (kernel EFI stub)
                    -> root=/dev/sda22 (userdata, ext4)
```

- ~~Mu loads a PE image from the ESP. It does **not** pass a command line,
  and it does **not** load an initramfs.~~ **Changed 2026-12-05** (nura
  boot-chain upgrade): Mu now reads `\nura\boot.conf` from the ESP and hands
  the kernel a command line (LoadOptions, UTF-16) plus an initrd via
  `EFI_LOAD_FILE2`; the effective line uses `root=UUID=...`. Each config
  entry is a `Boot####`; **hold Volume Up** for the standard boot menu.
  Variables are RAM-backed, so the options are rebuilt every boot.
  For Marathon: flash it as a whole-device image for now (user decision
  2026-12-05); later, add a `boot.conf` entry instead of a separate
  bootloader.
- The device tree is baked into Mu's FV (`FdtBlob`). Changing the DTS means
  rebuilding Mu, not just replacing a DTB in `/boot`.
- The ESP is 100 MiB. The current 14 MB `vmlinuz-efi` plus a normal
  initramfs fits; several UKIs or A/B entries need measuring.
- The root is the raw `userdata` partition (`sda22`), not a file on a
  carrier and not an A/B slot. The kernel command line is the only place
  the root is named.
- Kernel and modules are two legs of one build. `uname -v` prints
  `#pkgrel+1`; an ESP kernel without the matching `/usr/lib/modules`
  boots but loses drivers.
- Write targets: `boot_b`, `recovery_a`, `userdata`. Never touch `xbl`,
  `abl`, `tz`, `modem`, `dtbo_b`, `super`, `modemst*`, `persist`.

### Standard UEFI vs the Meizu 22 route

The chain above is UEFI but has no boot manager, external command line or
initramfs. "Standard" can mean two different things:

- **Standard UEFI (Marathon):** firmware → ESP → systemd-boot or a UKI →
  kernel + initramfs → root. Mu already provides the firmware half. A UKI
  or systemd-boot on the existing ESP is enough; Mu and the kernel need no
  change. See [BOOT-CHAINS.md](BOOT-CHAINS.md).
- **Standard Android boot.img (what the Meizu 22 Linux port uses):** ABL
  loads a stock-format `boot.img` whose kernel `Image` already contains the
  DTB, initramfs and command line (`CONFIG_CMDLINE_FORCE=y`). There is no
  UEFI. Their `UniXNU-UEFI-MEIZU-22` repository is for the separate
  UniXNU/XNU line, not for Linux. nura's direct-ABL attempts died in seven
  combinations on m2381, so this route is an experiment here, not a drop-in
  replacement.

For Marathon, the first is the relevant standard. The second is only worth
testing if the goal is to remove Mu; use a rescue image and keep `boot_b`
intact while testing it.

### Kernel command line in the nura build

```
earlycon=efifb console=ttyMSM0,115200n8 qcom_geni_serial.con_enabled=1 console=tty1 root=/dev/sda22 rootwait rw loglevel=3 fw_devlink=off clk_ignore_unused pd_ignore_unused icc-rpmh.qos_disable icc_rpmh_qos_disable sysrq_always_enabled oops=panic pmos.debug-shell no_console_suspend init=/usr/lib/systemd/systemd
```

Treat `no_console_suspend`, `clk_ignore_unused`, `pd_ignore_unused`,
`fw_devlink=off` and the ICC QoS switches as part of the platform
contract until each is separately re-tested. `no_console_suspend` is the
workaround for the printk console suspend hang that made s2idle look like
a random reboot.

## Display

**Panel:** BOE B5011A05, 1080×2400, 6.55-inch (68 × 152 mm), 10 bpc,
4-lane DSI, DSC, command mode. Driver:
`drivers/gpu/drm/panel/panel-boe-meizu20.c` in the nura fork.

- Modes: 60, 90, 120 and 144 Hz; the panel profiles are replayed from the
  stock runtime FDT. Stock Android's default is 144 Hz; KMS exposes all
  four.
- DSC: the driver sends PPS/compression before the panel is enabled. This
  is why the panel works at 1080×2400 over four lanes.
- Backlight: DCS brightness, `max_brightness = 3515`; the driver clamps
  writes below 15. `/sys/class/backlight/*` is the interface.
- Doze: since nura r95 the default is a real panel sleep
  (`bloff_default = false`). The old `bloff=1` workaround (keep the DDIC
  awake) is still available as a module parameter if wake corruption
  returns. The full case book is nura's `docs/PANEL-CORRUPTION.md`.
- Orientation: the panel is natively portrait. No `rotation` property is
  needed; Marathon's `panel_orientation = "none"` is correct.
- Cutout: stock `DisplayCutout` bounding rect is
  `Rect(540, 0 - 602, 116)` on a 1080×2400 screen → `540,0,62,116`.
  Stock also rounds the corners with radius 101; Marathon has no profile
  key for that.
  For Marathon, use the same log entry's camera path and top inset.
  The circle has radius 30.73 px around the 540 px screen centre, giving
  `509,0,62,116` after rounding outward and keeping Flyme's top inset.
- Physical density: stock reports 403.411 × 401.052 dpi and uses Android
  density 450. `panel_dpi = 402` is the measured value; `force_dpi`
  controls the shell's scale (402 = physical, 450 = stock-like, 336 =
  Jolla-phone-like).

Display references in nura:

- `docs/DESIGN.md` (boot chain and image anatomy)
- `docs/PANEL-CORRUPTION.md` (sleep/wake corruption, `bloff`)
- `docs/TECH-DEBT.md` TD-03 (the panel-sleep engineering workaround and
  its retirement)

## Touch

**Controller:** Goodix GT9916 on i2c4, address `0x5d`, IRQ GPIO25, reset
GPIO24, `goodix,gt9916` in the mainline `goodix_berlin_i2c` driver.
Native report size is 1080×2400; no rotation or inversion is needed.

> The following workaround and service inventory describe the old Nura
> baseline. Marathon r224 supersedes manual binding. See the
> [hardware verification notes](PORT-DEBT.md#geni-r224).

**Historical GENI workaround.** `i2c_qcom_geni` must not be
autoprobe-loaded. Binding `880000.i2c` hard-resets the phone with no
panic and no pstore. nura blacklists the module and loads it with
`drivers_autoprobe=0`, then binds only:

- `a90000.i2c` — touch
- `98c000.i2c` — camera hub 3
- `988000.i2c` — pm8008i (camera rails)

The binding service must run before the graphical session. If Marathon's
greetd starts first, touch may be missing for the whole session.

Marathon's `71-marathon-touch.rules` marks touchscreens
`LIBINPUT_IGNORE_DEVICE=1`; the shell then reads them with Qt evdevtouch.
That is exactly what nura's stack needs. Keep the rule and make sure the
device node is readable by the session user (Marathon's
`70-marathon-shell.rules` grants input/uaccess).

## Audio

**Hardware:** two Cirrus CS35L45 amplifiers, `SPK` at i2c10 address `0x31`
and `RCV` at `0x30`, fed from the SM8550 SEC MI2S. The machine driver is
`snd-sc8280xp`; the card name is `MEIZU20`. The ADSP runs AudioReach; the
topology is `MEIZU20-tplg.bin` in `/usr/lib/firmware/qcom/sm8550/`. The
kernel requests exactly that path (`driver_name "sm8550"` × DTS model
`MEIZU20`), so the name is a contract.

**UCM:** the files live in
`/usr/share/alsa/ucm2/Qualcomm/sm8550/MEIZU20.conf` and `HiFi.conf`, with
`conf.d/sm8550` pointers. The card is resolved by its **long** name
`Meizu-MEIZU20-m2381-meizu20`, not the short topology name; missing that
symlink makes ALSA silently fall back to a generic stereo profile. The
HiFi verb exposes:

- `Speaker` — the stereo pair through both amps
- `Earpiece` — the RCV amp alone
- `Mic1` / `Mic2` — VA DMIC0/1, 2.4 MHz PDM

The UCM file deliberately does **not** pin `DACPCM`. nura's
`meizu-audio-route.sh` pins the operating point after boot:

- stream volume `12740` (about 60% of the slider; stock treats it as the
  100% cap)
- SPK digital 409 / analog 3
- RCV digital 375 / analog 3
- both amps enabled, DSP firmware `Protection`
- the `DSP_RX*` source map corrected to the stock semantics
  (`VDD_BATTMON`, `VDD_BSTMON`, `CLASSH_TGT`, …)

**Direct drive vs DSP protection.** nura originally drove the amps
directly (`DACPCM=ASP_RX1/2`) because the pre-mainline driver reloaded
the DSP firmware on every stream. The mainline driver now preloads once,
so the target is the stock-like DSP path. The current state (2026-12-04):
the BBPE register (`BLOCK_ENABLES2` bit 13) is set before DSP boot and is
the fix for the audible "sand/gravel" distortion; the DSP path itself is
not yet accepted, and the route script still falls back to direct drive
when calibration/verification fails. The user's ruling is to align with
stock/upstream rather than ship direct drive. The per-unit calibration
(`CAL_R`, `CAL_AMBIENT`, checksum) is real and must be measured for the
unit; it is not a constant.

When moving to PipeWire:

- nura still runs PulseAudio. Marathon's `marathon-audiod` and WirePlumber
  are a different owner of the same ALSA controls.
- Keep the UCM directory and the long-name symlink.
- Decide who owns the amp controls: the route script, the UCM, or
  WirePlumber. Do not run two of them at once. nura's own notes record
  that a raw `amixer` change while PipeWire/PA owns the stream can send
  output to the wrong amp or trip the RCV protection.
- `meizu20-spk-mono.pa` and the PulseAudio default-sink drop-in are
  PulseAudio-only. If Marathon needs the same mono-speaker behaviour,
  implement it as a WirePlumber loopback/remap, not by keeping PA files.
- `meizu-audio.service` is a bring-up unit; it is not enabled in the
  normal boot. Do not copy it as an always-on service.

Audio references:

- nura `docs/AUDIO-METHOD.md`
- nura `docs/audio-protection-revival-card-20261201.md`
- nura device package: `HiFi.conf`, `MEIZU20.conf`,
  `MEIZU20-tplg.bin`, `meizu-audio-route.sh`,
  `meizu-sndcard-bind.sh`, `meizu-amps.service`

## Modem

- ModemManager talks QMI over QRTR. `qrtr-ns` must be running; nura's
  `00-nura-qrtr-unmanaged.conf` keeps NetworkManager away from `qrtr0`,
  `rmnet_ipa0` and `rmnet0`.
- nura uses the standard ModemManager shape after the P3 round: NM owns
  the data connection; the old `mm-dial` helper is retired but kept for
  rescue. `cell-keeper` is the registration self-heal guard;
  `cell-mm-rescue` handles a failed MM at boot.
- The modem firmware is `qcom/sm8550/meizu/modem.mbn` (plus the dtb).
  The `modem_pr` mcfg tree is served by `tqftpserv` over QRTR-TFTP. The
  device needs `/readonly/firmware/image` pointing at
  `/lib/firmware/qcom/sm8550/meizu`; without it the modem cannot fetch
  its RF/mcfg files.
- The IPA IMEM identity mapping is in the kernel DTS
  (`qcom,additional-mapping`). Do not drop it when rebasing: without it
  the first data call kills IPA.
- `qbootctl-meizu.service` marks the boot successful in the GPT
  attributes so ABL's retry counter does not fall through to fastboot.
- Modem autostart is deliberately late (about 30 s after boot) because an
  early IPA init hits the handshake dead window. `cell-keeper` handles
  the rest.
- Voice calls do not work: the voice session/IMS layer is not
  implemented. SMS and data do.

Modem references:

- nura `docs/AGENTS-ARCHIVE-*.md` (cellular rounds; the current state is
  summarized in the main `AGENTS.md`)
- nura device package: `cell-keeper.sh`, `cell-mm-rescue.sh`,
  `00-nura-qrtr-unmanaged.conf`, `qbootctl-meizu.service`,
  `meizu-mobile-data-*.nmconnection`

## GNSS

The SM8550 LOC engine is **AFW-gated and NMEA-less**. A bare qmicli
`START` always fails with `GeneralError 46`; the engine needs
`REG_EVENTS` with a client string ID and `Client Type = AFW`, then
`SET_OPERATION_MODE`, then `START`.

nura's solution is the standard one: a ModemManager downstream patch
(Fairphone-derived) registers the AFW client and turns position reports
into NMEA. ModemManager then exposes `gps-raw`/`gps-nmea`, and geoclue's
`modem-gps` source works. `meizu-gnss-qrtr-wait.service` delays MM until
the LOC QRTR service exists; `meizu-gnss-xtra.timer` injects public XTRA
ephemeris at boot and every 12 h.

Important environment note: indoors the engine may see dozens of
satellites with SNR 0.0. That is occlusion, not a driver failure. XTRA
fixes ephemeris/time, not sky view.

Compass: nura measured that the SSC `rotv` (fused rotation vector) is
about 69° off on this port. The working compass uses the raw
magnetometer plus accelerometer tilt compensation
(`Bh = B - (B·ĝ)ĝ`, `heading = atan2(-Bh.x, Bh.y)`), not `rotv`. If
Marathon adds a compass, use the same source.

GNSS references:

- nura `docs/gnss-compass-page-card-20261201.md`
- nura `docs/AGENTS-ARCHIVE-20261201.md` (the 2026-11-30 GNSS round)

## Sensors

Kalama has no SLPI. The sensor PD (`adsps.jsn sensor_pd`) runs on the
ADSP and is served by `hexagonrpcd sensorspd` from
`/dev/fastrpc-adsp` (`INIT_ATTACH_SNS`, stock `sscrpcd sensorspd`).

- `/dev/fastrpc-adsp` appears late in boot (tens of seconds; the ADSP
  firmware itself can take ~75 s). A boot-time `ConditionPathExists` on
  the device skips forever; nura triggers the daemon from udev instead.
- nura's iio-sensor-proxy is a **fork** with SSC support (patches
  0003–0008: coldplug handling, serialized SSC polling, claim release,
  availability broadcast, orientation hysteresis and the motion hold).
  The upstream proxy only reads IIO sysfs and sees no sensors here.
- The accelerometer is mounted 180° from the screen axes. The udev
  property `ACCEL_MOUNT_MATRIX="-1,0,0;0,-1,0;0,0,1"` is required;
  otherwise auto-rotate turns the wrong way.
- `meizu-sensors-ready.service` waits for the SSC QRTR service and then
  restarts the proxy. `meizu-sensors-barrier.service` holds the
  graphical session until the proxy reports an accelerometer, because
  Plasma/kwin claims the proxy only once at session start.
- Ambient light and proximity are not driven. The phone has a dual ToF
  (ST VL53L1 + Adaps ai11ba) but no mainline driver is ported. Marathon's
  proximity/pocket features must stay off.

Sensors references:

- nura `docs/gnss-compass-page-card-20261201.md`
- nura device package: `meizu-sensorspd.service`,
  `meizu-sensors-ready.sh`, `meizu-sensors-barrier.sh`,
  `72-meizu20-fastrpc-sensorspd.rules`

## Wi-Fi and Bluetooth

**Wi-Fi:** Qualcomm WCN7850 over PCIe, `ath12k`. Firmware is the
`ath12k/WCN7850/hw2.0` set plus `board-2.bin`; the nura firmware package
ships it. 2.4/5 GHz and 5G work. nura carries a single-pdev frequency
range fix that is not upstream in 7.3 (TD-02 in nura's `TECH-DEBT.md`);
without it 5 GHz collapses.

**Suspend:** ath12k resume is the dangerous part. Without a WoWLAN
configuration, cfg80211 tears the connection down and mac80211 reconfigures
on resume; the warm firmware then refuses the host capability and WMI
service-ready never arrives, so resume is bound by 5–25 s timeouts and
Wi-Fi is dead. nura's fix is the WoWLAN path:
`iw dev wlan0 wowlan enable magic-packet` at boot
(`meizu-wowlan.service`). With it, resume is ~0.2 s, the link stays
associated and there is no deauth.

Do **not** `rmmod`/`insmod` ath12k at runtime as a recovery trick; the
second firmware bring-up can panic. If the link dies, reboot or recover
through the driver's own paths.

**Bluetooth:** WCN7850 over `hci_uart` (`btqca`), firmware
`qca/hmtbtfw20.tlv` + NVRAM. BlueZ works, including HID and audio.
Standard Marathon/BlueZ integration applies.

## Suspend and power

- Only s2idle is usable. Deep suspend hard-resets because mainline lacks
  the MPM/AOSS support. nura sets `mem_sleep=s2idle` at boot.
- `no_console_suspend` is required on this kernel generation: the printk
  console suspend path can hang before devices suspend, which looks like
  a random reboot. See nura `docs/SUSPEND-S2IDLE.md`.
- s2idle does not stop `CLOCK_MONOTONIC`, so systemd service watchdogs
  count sleep time. On resume, udevd/logind can be SIGABRTed, which loses
  the DRM/input session. nura sets `WatchdogSec=0` for udevd/logind and
  relaxes the internal services to 30 min.
- Do not enable a hardware watchdog casually. nura's hard rules keep
  `qcom_wdt` out of the picture. Marathon's
  `marathon-base-config/50-marathon-watchdog.conf` sets
  `RuntimeWatchdogSec=15s`; that is a behavioral change to test, not a
  default to inherit.
- The user's daily configuration keeps logind autosuspend **off** because
  wake-to-visible-screen is slow. Screen-off idle is ≈0.58 W; s2idle is
  ≈0.45 W. Do not "fix" the missing autosuspend without measuring the
  wake latency first.
- RTC wake works (`/dev/rtc1` is the PMIC RTC; never write `/dev/rtc0`).
- Camera capture loops shorter than ~10 s have triggered a watchdog
  reset; keep ≥10 s between captures during bring-up.

## GPU and display performance

- msm + freedreno, Adreno 740. `/dev/dri/card0` is the only card (no
  simpledrm in the nura config), `/dev/dri/renderD128` the render node.
- UBWC works through kwin and gamescope; Marathon's dmabuf path should
  behave.
- nura verified 60/90/120/144 Hz modes and automatic brightness.
- MSAA and live blur are untested under Marathon. Measure before setting
  `gpu_msaa` or `live_blur`.
- The panel is 10 bpc; do not enable dithering (`panel_dither = 0`).

## Cameras

Four sensors are described and stream under nura's CAMSS + libcamera
stack:

| Sensor | Role | State |
|---|---|---|
| Samsung S5K3P9 | wide | GUI capture chain works |
| Samsung S5KGN5 | main | live view and capture; C-PHY path |
| Samsung S5KGD2 | front | direct capture; GUI colour swap open |
| Samsung S5K5E9 | depth | direct capture |

Known gaps: AF (GN5), AE/AWB/colour tuning, and a GD2/5E9 GUI red↔green
swap. The nura notes also record a C-PHY CSID `PHY_TYPE` fix that was
required for GN5, and a `dma_heap` udev rule that libcamera needs. Camera
is not a first-light subsystem for Marathon; keep the nura stack until
the shell is stable.

Camera references:

- nura `docs/CAMERA-PORTING.md`
- nura `docs/CAMERA-3P9-GD2.md`
- nura `docs/TECH-DEBT.md` (C-PHY entry)

## Haptics, flash, NFC, fingerprint, IR/UWB

- **Haptics:** AW8697 on `i2c_hub_5` address `0x5a`, reset GPIO109
  (active low), IRQ GPIO99. nura's `aw8697.c` is a minimal ff-memless
  driver; it works. Marathon can use the input force-feedback device.
- **Flash/torch:** two SY7808 chips driven through the camera subsystem;
  nura has a `meizu-torch-mirror.service` that mirrors the dead pm8550
  torch node onto the real LEDs. If Marathon's torch uses the LED class,
  this needs a proper LED driver or a shell-side mapping.
- **NFC:** NCI controller on i2c0 `0x28` (SN100/NCI family). nura's
  userspace is masked by default; Marathon's neard integration would need
  the nura bring-up files.
- **Fingerprint:** Qualcomm QFS4008 under-display ultrasonic. The stock
  stack is a Qualcomm TEE/qbt path; there is no mainline driver. No
  fprintd reader will appear.
- **IR / UWB:** not ported. The stock driver sources exist in the
  `meizu20-m2381` org archive, but they are not part of this port.

## Userspace inventory

These are the nura units/scripts that carry hardware knowledge. The
Marathon overlay should either carry them (renamed if desired) or replace
their function deliberately.

| nura file | What it does | Port? |
|---|---|---|
| `meizu-touch.service` + `meizu-touch-load.sh` | selective geni-i2c load; 880000 lethal | **must carry** |
| `meizu-amps.service` + `meizu-amps-load.sh` | bind CS35L45 amps at 888000 | **must carry** |
| `meizu-retimer.service` | bind 988000 retimer | carry |
| `meizu-sndcard-bind.service` | bind `snd-sc8280xp` until card `MEIZU20` | **must carry** |
| `meizu-audio-route.service` + `.sh` | pin amp/UCM operating point | carry, then re-home into PipeWire |
| `meizu-audio.service` | full audio bring-up | do not enable by default |
| `meizu-sensorspd.service` | hexagonrpcd sensorspd on ADSP | **must carry** |
| `meizu-sensors-ready.service` | wait for SSC, restart proxy | **must carry** |
| `meizu-sensors-barrier.service` | hold session until accel exists | adapt to greetd/marathon |
| `meizu-wowlan.service` | WoWLAN magic packet at boot | **must carry** |
| `meizu-gnss-qrtr-wait.service` | delay MM until LOC QRTR | **must carry** |
| `meizu-gnss-xtra.timer` / `.service` | XTRA injection | carry |
| `qbootctl-meizu.service` | mark ABL slot successful | **must carry** |
| `cell-keeper.service` | registration self-heal | carry for cellular |
| `cell-mm-rescue.service` | MM boot rescue | carry for cellular |
| `mm-dial.service` | retired manual data dialer | keep for rescue, do not enable |
| `meizu-grow-rootfs.service` | grow ext4 root | adapt to the image |
| `meizu-dsp-mount.service` | mount the DSP partition read-only | carry if audio PD needs it |
| `meizu-quiet.service` | reduce console noise | optional |
| `meizu-memsleep.service` | force s2idle | **must carry** |
| `meizu-noswr.service` | unbind the unused SoundWire master | carry |
| `meizu-bind-nfc-haptics.service` | bind NFC/haptics orphan devices | carry if NFC/haptics used |
| `meizu-torch-mirror.service` | mirror torch to SY7808 | carry if torch used |
| `devshell.service` | USB NCM shell | development aid |
| `meizu-pas.service` | retired; PAS probes in-kernel | **do not carry** |
| `meizu-wfi.service` | retired cpuidle workaround | **do not carry** |

Udev rules that matter:

- `73-meizu20-dma-heap.rules` — `video` access to dma-heap nodes for
  libcamera.
- `72-meizu20-fastrpc-sensorspd.rules` — udev trigger for the sensor PD
  and the 180° `ACCEL_MOUNT_MATRIX`.
- `71-meizu20-fastrpc-rootpd.rules` — ADSP root-PD trigger.
- `60-meizu20-uinput.rules` — `uinput` for gamepads/Steam Input.
- `61-meizu20-i2c-uaccess.rules` — i2c-dev uaccess (paired with nura's
  `ddcutilrc`, which ignores every bus).

## Firmware

`firmware-meizu-meizu20` (nura r5) ships:

- `qcom/sm8550/meizu/` — GPU (a740 SQE/ZAP/GMU), ADSP/CDSP/MPSS split
  firmware, IPA, VPU (`vpu30_4v.mbn`; the iris driver's default name is
  wrong, the board DTS overrides it).
- `qcom/sm8550/meizu/modem_pr/` — 158 mcfg/RF files served by tqftpserv.
- `ath12k/WCN7850/hw2.0/` — amss/board-2/m3 plus NCM865.
- `qca/` — `hmtbtfw20.tlv` and the `hmtnv20.*` NVRAM family.
- `cirrus/` — CS35L45 speaker protection wmfw/bin, including the
  per-amp SPK/RCV pairs.
- `/lib/firmware/spk-music.txt`, `rcv-music.txt` — Meizu HAL fast-use-case
  CSPL parameter blobs (r5).

Do not mix in the Meizu 20 Pro (M2391) firmware dump; its protection
binaries differ. The nura firmware package notes this explicitly.

## nura documentation index

| Topic | nura file |
|---|---|
| Boot chain, image anatomy | `docs/DESIGN.md` |
| Boot chain reverse engineering | `docs/BOOT-CHAIN-RE.md` |
| s2idle, printk hang, WoWLAN, wake chain | `docs/SUSPEND-S2IDLE.md` |
| Panel corruption and `bloff` | `docs/PANEL-CORRUPTION.md` |
| Audio bring-up and UCM | `docs/AUDIO-METHOD.md` |
| CS35L45 protection revival | `docs/audio-protection-revival-card-20261201.md` |
| GNSS and compass | `docs/gnss-compass-page-card-20261201.md` |
| Camera porting | `docs/CAMERA-PORTING.md`, `docs/CAMERA-3P9-GD2.md` |
| Technical debt and escape hatches | `docs/TECH-DEBT.md` |
| Flashing and red lines | `docs/FLASHING.md` |
| Current hardware status | `README.md` |
